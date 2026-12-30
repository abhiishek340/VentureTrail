import unittest

from story import build
from vtlib import stages


class DuplicateOrderTests(unittest.TestCase):
    """One of three paid orders was a duplicate. Which conclusions change, and why?"""

    def setUp(self):
        self.p = build()
        self.addCleanup(self.p.ledger.close)

    def stale(self):
        return {k for k, v in self.p.states().items() if v["state"] == "stale"}

    def test_measured_value_comes_from_the_rows(self):
        self.assertEqual(self.p.get("result")["data"]["value"], 3)
        self.assertEqual(self.p.get("result")["computed"]["verdict"], "met")

    def test_numbers_recompute_and_judgements_reopen(self):
        effect = self.p.exclude("DAT-1", 3, "Duplicate of 1002").impact
        self.assertEqual(self.p.get("CAL-1")["computed"]["value"], 2)
        self.assertEqual(self.p.get("result")["data"]["value"], 2)
        self.assertEqual(self.p.get("result")["computed"]["verdict"], "missed")
        self.assertEqual(self.p.get("decide")["data"]["verdict"], "go", "a judgement is never rewritten")
        self.assertEqual(effect["reopened"], ["decide", "spec", "verify", "launch"])
        self.assertEqual(self.stale(), {"decide", "spec", "verify", "launch"})
        why = [r["text"] for r in self.p.states()["decide"]["reasons"]]
        self.assertEqual(why, ["result · value changed from 3 to 2", "result · verdict changed from met to missed"])

    def test_independent_work_is_preserved(self):
        effect = self.p.exclude("DAT-1", 3, "Duplicate of 1002").impact
        kept = {u["record"] for u in effect["unaffected"]}
        self.assertEqual(kept, {"brief", "research", "market", "experiment", "pricing", "finance"})

    def test_stage_status_agrees_with_record_states(self):
        self.assertEqual(stages.status(self.p.rows())["launch"], "current")
        self.assertEqual(stages.status(self.p.rows()), dict(stages.status(self.p.rows(), self.p.states())))

    def test_the_excluded_row_stays_with_its_reason(self):
        self.p.exclude("DAT-1", 3, "Duplicate of 1002")
        row = self.p.get("DAT-1")["data"]["rows"][2]
        self.assertEqual(row, dict(values=dict(order="1003", site="Library B", paid="240"), excluded="Duplicate of 1002"))

    def test_row_numbers_are_checked(self):
        for row in (0, 4, "3", True):
            with self.assertRaisesRegex(ValueError, "rows 1 to 3"):
                self.p.exclude("DAT-1", row, "x")
        self.p.exclude("DAT-1", 3, "Duplicate")
        with self.assertRaisesRegex(ValueError, "already excluded"):
            self.p.exclude("DAT-1", 3, "Duplicate")

    def test_an_unused_dataset_changes_nothing_else(self):
        before = self.p.states()
        data = dict(self.p.get("DAT-1")["data"], title="Another list")
        self.p.add("dataset", data)
        self.p.exclude("DAT-2", 1, "Test row")
        after = self.p.states()
        self.assertEqual({k: after[k] for k in before}, before)
