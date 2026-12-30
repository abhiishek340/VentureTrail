"""Five defects found by an outside review of 1.0.0, each reproduced before it was fixed."""
import json
import random
import re
import subprocess
import sys
import unittest
from pathlib import Path

from story import answer, build
from support import SCRIPTS, Clock, TempCase
from test_release_evidence import CHECK, CLEAN
from vtlib import evidence, guides, receipts, stages
from vtlib.engine import Project
from vtlib.release import readiness
from vtlib.store import Ledger


def report(passed=3, failed=0, at="2026-03-21T09:00:00Z"):
    cases = '<testcase name="p"/>'*passed+'<testcase name="f"><failure/></testcase>'*failed
    stamp = f' timestamp="{at}"' if at else ""
    return f"<testsuite name='s'{stamp}>{cases}</testsuite>".encode()


class NewerFailingReportTests(unittest.TestCase):
    def setUp(self):
        self.p = p = build()
        self.addCleanup(p.ledger.close)
        p.import_receipt("unit.xml", CLEAN, "demo-42")
        answer(p, "verify", CHECK, [{"from": "RCP-1", "role": "supports"}])
        answer(p, "launch", {k: v for k, v in p.get("launch")["data"].items() if k != "sources"})
        p.review("launch", "Kim", "approved", "Read it", p.content("launch"))
        self.assertEqual(self.missing(), {})

    def missing(self):
        p = self.p
        checks = readiness(p.rows(), p.states(), p.ledger.today())["checks"]
        return {c["check"]: c["detail"] for c in checks if not c["ok"]}

    def tests(self):
        return self.missing().get("Tests passed for this revision", "")

    def test_newer_failure_blocks_and_says_why(self):
        self.p.import_receipt("unit.xml", report(2, 1), "demo-42")
        self.assertIn("RCP-2", self.tests())
        self.assertIn("1 failed", self.tests())

    def test_a_later_full_pass_clears_it(self):
        self.p.import_receipt("unit.xml", report(2, 1), "demo-42")
        self.p.import_receipt("unit.xml", report(3, 0, "2026-03-21T10:00:00Z"), "demo-42")
        self.assertEqual(self.missing(), {})

    def test_an_older_failure_imported_late_does_not_block(self):
        self.p.import_receipt("unit.xml", report(2, 1, "2026-03-19T09:00:00Z"), "demo-42")
        self.assertEqual(self.missing(), {})

    def test_another_suite_must_pass_on_its_own(self):
        self.p.import_receipt("browser.xml", report(2, 1), "demo-42")
        self.p.import_receipt("unit.xml", report(3, 0, "2026-03-21T10:00:00Z"), "demo-42")
        self.assertIn("browser.xml", self.tests())
        self.p.import_receipt("retry-7.xml", report(3, 0, "2026-03-21T11:00:00Z"), "demo-42", suite="browser.xml")
        self.assertEqual(self.missing(), {})

    def test_a_smaller_rerun_does_not_hide_a_failure(self):
        self.p.import_receipt("unit.xml", report(9, 1), "demo-42")
        self.p.import_receipt("unit.xml", report(1, 0, "2026-03-21T10:00:00Z"), "demo-42")
        self.assertIn("fewer tests", self.tests())

    def test_unknown_order_needs_a_person(self):
        self.p.import_receipt("unit.xml", report(2, 1, None), "demo-42")
        self.assertIn("no time", self.tests())
        self.p.retract("RCP-2", "From an unsaved working copy")
        self.assertEqual(self.missing(), {})

    def test_same_moment_with_different_outcomes_needs_a_person(self):
        ran = self.p.get("RCP-1")["data"]["ran_at"]
        self.p.import_receipt("unit.xml", report(2, 1, ran), "demo-42")
        self.assertIn("same time", self.tests())

    def test_other_revisions_do_not_count(self):
        self.p.import_receipt("unit.xml", report(2, 1), "demo-43")
        self.assertEqual(self.missing(), {})

    def test_short_and_long_commit_names_are_one_revision(self):
        full = "781bc3ddf7e497787b7c3d1ac54adc41dcffe042"
        self.assertTrue(receipts.same_revision(full, full[:7]))
        for a, b in ((full, full[:6]), ("demo-4", "demo-42"), (full, "881bc3d")):
            self.assertFalse(receipts.same_revision(a, b))

    def test_today_mentions_it(self):
        from vtlib import views
        self.p.import_receipt("unit.xml", report(2, 1), "demo-42")
        found = views.today(self.p.rows(), self.p.states(), self.p.ledger.today())
        self.assertIn("1 failed", next(i["why"] for i in found if i["record"] == "verify"))


class ChangedObjectiveTests(unittest.TestCase):
    AFTER = {"experiment", "result", "decide", "spec", "verify", "launch"}

    def setUp(self):
        self.p = build()
        self.addCleanup(self.p.ledger.close)

    def stale(self):
        return {k for k, s in self.p.states().items() if s["state"] == "stale"}

    def test_objective_and_limits_reopen_what_rests_on_them(self):
        for fields in (dict(objective="Ten paid customers"), dict(constraint="Budget of 500, not 5,000"),
                       dict(constraint="Zero engineer hours"), dict(constraint="A decision by Friday")):
            with self.subTest(fields):
                change = self.p.update("brief", fields, "Changed").change
                self.assertEqual(self.stale(), self.AFTER)
                reasons = self.p.states()["decide"]["reasons"]
                self.assertIn(f"brief · {next(iter(fields))} changed from", reasons[0]["text"])
                self.p.undo(change)
                self.assertEqual(self.stale(), set())

    def test_a_linked_assumption_and_decision_follow_the_objective(self):
        link = [{"from": "brief", "field": "objective", "role": "uses"}]
        self.p.add("assumption", dict(statement="Three is enough", impact=5, uncertainty=3, status="open"), link)
        self.p.update("brief", dict(objective="Ten paid customers"), "Changed")
        self.assertIn("ASM-1", self.stale())

    def test_projects_saved_before_the_link_existed_are_covered(self):
        """Old revisions have no link to the brief. The one in force when they were saved is the baseline."""
        from unittest import mock
        old = {k: dict(v, needs={p: f for p, f in v["needs"].items() if p != "brief" or k == "research"})
               for k, v in stages.STEPS.items()}
        with mock.patch.dict(stages.STEPS, old):
            p = build()
        self.addCleanup(p.ledger.close)
        self.assertEqual({k for k, s in p.states().items() if s["state"] == "stale"}, set())
        code = p.content("launch")
        p.update("brief", dict(objective="Ten paid customers"), "Changed")
        self.assertEqual({k for k, s in p.states().items() if s["state"] == "stale"}, self.AFTER)
        self.assertEqual(p.content("launch"), code)


class RefreshedTableTests(TempCase):
    def bring(self, text, key=None, exclude=()):
        p = Project(Ledger(":memory:", clock=Clock()))
        self.addCleanup(p.ledger.close)
        evidence.import_csv(p, "s.csv", text.encode(), dict(observed="2026-02-20"), key=key)
        for row, why in exclude:
            p.exclude("DAT-1", row, why)
        return p

    def refresh(self, p, text, **options):
        evidence.reimport(p, "DAT-1", text.encode(), "New export", **options)
        data = p.get("DAT-1")["data"]
        return [(tuple(r["values"][c] for c in data["columns"]), r["excluded"]) for r in data["rows"]]

    def test_one_of_two_identical_sales_stays_counted(self):
        p = self.bring("site,paid\nA,240\nA,240\n", exclude=[(2, "Billed twice")])
        for more in ("B,100\n", "B,100\nC,5\n", "D,1\nB,100\nC,5\n"):
            rows = self.refresh(p, "site,paid\nA,240\n"+more+"A,240\n")
            self.assertEqual([w for v, w in rows if v == ("A", "240")], [None, "Billed twice"])

    def test_a_vanished_twin_needs_an_answer(self):
        p = self.bring("site,paid\nA,240\nA,240\n", exclude=[(2, "Billed twice")])
        with self.assertRaisesRegex(ValueError, "cannot tell"):
            self.refresh(p, "site,paid\nA,240\nB,1\n")
        self.assertEqual(self.refresh(p, "site,paid\nA,240\nB,1\n", vanished="excluded")[0], (("A", "240"), None))

    def test_a_vanished_twin_can_stay_excluded(self):
        p = self.bring("site,paid\nA,240\nA,240\n", exclude=[(2, "Billed twice")])
        self.assertEqual(self.refresh(p, "site,paid\nA,240\nB,1\n", vanished="counted")[0], (("A", "240"), "Billed twice"))

    def test_an_edited_row_keeps_its_exclusion_by_key(self):
        p = self.bring("order,paid\n1,240\n2,240\n", "order", [(2, "Test order")])
        self.assertEqual(self.refresh(p, "order,paid\n2,250\n1,240\n"), [(("2", "250"), "Test order"), (("1", "240"), None)])

    def test_a_repeated_key_that_a_person_counted_stays_counted(self):
        p = self.bring("order,paid\n1,240\n1,100\n", "order")
        p.include("DAT-1", 2, "Paid in two parts")
        self.assertEqual([w for _, w in self.refresh(p, "order,paid\n1,240\n1,100\n2,5\n")], [None]*3)

    def test_reordering_does_not_swap_which_repeat_counts(self):
        p = self.bring("order,paid\n1,240\n1,100\n", "order")
        rows = dict(self.refresh(p, "order,paid\n1,100\n1,240\n2,5\n"))
        self.assertIsNone(rows["1", "240"])
        self.assertEqual(rows["1", "100"], "Repeats order 1 from row 2")

    def test_a_repeat_left_alone_is_counted_again(self):
        p = self.bring("order,paid\n1,240\n1,100\n", "order")
        self.assertEqual(self.refresh(p, "order,paid\n1,100\n"), [(("1", "100"), None)])

    def test_random_refreshes_keep_the_number_of_excluded_copies(self):
        rng = random.Random(7)
        for _ in range(60):
            rows = [f"{rng.choice('AB')},{rng.choice('12')}" for _ in range(rng.randint(2, 8))]
            marked = rng.sample(range(len(rows)), rng.randint(0, len(rows)-1))
            p = self.bring("site,paid\n"+"\n".join(rows)+"\n", exclude=[(n+1, "No") for n in marked])
            new = rows+[f"{rng.choice('AB')},{rng.choice('12')}" for _ in range(rng.randint(1, 4))]
            rng.shuffle(new)
            got = self.refresh(p, "site,paid\n"+"\n".join(new)+"\n")
            for value in set(rows):
                self.assertEqual(sum(",".join(v) == value and w is not None for v, w in got),
                                 sum(rows[n] == value for n in marked))


class OneStateTests(TempCase):
    """An expired source must look the same everywhere."""

    def setUp(self):
        super().setUp()
        self.path = self.dir/"p.db"
        p = build(self.path)
        p.add("source", dict(title="Survey", kind="web", ref="u", observed="2026-03-01", quality="reported", expires="2026-03-25"))
        item = stages.template("research", p.rows(), p.states())
        item.update(data=p.get("research")["data"], links=[{"from": "SRC-1", "role": "supports"}])
        p.record_stage(item)
        p.ledger.close()

    def vt(self, *args, ok=True):
        run = subprocess.run([sys.executable, str(SCRIPTS/"vt.py"), "--db", str(self.path), *args], cwd=self.dir,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, check=False)
        self.assertEqual(run.returncode == 0, ok, run.stdout+run.stderr)
        return run.stdout+run.stderr

    def test_every_command_agrees(self):
        self.assertRegex(self.vt("status"), r"(?m)^research +stale")
        self.assertTrue(self.vt("next", "market").startswith("research (stale)"))
        self.assertIn("SRC-1 needs review first", self.vt("report").split("## Market")[0])
        self.assertIn("review first: research", self.vt("template", "market", ok=False))
        self.assertIn("review first: research", self.vt("prompt", "market", ok=False))
        self.assertIn("[stale]", self.vt("trace", "research"))
        self.assertIn("SRC-1", self.vt("today"))
        self.vt("export", "out.json")
        found = {r["record"]: r["state"] for r in json.loads((self.dir/"out.json").read_text())["records"]}
        self.assertEqual((found["SRC-1"], found["research"], found["brief"]), ("stale", "stale", "current"))

    def test_the_browser_agrees(self):
        from vtlib import api
        with_ledger = Ledger(self.path)
        self.addCleanup(with_ledger.close)
        p = Project(with_ledger)
        self.assertEqual({s["stage"]: s["state"] for s in api.state(p, {})["stages"]}["research"], "stale")
        with self.assertRaisesRegex(ValueError, "review first: research"):
            api.template(p, dict(stage="market"))

    def test_a_past_view_is_judged_by_its_own_day(self):
        self.assertRegex(self.vt("search", "Survey"), r"SRC-1 +stale")
        self.assertRegex(self.vt("search", "--as-of", "2026-03-22", "Survey"), r"SRC-1 +current")

    def test_only_one_module_evaluates_state(self):
        users = {f.name for f in (SCRIPTS/"vtlib").glob("*.py") if re.search(r"\bgraph\.evaluate\(", f.read_text())}
        self.assertEqual(users, {"state.py"})


class ProtocolTests(unittest.TestCase):
    PLAN = dict(hypothesis="Half finish", rival="Novelty", method="Watch ten set it up", metric="Finished", direction=">=",
                threshold=5, min_sample=5, deadline="2026-04-30")

    def setUp(self):
        self.p = build()
        self.addCleanup(self.p.ledger.close)
        self.p.ledger.clock.set("2026-03-21")

    def test_every_methodological_field_starts_a_new_protocol(self):
        changes = dict(hypothesis="People like it", method="Ask friends", metric="Compliments", direction="<=", threshold=9,
                       min_sample=3, deadline="2026-05-01", population="Friends", eligibility="Anyone", measurement="By memory",
                       stop_rule="Stop when it looks good")
        for name, value in changes.items():
            with self.subTest(name):
                self.p.ledger.clock.set("2026-03-21")
                key = self.p.add("experiment", self.PLAN).record
                self.assertEqual(self.p.get(key)["computed"], dict(registered="2026-03-21", protocol=1))
                self.p.ledger.clock.set("2026-03-25")
                self.p.update(key, {name: value}, "Changed")
                self.assertEqual(self.p.get(key)["computed"], dict(registered="2026-03-25", protocol=2))

    def test_editorial_changes_keep_the_registration(self):
        self.p.update("experiment", dict(rival="Free tools suffice"), "Another explanation")
        self.p.update("experiment", dict(method="Ofer a pilot"), "Typo", wording=True)
        self.assertEqual(self.p.get("experiment")["computed"], dict(registered="2026-03-01", protocol=1))

    def test_a_changed_method_makes_earlier_data_retrospective(self):
        self.assertEqual(self.p.get("result")["computed"]["timing"], "pre-registered")
        self.p.update("experiment", dict(method="Ask ten friends"), "New method")
        self.assertEqual(self.p.states()["result"]["state"], "stale")
        self.p.update("result", {}, "Same numbers")
        self.assertEqual(self.p.get("result")["computed"], dict(verdict="met", timing="retrospective", protocol=2))

    def test_a_method_changed_on_the_day_of_the_data(self):
        self.p.add("experiment", self.PLAN)
        measured = dict(experiment="EXP-1", value=5, sample=6, observed="2026-03-21", limitation="Small")
        self.p.add("measurement", measured)
        self.assertEqual(self.p.get("MEA-1")["computed"], dict(verdict="met", timing="same day", protocol=1))
        self.p.update("EXP-1", dict(threshold=4), "Lower")
        self.p.update("MEA-1", {}, "Same")
        self.assertEqual(self.p.get("MEA-1")["computed"], dict(verdict="met", timing="retrospective", protocol=2))
        self.p.ledger.clock.set("2026-03-23")
        self.p.add("measurement", dict(measured, observed="2026-03-22"))
        self.assertEqual(self.p.get("MEA-2")["computed"]["timing"], "pre-registered")

    def test_a_registration_kept_wrongly_by_1_0_is_corrected_on_reading(self):
        from unittest import mock
        old = lambda *a, **k: dict(registered="2026-03-01")
        with mock.patch.object(stages, "register", old), mock.patch.object(stages, "bound", lambda plan: {}), \
                mock.patch.object(stages, "inherit", lambda rows, history: rows):
            self.p.update("experiment", dict(method="Ask ten friends"), "New method")
            self.p.update("result", {}, "Same numbers")
            self.p.update("result", dict(limitation="Friends"), "Say so")
        self.assertEqual(self.p.get("experiment")["computed"]["registered"], "2026-03-21")
        reasons = self.p.states()["result"]["reasons"]
        self.assertIn("called pre-registered", reasons[0]["text"])

    def test_the_interface_never_calls_same_day_data_pre_registered(self):
        page = (Path(SCRIPTS).parent/"web/app.js").read_text()
        self.assertIn('"same day"', page)


if __name__ == "__main__":
    unittest.main()
