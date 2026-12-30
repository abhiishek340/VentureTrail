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

    def test_several_edits_of_one_record_can_be_undone_and_redone(self):
        cash = lambda: self.p.get("finance")["data"]["cash"]
        first, second = (self.p.update("finance", {"cash": n}, "Count").change for n in (1, 2))
        with self.assertRaisesRegex(ValueError, f"edited again in change {second}"):
            self.p.undo(first)
        back = self.p.undo(second).change
        self.assertEqual(cash(), 1)
        with self.assertRaisesRegex(ValueError, "already undone"):
            self.p.undo(second)
        self.p.undo(first)
        self.assertEqual(cash(), 18000)
        with self.assertRaisesRegex(ValueError, "already undone"):
            self.p.undo(first)
        self.assertIn(back, [c["id"] for c in self.p.ledger.changes()])

    def test_undoing_an_undo_brings_the_change_back(self):
        from vtlib import views
        first = self.p.update("finance", {"cash": 1}, "Count").change
        self.p.undo(self.p.undo(first).change)
        self.assertEqual(self.p.get("finance")["data"]["cash"], 1)
        self.assertFalse(next(c for c in views.timeline(self.p.ledger) if c["id"] == first)["undone"])

    def test_an_edit_without_effect_has_no_change_number(self):
        """The number would be reused by the next change, so undoing it could undo somebody else's work."""
        self.assertIsNone(self.p.update("finance", {}, "Nothing new").change)

    def test_stage_status_agrees_with_record_states(self):
        self.assertEqual(stages.status(self.p.rows(), self.p.states())["launch"], "current")
        self.assertEqual({k for k, v in stages.status(self.p.rows(), self.p.states()).items() if v == "stale"}, set())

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


class StageCorrectionTests(unittest.TestCase):
    def test_a_corrected_stage_keeps_one_link_per_field(self):
        p = build()
        self.addCleanup(p.ledger.close)
        before = [(i["from"], i["field"]) for i in p.get("launch")["inputs"]]
        p.update("launch", {"channel": "By phone"}, "Easier")
        self.assertEqual([(i["from"], i["field"]) for i in p.get("launch")["inputs"]], before)
        p.update("finance", {"cash": 1000}, "Counted")
        self.assertEqual(len(p.states()["launch"]["reasons"]), 1)


class EvidenceLinkTests(unittest.TestCase):
    def setUp(self):
        self.p = p = build()
        self.addCleanup(p.ledger.close)
        for n in (1, 2):
            p.add("source", dict(title=f"Call {n}", kind="interview", ref="notes", observed="2026-03-01", quality="firsthand"))
        p.add("claim", dict(statement="Shops lose time", kind="belief"), [{"from": "SRC-1", "role": "supports"}, {"from": "SRC-2", "role": "supports"}])

    def sides(self):
        return {(i["from"], i["role"]) for i in self.p.get("CLM-1")["inputs"]}

    def test_a_claim_recovers_after_its_source_is_withdrawn(self):
        self.p.retract("SRC-1", "Asked to be removed")
        with self.assertRaisesRegex(ValueError, "SRC-1 was withdrawn"):
            self.p.update("CLM-1", {}, "Still holds")
        self.p.update("CLM-1", {}, "Holds without it", unlink=["SRC-1"])
        self.assertEqual(self.p.states()["CLM-1"]["state"], "current")
        self.assertEqual(self.sides(), {("SRC-2", "supports")})

    def test_naming_a_record_again_changes_its_side(self):
        done = self.p.update("CLM-1", {}, "I misread it", links=[{"from": "SRC-2", "role": "contradicts"}])
        self.assertEqual(done.impact["affected"][0]["fields"],
                         [dict(field="evidence", was="supports SRC-1, supports SRC-2", now="supports SRC-1, contradicts SRC-2")])
        self.assertEqual(self.sides(), {("SRC-1", "supports"), ("SRC-2", "contradicts")})

    def test_a_carried_value_cannot_lose_its_origin(self):
        with self.assertRaisesRegex(ValueError, "takes a value from DAT-1"):
            self.p.update("CAL-1", {}, "Typed instead", unlink=["DAT-1"])
        with self.assertRaisesRegex(ValueError, "no link to SRC-9"):
            self.p.update("CLM-1", {}, "Typo", unlink=["SRC-9"])
