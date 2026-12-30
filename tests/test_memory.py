import json
import sqlite3
import unittest

from support import Clock, TempCase
from vtlib import evidence, keep, memory, views
from vtlib.engine import Project
from vtlib.store import Ledger


class MemoryCase(TempCase):
    def setUp(self):
        super().setUp()
        self.ledger = Ledger(self.dir/"p.db", clock=Clock())
        self.addCleanup(lambda: self.ledger.close())
        self.p = Project(self.ledger)

    def fact(self, value, since=None, subject="Acme", attribute="plan", **more):
        return self.p.add("fact", dict(dict(subject=subject, attribute=attribute, value=value, since=since, origin="stated"), **more)).record

    def lines(self):
        return memory.fact_lines(self.p.rows(), self.p.states(), self.ledger.today())

    def phases(self):
        return {v["record"]: (v["phase"], v["until"]) for line in self.lines() for v in line["values"]}


class FactTests(MemoryCase):
    def test_a_later_value_ends_the_earlier_one_until_it_is_undone(self):
        self.fact("Basic", "2026-01-05")
        change = self.p.add("fact", dict(subject="ACME", attribute="Plan", value="Pro", since="2026-02-01", origin="stated")).change
        self.assertEqual(self.phases(), {"FCT-1": ("past", "2026-02-01"), "FCT-2": ("now", None)})
        self.p.undo(change)
        self.assertEqual(self.phases(), {"FCT-1": ("now", None)})

    def test_two_values_for_one_moment_are_a_conflict_and_nothing_is_replaced(self):
        self.fact("10", "2026-01-05", attribute="seats")
        self.fact("12", "2026-01-05", attribute="seats")
        found = memory.conflicts(self.p.rows(), self.p.states(), self.ledger.today())
        self.assertEqual([v["record"] for v in found[0]["values"]], ["FCT-1", "FCT-2"])
        self.assertIn("Contradicted by FCT-2", memory.label(self.p.rows(), self.p.states(), "FCT-1"))

    def test_same_number_written_differently_and_other_periods_do_not_conflict(self):
        self.fact("$1,200", attribute="price", period="year")
        self.fact("1200.0", attribute="price", period="year")
        self.fact("110", attribute="price", period="month")
        self.assertEqual(memory.conflicts(self.p.rows(), self.p.states()), [])

    def test_an_undated_value_is_never_given_a_date(self):
        self.fact("Basic")
        self.fact("Pro", "2026-02-01")
        self.assertEqual({v[0] for v in self.phases().values()}, {"conflict"})


class OriginTests(MemoryCase):
    def test_an_inference_is_not_evidence(self):
        self.fact("Pro", origin="inferred")
        self.p.add("claim", dict(statement="Acme pays for Pro", kind="belief"), [{"from": "FCT-1", "role": "supports"}])
        found = views.standing(self.p.rows(), self.p.states(), "CLM-1")
        self.assertEqual((found["verdict"], found["ignored"][0]["why"]), ("unsupported", views.NOT_EVIDENCE))
        self.assertEqual(memory.label(self.p.rows(), self.p.states(), "FCT-1"), "Inference, not evidence")

    def test_an_inference_needs_evidence_to_become_more(self):
        self.fact("Pro", origin="inferred")
        with self.assertRaisesRegex(ValueError, "Link the evidence"):
            self.p.update("FCT-1", {"origin": "observed"}, "Sounds right")
        self.p.add("source", dict(title="Invoice", kind="document", ref="inv 7", observed="2026-02-20", quality="firsthand"))
        self.p.update("FCT-1", {"origin": "observed"}, "Invoice shows it", links=[{"from": "SRC-1", "role": "supports"}])
        self.assertEqual(self.p.get("FCT-1")["data"]["origin"], "observed")


class EntityTests(MemoryCase):
    def person(self, name, **more):
        return self.p.add("person", dict(name=name, **more)).record

    def pairs(self):
        return [tuple(d["records"]) for d in memory.duplicates(self.p.rows())]

    def test_suggestions_and_remembered_refusals(self):
        self.person("Ann Marsh", handles=["ann@acme.example"])
        self.person("A. Marsh", handles=["ANN@acme.example"])
        self.person("Anna Marsh")
        self.person("Annn Marsh")
        self.assertIn(("PER-1", "PER-2"), self.pairs())
        self.assertIn(("PER-1", "PER-4"), self.pairs())
        self.p.update("PER-1", {"different_from": ["PER-4"]}, "Two people")
        self.assertNotIn(("PER-1", "PER-4"), self.pairs())

    def test_a_shared_office_number_identifies_nobody(self):
        for n in range(6):
            self.person(f"Person {n}", handles=["+1 555 0100"])
        self.assertEqual(self.pairs(), [])

    def test_joining_counts_an_interviewee_once_and_can_be_undone(self):
        told = dict(observed="2026-02-01", segment="Shops", basis="firsthand", past_behavior="Wrote it down", tags=["paper"])
        self.person("Ann Marsh")
        self.person("A. Marsh")
        for name in ("Ann Marsh", "A. Marsh"):
            self.p.add("interview", dict(told, participant=name))
        count = lambda: views.interviews(self.p.rows(), self.p.states())
        self.assertEqual(count()["people"], 2)
        change = self.p.update("PER-2", {"same_as": "PER-1"}, "Same person").change
        self.assertEqual((count()["people"], count()["themes"][0]["people"], count()["segments"]), (1, 1, {"Shops": 1}))
        self.p.undo(change)
        self.assertEqual(count()["people"], 2)

    def test_pointing_at_the_wrong_kind_is_refused(self):
        self.person("Ann")
        self.p.add("company", dict(name="Acme"))
        for wrong in ("ORG-1", "PER-9", "PER-1"):
            with self.assertRaises(ValueError):
                self.p.update("PER-1", {"same_as": wrong}, "x")

    def test_almost_the_same_statement_unless_it_says_the_opposite(self):
        for text in ("Small shops pay for repair kits every year", "Small shops pay for repair kits each and every year",
                     "Small shops do not pay for repair kits every year", "Small shops pay for 3 repair kits every year"):
            self.p.add("claim", dict(statement=text, kind="belief"))
        self.assertEqual([f["records"] for f in memory.restatements(self.p.rows())], [["CLM-1", "CLM-2"]])


class SharingTests(MemoryCase):
    def test_only_what_was_shared_is_visible_elsewhere(self):
        self.ledger.create_project("First")
        self.p.add("lesson", dict(statement="Charge before building", applies_to="new products", origin="observed", learned="2026-02-01"))
        self.p.add("lesson", dict(statement="Secret supplier terms", applies_to="buying", origin="observed", learned="2026-02-01"))
        self.ledger.create_project("Second")
        second = Ledger(self.ledger.path, "second", self.ledger.clock)
        self.addCleanup(second.close)
        self.ledger.wanted = "first"
        self.assertEqual(memory.shared_records(second), [])
        self.p.share("LES-1", "Useful everywhere")
        found = memory.shared_records(second)
        self.assertEqual([f["record"] for f in found], ["LES-1"])
        self.assertNotIn("Secret", json.dumps(found))
        answer = memory.recall(Project(second), "Which lessons apply here?", found)
        self.assertIn("Charge before building", " ".join(answer["lines"]))
        fact = self.p.add("fact", dict(subject="Alder", attribute="plan", value="annual", origin="stated")).record
        self.p.share(fact, "Both sell to Alder")
        shared = memory.shared_records(second)
        self.assertIn("annual", " ".join(memory.recall(Project(second), "What plan is Alder on?", shared)["lines"]))
        self.assertEqual([m["record"] for m in memory.match_shared(shared, "alder")], [fact])
        self.assertEqual(memory.match_shared(shared, "supplier"), [])
        self.p.unshare(fact, "No longer")
        self.p.unshare("LES-1", "No longer")
        self.assertEqual(memory.shared_records(second), [])
        with self.assertRaisesRegex(ValueError, "Use share"):
            self.p.add("share", dict(record="LES-1", reason="x"))


class EraseTests(MemoryCase):
    TEXT = b"Nadia told us about her divorce."

    def setUp(self):
        super().setUp()
        evidence.import_document(self.p, "call.md", self.TEXT, dict(observed="2026-02-01", kind="interview", quality="firsthand"))
        self.p.add("claim", dict(statement="People are busy", kind="belief"), [{"from": "SRC-1", "role": "supports"}])
        self.p.update("SRC-1", {"limitation": "Nadia only"}, "Mentions Nadia")

    def erase(self, record="SRC-1"):
        return memory.erase(self.ledger, record, memory.erase_plan(self.ledger, record)["code"])

    def test_the_text_leaves_the_file_and_the_rest_still_verifies(self):
        self.erase()
        self.assertEqual(keep.verify(self.ledger)["revisions"], 3)
        self.assertEqual(self.p.states()["CLM-1"]["state"], "stale")
        views.timeline(self.ledger)
        memory.recall(self.p, "What changed last week?")
        self.ledger.close()
        raw = (self.dir/"p.db").read_bytes()
        for word in (b"Nadia", b"divorce"):
            self.assertNotIn(word, raw)
        self.ledger = Ledger(self.dir/"p.db", clock=Clock())

    def test_history_is_locked_again_afterwards(self):
        self.erase()
        for statement in ("UPDATE revisions SET body='{}'", "DELETE FROM revisions", "UPDATE changes SET reason='x'", "DELETE FROM changes"):
            with self.assertRaisesRegex(sqlite3.IntegrityError, "immutable"):
                self.ledger.db.execute(statement)

    def test_the_same_file_cannot_come_back(self):
        self.erase()
        with self.assertRaisesRegex(ValueError, "erased from this project on purpose"):
            evidence.import_document(self.p, "again.md", self.TEXT, dict(observed="2026-02-01", kind="interview", quality="firsthand"))

    def test_an_old_preview_or_copied_values_stop_it(self):
        plan = memory.erase_plan(self.ledger, "SRC-1")
        self.p.add("claim", dict(statement="Another", kind="belief"))
        with self.assertRaisesRegex(ValueError, "Look at it again"):
            memory.erase(self.ledger, "SRC-1", plan["code"])
        evidence.import_csv(self.p, "s.csv", b"a\n1\n", dict(observed="2026-02-01"))
        self.p.add("calculation", dict(title="n", formula="count_rows", inputs={}), [{"from": "DAT-1", "field": "rows", "to": "inputs.rows"}])
        with self.assertRaisesRegex(ValueError, "CAL-1 took values"):
            self.erase("DAT-1")


class RecallTests(MemoryCase):
    def setUp(self):
        super().setUp()
        clock = self.ledger.clock
        choice = dict(question="How do we charge?", options=["Per seat", "Flat fee"], verdict="go", choice="Per seat", rationale="Bigger teams pay more",
                      opportunity_cost="Simplicity", downside="Harder to explain", owner="Kim", revisit="2027-01-01")
        clock.set("2025-11-20")
        self.p.add("source", dict(title="Five pricing calls", kind="interview", ref="calls.md", observed="2025-11-10", quality="firsthand"))
        self.p.add("decision", choice, [{"from": "SRC-1", "role": "supports"}], "Decide pricing")
        self.p.add("assumption", dict(statement="Buyers know their seat count", impact=4, uncertainty=4, status="open"))
        clock.set("2026-02-20")
        self.p.update("DEC-1", dict(choice="Flat fee", rationale="Nobody knew their seat count"), "Change pricing")
        self.p.update("ASM-1", dict(status="failed"), "Three calls")
        clock.set("2026-03-01")

    def ask(self, question):
        answer = memory.recall(self.p, question)
        return answer, "\n".join(answer["lines"]+answer["gaps"])

    def test_a_past_decision_and_what_became_of_it(self):
        answer, text = self.ask("What did we decide about how we charge three months ago?")
        self.assertEqual(answer["day"], "2025-12-01")
        self.assertIn("→ Per seat", text)
        self.assertIn("Since then it changed on 2026-02-20: How do we charge? → Flat fee", text)

    def test_why_with_its_evidence(self):
        _, text = self.ask("Why did we reject charging per seat?")
        self.assertIn("Nobody knew their seat count", text)
        self.assertIn("Five pricing calls (SRC-1)", text)

    def test_what_depends_on_a_record(self):
        _, text = self.ask("Which decisions depend on SRC-1?")
        self.assertIn("DEC-1, current", text)

    def test_what_was_wrong_and_what_changed(self):
        self.assertIn("ASM-1", self.ask("What assumptions were proven wrong?")[1])
        changed = self.ask("What changed since 2026-02-15?")[1]
        self.assertIn("Change pricing", changed)
        self.assertNotIn("Decide pricing", changed)

    def test_silence_is_said_and_not_filled(self):
        answer, text = self.ask("What did we decide about hiring lawyers?")
        self.assertEqual(answer["lines"], [])
        self.assertIn("Nothing recorded answers this", text)


class ReadingTests(unittest.TestCase):
    def test_kinds(self):
        read = lambda text, kind=None, applies=None: memory.reading(text, kind, "stated", None, applies, "2026-03-01")[0]
        self.assertEqual(read("Acme | plan | Pro"), "fact")
        self.assertEqual(read("Kim prefers short updates"), "preference")
        self.assertEqual(read("Charge first", applies="launches"), "lesson")
        with self.assertRaisesRegex(ValueError, "Say what this is"):
            read("The sky is blue")
        with self.assertRaisesRegex(ValueError, "Write a fact as"):
            read("Acme pays", "fact")


if __name__ == "__main__":
    unittest.main()
