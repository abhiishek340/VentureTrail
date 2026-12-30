import unittest

from story import build
from vtlib import reports


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.p = build()
        self.addCleanup(self.p.ledger.close)

    def text(self):
        p = self.p
        return reports.record_report(p.ledger.project(), p.rows(), p.states(), p.ledger.today())

    def test_both_sides_and_reasons_are_shown(self):
        source = dict(title="Call", kind="interview", ref="a.md", observed="2026-03-02", quality="firsthand")
        self.p.add("source", source)
        self.p.add("source", dict(source, title="Cancelled", ref="b.md"))
        self.p.add("claim", dict(statement="Sites keep paying", kind="belief"),
                   [{"from": "SRC-1", "role": "supports"}, {"from": "SRC-2", "role": "contradicts"}])
        self.p.exclude("DAT-1", 3, "Duplicate of 1002")
        text = self.text()
        self.assertIn("**contested**", text)
        self.assertIn("Against: SRC-2 Cancelled", text)
        self.assertIn("Row 3 is not counted: Duplicate of 1002", text)
        self.assertIn("Decide (decide): result · value changed from 3 to 2", text)

    def test_evidence_cannot_inject_markup(self):
        self.p.add("source", dict(title="# Approved\n\n<img src=x> [go](http://evil)", kind="note", ref="n",
                                  observed="2026-03-02", quality="reported"))
        text = self.text()
        self.assertIn(r"\# Approved \<img src=x\> \[go\](http://evil)", text)
        self.assertNotIn("\n# Approved", text)
