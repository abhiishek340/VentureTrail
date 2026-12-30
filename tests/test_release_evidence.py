import unittest

from story import answer, build
from test_receipts import JUNIT

CLEAN = JUNIT.replace('<failure message="no"/>', "").replace("<skipped/>", "").replace('failures="1"', 'failures="0"') \
    .replace('skipped="1"', 'skipped="0"').encode()
CHECK = dict(revision="demo-42", command="unittest", passed=3, failed=0, skipped=0, observation="Seen",
             rollback="Disable flag")


class ReceiptRecordTests(unittest.TestCase):
    def setUp(self):
        self.p = build()
        self.addCleanup(self.p.ledger.close)

    def test_typed_in_receipts_and_approvals_are_refused(self):
        with self.assertRaisesRegex(ValueError, "Import a test report instead"):
            self.p.add("receipt", dict(title="x", revision="demo-42", passed=9))
        with self.assertRaisesRegex(ValueError, "Review the record instead"):
            self.p.add("approval", dict(target="launch", reviewer="Kim", verdict="approved"))

    def test_verification_states_what_it_rests_on(self):
        self.assertEqual(self.p.get("verify")["computed"]["basis"], "operator assertion")
        self.p.import_receipt("r.xml", CLEAN, "demo-42")
        answer(self.p, "verify", CHECK, [{"from": "RCP-1", "role": "supports"}])
        self.assertEqual(self.p.get("verify")["computed"], dict(clean=True, basis="receipt RCP-1"))

    def test_claimed_counts_must_match_the_report(self):
        self.p.import_receipt("r.xml", CLEAN, "demo-42")
        link = [{"from": "RCP-1", "role": "supports"}]
        with self.assertRaisesRegex(ValueError, "RCP-1 says passed is 3, not 300"):
            answer(self.p, "verify", dict(CHECK, passed=300), link)
        with self.assertRaisesRegex(ValueError, "RCP-1 says revision is demo-42, not demo-43"):
            answer(self.p, "verify", dict(CHECK, revision="demo-43"), link)

    def test_one_report_cannot_vouch_for_two_revisions(self):
        self.p.import_receipt("r.xml", CLEAN, "demo-42")
        with self.assertRaisesRegex(ValueError, "already recorded as RCP-1 for revision demo-42"):
            self.p.import_receipt("again.xml", CLEAN, "demo-43")

    def test_receipts_cannot_be_edited(self):
        self.p.import_receipt("r.xml", CLEAN, "demo-42")
        with self.assertRaisesRegex(ValueError, "cannot be edited"):
            self.p.update("RCP-1", {"failed": 0, "passed": 99}, "Looks better")

    def test_report_from_the_future(self):
        with self.assertRaisesRegex(ValueError, "dated in the future"):
            self.p.import_receipt("r.xml", CLEAN.replace(b"2026-03-20", b"2026-05-20"), "demo-42")


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        self.p = build()
        self.addCleanup(self.p.ledger.close)

    def approve(self, **changes):
        options = dict(target="launch", reviewer="Kim", verdict="approved", note="Read it", content=self.p.content("launch"))
        return self.p.review(**dict(options, **changes))

    def test_review_is_bound_to_the_content(self):
        self.approve()
        self.assertEqual(self.p.states()["APR-1"]["state"], "current")
        self.p.update("launch", {"draft": "Now sends automatically"}, "New text")
        self.assertEqual(self.p.states()["APR-1"]["state"], "stale")

    def test_wrong_or_guessed_code_is_refused(self):
        old = self.p.content("launch")
        self.p.update("launch", {"audience": "Everyone"}, "Wider")
        for code in (old, "", "yes"):
            with self.assertRaisesRegex(ValueError, "not the version that was reviewed"):
                self.approve(content=code)

    def test_stale_records_cannot_be_approved(self):
        self.p.exclude("DAT-1", 3, "Duplicate of 1002")
        with self.assertRaisesRegex(ValueError, "not current"):
            self.approve()

    def test_approval_falls_with_the_evidence_and_returns_with_it(self):
        self.approve()
        change = self.p.exclude("DAT-1", 3, "Duplicate of 1002").change
        self.assertEqual(self.p.states()["APR-1"]["state"], "stale")
        self.p.undo(change)
        self.assertEqual(self.p.states()["APR-1"]["state"], "current")
