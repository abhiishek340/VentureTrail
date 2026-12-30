import json
import tempfile
import unittest
from pathlib import Path

from demo import DATA, fill, record, vt


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.db = vt.connect(":memory:")
        self.addCleanup(self.db.close)
        fill(self.db)

    def update(self, key, **changes):
        return vt.save(self.db, record(self.db, key, **changes))

    def computed(self,k):
        return vt.current(self.db)[k]["computed"]

    def test_integrity(self):
        self.assertIn("27 cards",vt.audit())

    def test_complete_and_prompts(self):
        rows = vt.current(self.db)
        self.assertEqual(set(DATA),set(vt.STEPS))
        self.assertEqual(set(vt.status(rows).values()),{"current"})
        for k in vt.STEPS:
            self.assertIn("Reference /",vt.prompt(k,rows))

    def test_out_of_order(self):
        with self.assertRaises(ValueError):
            vt.template("board",{})

    def test_correction(self):
        self.update("result",value=2)
        rows = vt.current(self.db)
        self.assertEqual(self.computed("result")["verdict"],"missed")
        self.assertEqual({k for k,v in vt.status(rows).items() if v=="stale"},
                         {"decide","spec","verify","launch","review","board"})
        self.assertNotIn("demo-42",vt.report(rows))
        self.assertEqual(len(vt.history(self.db)),len(DATA)+1)
        with self.assertRaises(ValueError):
            self.update("decide")
        self.update("decide",verdict="stop")
        with self.assertRaises(ValueError):
            self.update("spec")
        self.update("review")

    def stale(self):
        return {k for k,v in vt.status(vt.current(self.db)).items() if v=="stale"}

    def test_change_to_an_unread_field_reopens_nothing(self):
        self.update("decide",owner="Kim",revisit="2025-05-25")
        self.assertEqual(self.stale(),set())
        self.update("market",accounts=210)
        self.assertEqual(self.stale(),set())

    def test_change_to_a_read_field_reopens_its_readers(self):
        self.update("market",annual_price=200)
        self.assertEqual(self.stale(),{"pricing","finance","launch","board"})

    def test_a_different_likely_failure_reopens_the_stop_condition(self):
        self.update("spec",blocker="Reminders reach the wrong library")
        self.assertEqual(self.stale(),{"launch"})

    def test_correcting_back_restores_dependents_without_rework(self):
        self.update("result",value=2)
        self.assertIn("launch",self.stale())
        self.update("result",value=3)
        self.assertEqual(self.stale(),set())

    def test_reasons_reach_the_report(self):
        self.update("result",value=2)
        text = vt.report(vt.current(self.db))
        self.assertIn("result · value changed from 3 to 2",text)
        self.assertIn("verify needs review first",text)

    def test_threshold_moved_after_the_result_is_visible(self):
        self.update("experiment",threshold=2)
        self.assertIn("decide",self.stale())
        why = vt.graph.evaluate(vt.current(self.db))["result"]["reasons"]
        self.assertEqual([r["text"] for r in why],["experiment · threshold changed from 3 to 2"])

    def test_test_planned_after_measuring_is_labelled(self):
        self.assertEqual(self.computed("result")["timing"],"retrospective")

    def test_rule_date_survives_unrelated_edits_only(self):
        clock = __import__("demo").Clock()
        with vt.closing(vt.connect(":memory:",clock=clock)) as db:
            fill(db)
            self.assertEqual(vt.current(db)["result"]["computed"]["timing"],"pre-registered")
            clock.day = "2025-04-26"
            vt.save(db,record(db,"experiment",rival="Another explanation"))
            self.assertEqual(vt.current(db)["experiment"]["computed"]["registered"],"2025-03-01")
            vt.save(db,record(db,"experiment",threshold=2))
            self.assertEqual(vt.current(db)["experiment"]["computed"]["registered"],"2025-04-26")
            vt.save(db,record(db,"result"))
            self.assertEqual(vt.current(db)["result"]["computed"]["timing"],"retrospective")

    def test_outdated_document(self):
        item = record(self.db,"launch")
        self.update("finance",cash=12)
        with self.assertRaises(ValueError):
            vt.save(self.db,item)

    def test_conflicting_edit(self):
        item = record(self.db,"brief")
        self.update("brief",objective="Reduce churn")
        with self.assertRaises(ValueError):
            vt.save(self.db,item)

    def test_duplicate(self):
        self.update("brief")
        self.assertEqual(len(vt.history(self.db)),len(DATA))

    def test_unknown_evidence(self):
        for sources in [[],[{}],[{"date":"2999-01-01","ref":"future","supports":"price"}]]:
            with self.assertRaises(ValueError):
                self.update("market",sources=sources)

    def test_invalid_numbers(self):
        for value in [True,"3",float("nan"),float("inf"),None]:
            with self.assertRaises(ValueError):
                self.update("result",value=value)

    def test_inconclusive(self):
        for changes in [dict(sample=9),dict(observed="2025-04-01")]:
            self.update("result",**changes)
            self.assertEqual(self.computed("result")["verdict"],"inconclusive")

    def test_lower_is_better(self):
        self.update("experiment",direction="<=")
        self.update("result",value=4)
        self.assertEqual(self.computed("result")["verdict"],"missed")

    def test_money(self):
        self.assertEqual(self.computed("finance")["base"]["months_to_zero"],9)
        self.assertEqual(self.computed("finance")["downside"]["months_to_zero"],7.2)
        self.update("finance",monthly_in=3000)
        self.assertIsNone(self.computed("finance")["base"]["months_to_zero"])
        with self.assertRaises(ValueError):
            self.update("finance",downside_pct=101)

    def test_reachable(self):
        self.assertEqual(self.computed("market")["reachable_annual"],5760)
        with self.assertRaises(ValueError):
            self.update("market",reachable=201)

    def test_zero_test_green(self):
        for f in [dict(passed=0),dict(skipped=1),dict(failed=1)]:
            self.update("verify",**f)
            with self.assertRaises(ValueError):
                self.update("launch")

    def test_revision(self):
        with self.assertRaises(ValueError):
            self.update("launch",revision="demo-43")

    def test_resume(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"sample.db"
            db = vt.connect(path)
            fill(db)
            db.close()
            db = vt.connect(path)
            self.assertEqual(len(vt.current(db)),len(DATA))
            db.close()

    def test_example_field_mismatch_is_reported(self):
        DATA["brief"].insert(0,"extra")
        try:
            with self.assertRaisesRegex(ValueError,"does not match its fields"):
                record(self.db,"brief")
        finally:
            DATA["brief"].pop(0)

    def test_cycle(self):
        vt.STEPS["brief"]["parents"].append("result")
        try:
            with self.assertRaises(ValueError):
                vt.route("launch")
        finally:
            vt.STEPS["brief"]["parents"].pop()

    def test_cross_project(self):
        another = vt.connect(":memory:")
        self.addCleanup(another.close)
        fill(another)
        with self.assertRaises(ValueError):
            vt.save(another,record(self.db,"launch"))

    def test_next(self):
        self.assertTrue(vt.next_step("launch",{}).startswith("brief"))
        self.update("verify",passed=0)
        self.assertIn("Blocked",vt.next_step("launch",vt.current(self.db)))
        self.assertIn("standalone",vt.guide("board"))

    def test_synthetic_demo_matches(self):
        from subprocess import check_output
        import sys
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(check_output([sys.executable,str(root/"demo.py")],text=True),
                         (root/"examples/demo.md").read_text())
