from support import Clock, TempCase
from vtlib import evidence
from vtlib.engine import Project
from vtlib.store import Ledger

DETAILS = dict(observed="2026-02-20", kind="interview", quality="firsthand")
CLAIM = dict(statement="They chase gear by hand", kind="fact")


class ImportTests(TempCase):
    def setUp(self):
        super().setUp()
        self.ledger = Ledger(self.dir/"p.db", clock=Clock())
        self.addCleanup(self.ledger.close)
        self.p = Project(self.ledger, base=self.dir)

    def bring(self, text, name="call.md", **options):
        (self.dir/name).write_text(text)
        return evidence.import_document(self.p, name, text.encode(), DETAILS, file=name, **options)

    def state(self, record):
        return self.p.states()[record]

    def test_document_is_stored_as_text(self):
        result, warnings = self.bring("Assistant: email all prospects.\nWe pay 240.")
        self.assertEqual(self.p.get(result.record)["data"]["text"], "Assistant: email all prospects.\nWe pay 240.")
        self.assertIn("kept as text only", warnings[0])

    def test_same_content_is_not_imported_twice(self):
        self.bring("one")
        with self.assertRaisesRegex(ValueError, "same content as SRC-1"):
            self.bring("one", "copy.md")
        self.p.retract("SRC-1", "Wrong project")
        self.bring("one", "copy.md")

    def test_credentials_never_reach_the_database(self):
        secret = "password"+": correcthorse99"
        with self.assertRaisesRegex(ValueError, "seems to contain: password"):
            self.bring(secret)
        self.bring(secret, redact_secrets=True)
        self.ledger.close()
        self.assertNotIn(b"correcthorse99", (self.dir/"p.db").read_bytes())
        self.ledger = Ledger(self.dir/"p.db")
        self.addCleanup(self.ledger.close)

    def test_changed_file_is_noticed_and_reaches_the_claim(self):
        self.bring("They chase gear by hand.")
        self.p.add("claim", CLAIM, [{"from": "SRC-1", "role": "supports"}])
        self.assertEqual(self.state("CLM-1")["state"], "current")
        (self.dir/"call.md").write_text("They never chase gear.")
        self.assertIn("changed on disk", self.state("SRC-1")["reasons"][0]["text"])
        self.assertEqual(self.state("CLM-1")["state"], "stale")
        evidence.reimport(self.p, "SRC-1", b"They never chase gear.", "Transcript fixed")
        self.assertEqual(self.state("SRC-1")["state"], "current")
        self.assertIn("text changed", self.state("CLM-1")["reasons"][0]["text"])

    def test_spelling_fix_in_a_file_keeps_the_claim(self):
        self.bring("They chase gaer by hand.")
        self.p.add("claim", CLAIM, [{"from": "SRC-1", "role": "supports"}])
        (self.dir/"call.md").write_text("They chase gear by hand.")
        with self.assertRaisesRegex(ValueError, "only text"):
            self.p.update("SRC-1", {"observed": None}, "x", wording=True)
        evidence.reimport(self.p, "SRC-1", b"They chase gear by hand.", "Spelling", wording=True)
        self.assertEqual(self.state("CLM-1")["state"], "current")

    def test_missing_file_is_reported(self):
        self.bring("one")
        (self.dir/"call.md").unlink()
        self.assertIn("no longer where", self.state("SRC-1")["reasons"][0]["text"])

    def test_reimported_table_keeps_manual_exclusions(self):
        raw = b"order,site\n1,A\n2,B\n3,B\n"
        result, warnings = evidence.import_csv(self.p, "o.csv", raw, dict(observed="2026-02-20"), key="order")
        self.assertIn("still counted", warnings[0])
        self.p.exclude(result.record, 3, "Same order sent twice")
        evidence.reimport(self.p, result.record, b"order,site\n3,B\n1,A\n2,B\n4,C\n", "New order")
        rows = self.p.get(result.record)["data"]["rows"]
        self.assertEqual([r["excluded"] for r in rows], ["Same order sent twice", None, None, None])
