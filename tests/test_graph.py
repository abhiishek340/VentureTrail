import unittest

import support  # noqa: F401
from vtlib import graph


def row(name, data, inputs=(), op="set", **extra):
    return dict(record=name, data=data, inputs=list(inputs), op=op, **extra)


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.a = row("a", {"n": 3, "note": "Two sites", "owner": "Kim"})
        self.b = row("b", {"x": 1}, [graph.reads(self.a, "n")])
        self.c = row("c", {}, [graph.reads(self.b, "x")])
        self.d = row("d", {}, [graph.reads(self.a, "note")])
        self.rows = {r["record"]: r for r in (self.a, self.b, self.c, self.d)}

    def states(self):
        return {k: v["state"] for k, v in graph.evaluate(self.rows).items()}

    def test_nested_values_are_described_in_words(self):
        rows = [dict(values={"order": "1"}, excluded=None), dict(values={"order": "2"}, excluded="Duplicate")]
        self.assertEqual(graph.brief(dict(rows=rows, unit="USD")), "rows: 1 counted of 2 rows, unit: USD")
        self.assertEqual(graph.brief({}), "nothing")

    def test_only_readers_of_the_changed_field_reopen(self):
        self.a["data"]["n"] = 2
        self.assertEqual(self.states(), dict(a="current", b="stale", c="stale", d="current"))

    def test_reason_names_the_field_and_both_values(self):
        self.a["data"]["n"] = 2
        states = graph.evaluate(self.rows)
        self.assertEqual(states["b"]["reasons"][0]["text"], "a · n changed from 3 to 2")
        self.assertEqual(states["c"]["reasons"], [dict(kind="upstream", source="b", text="b needs review first")])

    def test_sentences_are_quoted_in_reasons(self):
        self.a["data"]["note"] = "Three sites"
        text = graph.evaluate(self.rows)["d"]["reasons"][0]["text"]
        self.assertEqual(text, "a · note changed from “Two sites” to “Three sites”")

    def test_unread_field_reopens_nothing(self):
        self.a["data"]["owner"] = "Lee"
        self.assertNotIn("stale", self.states().values())

    def test_restoring_the_value_restores_the_dependents(self):
        self.a["data"]["n"] = 2
        self.a["data"]["n"] = 3.0
        self.assertNotIn("stale", self.states().values())

    def test_withdrawn_input(self):
        self.a["op"] = "retract"
        states = graph.evaluate(self.rows)
        self.assertEqual(states["b"]["reasons"][0]["text"], "a was withdrawn")
        self.assertEqual(states["a"]["state"], "retracted")

    def test_wording_edit_keeps_the_old_print(self):
        before = graph.print_of(self.a, "note")
        self.a["data"]["note"] = "Two sitess fixed"
        self.assertEqual(self.states()["d"], "stale")
        self.a["stable"] = {"note": before}
        self.assertEqual(self.states()["d"], "current")

    def test_cycle_is_named(self):
        self.a["inputs"] = [graph.reads(self.c, "missing")]
        with self.assertRaisesRegex(ValueError, "Circular dependency: a → c → b → a"):
            graph.evaluate(self.rows)

    def test_downstream_is_transitive_and_ordered(self):
        self.assertEqual(graph.downstream(self.rows, "a"), ["b", "c", "d"])
        self.assertEqual(graph.downstream(self.rows, "c"), [])


class ScaleTests(unittest.TestCase):
    def test_a_long_chain_is_judged(self):
        link = lambda n: [{"from": str(n-1), "field": "x", "print": graph.fingerprint(None), "was": ""}] if n else []
        rows = {str(n): dict(record=str(n), op="set", data={}, inputs=link(n)) for n in reversed(range(5000))}
        self.assertEqual(graph.order(rows)[:3], ["0", "1", "2"])
        self.assertEqual(len(graph.downstream(rows, "0")), 4999)
        self.assertEqual({s["state"] for s in graph.evaluate(rows).values()}, {"current"})
