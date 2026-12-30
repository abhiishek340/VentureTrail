import unittest

from story import answer, build
from test_release_evidence import CHECK, CLEAN
from vtlib.release import readiness


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.p = p = build()
        self.addCleanup(p.ledger.close)
        p.import_receipt("r.xml", CLEAN, "demo-42")
        answer(p, "verify", CHECK, [{"from": "RCP-1", "role": "supports"}])
        data = p.get("launch")["data"]
        answer(p, "launch", {k: v for k, v in data.items() if k != "sources"})
        p.review("launch", "Kim", "approved", "Read it", p.content("launch"))

    def failing(self):
        p = self.p
        result = readiness(p.rows(), p.states(), p.ledger.today())
        return {c["check"]: c["detail"] for c in result["checks"] if not c["ok"]}

    def test_complete_release(self):
        self.assertEqual(self.failing(), {})

    def test_duplicate_order_blocks_it(self):
        self.p.exclude("DAT-1", 3, "Duplicate of 1002")
        self.assertIn("result · value changed from 3 to 2", self.failing()["The decision still stands"])

    def test_old_report(self):
        self.p.ledger.clock.set("2026-03-28")
        self.assertEqual(self.failing(), {"The test report is recent": "Tests ran 8 days ago (limit 7)"})

    def test_changed_draft_needs_a_new_review(self):
        self.p.update("launch", {"audience": "Everyone"}, "Wider")
        self.assertEqual(list(self.failing().values()), ["Earlier reviews were for a different version"])

    def test_owner_cannot_be_the_only_reviewer(self):
        self.p.retract("APR-1", "Replace")
        self.p.review("launch", " sam ", "approved", "Mine", self.p.content("launch"))
        self.assertEqual(list(self.failing().values()), ["Only the owner reviewed it"])

    def test_a_rejection_wins(self):
        self.p.review("launch", "Lee", "rejected", "Unclear", self.p.content("launch"))
        self.assertEqual(list(self.failing().values()), ["Rejected in APR-2"])

    def test_serious_risk_and_unfinished_work(self):
        self.p.add("risk", dict(title="Sends by mistake", likelihood=3, severity=4, mitigation="x", rollback="Flag",
                                owner="Sam", status="open"))
        self.p.add("task", dict(title="Fix refresh", acceptance="Gone", priority=5, status="doing", owner="Sam"))
        self.assertEqual(set(self.failing().values()), {"Sends by mistake", "Fix refresh"})
        self.p.update("RSK-1", {"status": "mitigated"}, "Preview only")
        self.p.update("TSK-1", {"status": "done"}, "Fixed")
        self.assertEqual(self.failing(), {})

    def test_an_approval_does_not_survive_changed_evidence(self):
        """Confirming the launch against new cash figures keeps its text, so only the evidence differs."""
        self.p.update("finance", {"cash": 1000}, "Counted again")
        self.p.update("launch", {}, "It still holds")
        self.assertEqual(self.p.states()["launch"]["state"], "current")
        self.assertEqual(self.failing(), {"Someone other than the owner approved this draft": "Earlier reviews were for a different version"})
        self.assertEqual(self.p.states()["APR-1"]["reasons"][0]["kind"], "reviewed")
        self.p.review("launch", "Kim", "approved", "Read with the new cash", self.p.content("launch"))
        self.assertEqual(self.failing(), {})

    def test_an_approval_returns_when_the_change_is_undone(self):
        change = self.p.update("finance", {"cash": 1000}, "Typo").change
        self.p.undo(change)
        self.assertEqual(self.failing(), {})

    def test_empty_project_is_not_ready(self):
        self.assertFalse(readiness({}, {}, self.p.ledger.today())["ready"])
        self.assertEqual(sum(not c["ok"] for c in readiness({}, {}, self.p.ledger.today())["checks"]), 5)
