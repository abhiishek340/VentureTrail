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

    def test_preview_shows_the_impact_and_changes_nothing(self):
        before = self.p.rows()
        seen = self.p.exclude("DAT-1", 3, "Duplicate of 1002", preview=True)
        self.assertIsNone(seen.change)
        self.assertEqual(self.p.rows(), before)
        done = self.p.exclude("DAT-1", 3, "Duplicate of 1002", token=seen.token)
        strip = [(a["record"], a["after"], a["fields"]) for a in seen.impact["affected"]]
        self.assertEqual(strip, [(a["record"], a["after"], a["fields"]) for a in done.impact["affected"]])

    def test_confirmation_must_match_the_preview(self):
        seen = self.p.exclude("DAT-1", 3, "Duplicate of 1002", preview=True)
        with self.assertRaisesRegex(ValueError, "Preview the correction again"):
            self.p.exclude("DAT-1", 2, "Duplicate of 1003", token=seen.token)
        self.p.update("finance", {"cash": 17000}, "New balance")
        with self.assertRaisesRegex(ValueError, "changed after this preview"):
            self.p.exclude("DAT-1", 3, "Duplicate of 1002", token=seen.token)

    def test_undo_restores_the_conclusions_and_keeps_the_history(self):
        change = self.p.exclude("DAT-1", 3, "Duplicate of 1002").change
        undone = self.p.undo(change)
        self.assertEqual(undone.impact["restored"], ["decide", "spec", "verify", "launch"])
        self.assertEqual(self.stale(), set())
        self.assertEqual(self.p.get("result")["computed"]["verdict"], "met")
        self.assertEqual([c["kind"] for c in self.p.ledger.changes()[-2:]], ["correct", "undo"])
        self.assertEqual(len(self.p.ledger.history("DAT-1")), 3)
        self.p.undo(undone.change)
        self.assertEqual(self.p.get("result")["computed"]["verdict"], "missed")

    def test_undo_refuses_to_overwrite_later_work(self):
        change = self.p.exclude("DAT-1", 3, "Duplicate of 1002").change
        self.p.exclude("DAT-1", 1, "Refunded")
        with self.assertRaisesRegex(ValueError, "Undo that one first"):
            self.p.undo(change)

    def test_undoing_an_addition_withdraws_it(self):
        added = self.p.add("claim", dict(statement="Referrals repeat", kind="belief"))
        self.p.undo(added.change)
        self.assertEqual(self.p.states()["CLM-1"]["state"], "retracted")

    def test_late_correction_after_other_work_keeps_that_work(self):
        self.p.ledger.clock.set("2026-04-20")
        self.p.update("market", {"competitor": "A new free tool"}, "Seen at a fair")
        self.p.exclude("DAT-1", 3, "Duplicate of 1002")
        self.assertEqual(self.p.get("market")["data"]["competitor"], "A new free tool")
        self.assertEqual(self.stale(), {"decide", "spec", "verify", "launch", "pricing", "finance"})

    def test_retry_returns_the_first_change(self):
        first = self.p.exclude("DAT-1", 3, "Duplicate of 1002", request="r1")
        again = self.p.exclude("DAT-1", 3, "Duplicate of 1002", request="r1")
        self.assertEqual((again.change, again.replayed), (first.change, True))
        self.assertEqual(len(self.p.ledger.history("DAT-1")), 2)
        with self.assertRaisesRegex(ValueError, "already excluded"):
            self.p.exclude("DAT-1", 3, "Duplicate of 1002", request="r2")
