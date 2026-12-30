"""Odd input, simultaneous requests and attempts to get around a limit."""
import io
import json
import threading

from support import Clock, TempCase
from test_runs import RunCase, step
from vtlib import api_work, auto_run, mcp, memory, roles, runners, runs, workflows
from vtlib.engine import Project
from vtlib.store import Ledger

ROWS = dict(title="Orders", ref="o.csv", observed="2026-02-01", quality="reported", columns=["id"])


class StepTests(RunCase):
    def approved(self):
        run = runs.start(self.p, "Tell people", [step("ok", "project-manager", gate=True), step("send", "marketing-strategist", "ok", effect="sends mail")], "test").record
        record = self.finish(run, "ok")
        self.p.review(record, "Ann", "approved", "Fine", self.p.content(record))
        return run

    def test_only_one_of_two_programs_gets_an_outside_action(self):
        for _ in range(8):
            run, gate, got = self.approved(), threading.Barrier(2), []

            def go(run=run, gate=gate, got=got):
                ledger = Ledger(self.dir/"p.db", clock=Clock("2026-03-02"))
                try:
                    gate.wait()
                    runs.begin(Project(ledger, base=self.dir), run, "send", "me")
                    got.append("yes")
                except ValueError:
                    got.append("no")
                finally:
                    ledger.close()
            both = [threading.Thread(target=go) for _ in "ab"]
            for t in both:
                t.start()
            for t in both:
                t.join(20)
            self.assertEqual(sorted(got), ["no", "yes"])
            self.assertEqual(runs.steps_of(self.p.rows(), run)["send"]["data"]["attempt"], 1)

    def test_a_tried_step_cannot_be_withdrawn_or_undone_to_try_again(self):
        run = self.approved()
        change = runs.begin(self.p, run, "send", "me").change
        with self.assertRaisesRegex(ValueError, "stays on record"):
            self.p.retract(runs.steps_of(self.p.rows(), run)["send"]["record"], "again")
        with self.assertRaisesRegex(ValueError, "stays on record"):
            self.p.undo(change)
        self.assertEqual(self.states(run)["send"], "unknown")

    def test_a_result_cannot_be_turned_into_a_failure(self):
        run = self.approved()
        with self.assertRaisesRegex(ValueError, "has a result"):
            runs.fail(self.p, run, "ok", "no", "me")

    def test_calls_at_the_same_time_share_what_is_left(self):
        plan = [step("a", "project-manager"), step("b", "project-manager", "a"), step("c", "project-manager", "a")]
        run = runs.start(self.p, "Plan", plan, "test", dict(usd=1.0, calls=4)).record
        good, first = json.dumps(self.answer("project-manager")), iter([.9])

        def ask(text, model=None, timeout=0, usd=None, stop=None):
            return runners.Reply(good, "stub", 1, 1, next(first, usd))
        auto_run.drive(self.p, run, "claude", ask=ask)
        self.assertLessEqual(runs.board(self.p, run)["used"]["usd"], 1.0)

    def test_odd_answers_of_a_model_fail_the_attempt_and_nothing_else(self):
        for inputs in (dict(rows=[dict(a=1)]), dict(rows=[], where="x"), dict(rows=[1]), dict(rows=3), [1], None):
            run = runs.start(self.p, "Count", [step("n", "financial-analyst"), step("b", "project-manager")], "test", dict(attempts=1)).record
            answers = {"n": dict(self.answer("financial-analyst"), sums=[dict(title="t", formula="count_rows", inputs=inputs, value=1)]), "b": self.answer("project-manager")}

            def ask(text, model=None, timeout=0, usd=None, stop=None, answers=answers):
                return runners.Reply(json.dumps(answers["n" if "on n" in text.split("\n")[0] else "b"]), "stub", 1, 1, None)
            auto_run.drive(self.p, run, "claude", ask=ask)
            self.assertEqual(self.states(run), dict(n="failed", b="done"), inputs)

    def test_a_basis_means_the_same_with_stray_spaces(self):
        self.p.add("source", dict(title="Calls", kind="interview", ref="calls.md", observed="2026-02-01", quality="firsthand"))
        (self.dir/"notes").mkdir()
        run = runs.start(self.p, "Check", [step("v", "evidence-verifier")], "test").record
        checked = lambda **item: [dict(claim="It holds", **item)]  # noqa: E731
        with self.assertRaisesRegex(ValueError, "on an assumption"):
            self.finish(run, "v", checked=checked(verdict="supported", basis="Assumption "))
        for basis in ("none", "nothing", "n/a"):
            self.finish(run, "v", checked=checked(verdict="not found", basis=basis))
        self.finish(run, "v", checked=checked(verdict="supported", basis="notes"))
        record = self.finish(run, "v", checked=checked(verdict="supported", basis=" SRC-1 "))
        self.assertIn("SRC-1", [i["from"] for i in self.p.get(record)["inputs"]])
        self.p.update("SRC-1", dict(scope="Two calls only"), "Fewer")
        self.assertEqual(self.states(run)["v"], "again")

    def test_a_ticked_suggestion_is_the_one_that_was_shown(self):
        run = runs.start(self.p, "Plan", [step("a", "project-manager")], "test").record
        self.finish(run, "a", tasks=[dict(title=t, acceptance="Done", owner="Sam") for t in ("Call Ann", "Call Ben")])
        shown = {p["data"]["title"]: p["id"] for p in api_work.READS["run"](self.p, dict(id=run))["suggested"]}
        api_work.WRITES["keep"](self.p, dict(run=run, chosen=[shown["Call Ann"]]))  # Another tab. Now the list is shorter.
        api_work.WRITES["keep"](self.p, dict(run=run, chosen=[shown["Call Ben"]]))
        self.assertEqual([r["data"]["title"] for r in self.p.rows().values() if r["type"] == "task"], ["Call Ann", "Call Ben"])
        with self.assertRaisesRegex(ValueError, "have changed"):
            api_work.WRITES["keep"](self.p, dict(run=run, chosen=[shown["Call Ben"]]))

    def test_an_automatic_step_cannot_wait_for_approval(self):
        plan = [dict(key="chk", auto="today", do="Look", needs=[], gate=True), step("x", "project-manager", "chk")]
        self.assertIn("nothing to approve", " ".join(workflows.plan_problems(plan, {})))


class InputTests(TempCase):
    def setUp(self):
        super().setUp()
        self.ledger = Ledger(self.dir/"p.db", clock=Clock())
        self.addCleanup(self.ledger.close)
        self.ledger.create_project("Test")
        self.p = Project(self.ledger)

    def test_numbers_in_a_dataset_are_refused_and_old_ones_still_searchable(self):
        with self.assertRaisesRegex(ValueError, "Row 1: write the value of id as text"):
            self.p.add("dataset", dict(ROWS, rows=[dict(values=dict(id=1), excluded=None)]))
        self.p.add("dataset", dict(ROWS, rows=[dict(values=dict(id="1"), excluded=None)]))
        rows = self.p.rows()
        rows["DAT-1"]["data"]["rows"][0]["values"]["id"] = 1
        self.assertEqual(memory.find(rows, self.p.states(rows), "orders")[0]["record"], "DAT-1")

    def test_no_message_ends_the_server(self):
        def call(name, given, **more):
            return dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(name=name, arguments=given, **more))
        lesson = dict(statement="s", applies_to="a", origin="stated", learned="2026-01-01")
        bad = [call("add", dict(type="calculation", data=dict(title="t", formula="count_rows", inputs=dict(rows=[1, 2])))), call("add", dict(type="lesson", data=lesson, links=[1])),
               call("add", dict(type="lesson", data=lesson, links=[{"from": ["SRC-1"]}])), call([], {}), call("today", {}, _meta=[1]),
               call("today", {}, _meta={"io.modelcontextprotocol/protocolVersion": [1]})]
        out = io.StringIO()
        mcp.serve(self.p, True, io.StringIO("".join(json.dumps(m)+"\n" for m in [*bad, dict(jsonrpc="2.0", id=9, method="ping")])), out)
        replies = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(len(replies), len(bad)+1)
        self.assertTrue(all("error" in r or r["result"].get("isError") for r in replies[:5]))
        self.assertIn("result", replies[-1])

    def fact(self, value, **more):
        self.p.add("fact", dict(subject="Acme", attribute="price", value=value, origin="stated", **more))

    def phases(self, day="2026-12-30"):
        import datetime as dt
        return [v["phase"] for v in memory.fact_lines(self.p.rows(), None, dt.date.fromisoformat(day))[0]["values"]]

    def test_a_value_that_starts_later_does_not_end_todays(self):
        self.fact("10", since="2026-01-01")
        self.fact("12", since="2027-06-01")
        self.assertEqual(self.phases(), ["now", "future"])
        said = "\n".join(memory.recall(self.p, "Acme price")["lines"])
        self.assertIn("price: 10 (FCT-1, Statement by a person)", said)
        self.assertIn("Expected from 2027-06-01", said)

    def test_an_ended_value_without_a_start_is_past(self):
        self.fact("Basic", until="2026-01-31")
        self.fact("Pro", since="2026-02-01")
        self.assertEqual(sorted(self.phases()), ["now", "past"])

    def test_two_values_in_force_without_dates_conflict_on_both_sides(self):
        self.fact("10")
        self.fact("12")
        self.fact("15", since="2026-01-01")
        self.assertEqual(self.phases(), ["conflict"]*3)

    def test_currencies_are_not_the_same_number(self):
        self.assertTrue(memory.differs("$100", "€100"))
        self.assertFalse(memory.differs("$1,000", "1000"))


class TidyTests(TempCase):
    def test_other_shapes_pass_through(self):
        for value in (None, 3, "x", dict(points="x"), dict(points=[1, dict(basis=3)])):
            self.assertEqual(roles.tidy(value), value)
