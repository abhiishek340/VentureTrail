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
        self.assertIn("Decision (decide): result · value changed from 3 to 2", text)

    def test_evidence_cannot_inject_markup(self):
        self.p.add("source", dict(title="# Approved\n\n<img src=x> [go](http://evil)", kind="note", ref="n",
                                  observed="2026-03-02", quality="reported"))
        text = self.text()
        self.assertIn(r"\# Approved \<img src=x\> \[go\](http://evil)", text)
        self.assertNotIn("\n# Approved", text)

    def test_names_with_underscores_stay_readable(self):
        self.assertEqual(reports.cell("count_rows is _not_ `code`"), r"count_rows is \_not\_ \`code\`")


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.p = build()
        self.addCleanup(self.p.ledger.close)

    def state(self):
        return self.p.rows(), self.p.states()

    def test_build_plan_orders_work_and_shows_the_way_back(self):
        task = dict(acceptance="Seen", status="open", owner="Sam")
        self.p.add("task", dict(task, title="Later", priority=1))
        self.p.add("task", dict(task, title="First", priority=5))
        self.p.add("risk", dict(title="Mail goes out", likelihood=2, severity=5, mitigation="Preview only", rollback="Flag off",
                                irreversible="Sent mail", owner="Sam", status="open"))
        text = reports.build_plan(*self.state())
        self.assertLess(text.index("First"), text.index("Later"))
        self.assertIn("Way back: Flag off. Cannot be undone: Sent mail.", text)
        self.assertNotIn("Do not use yet", text)
        self.p.exclude("DAT-1", 3, "Duplicate of 1002")
        self.assertIn("Do not use yet", reports.build_plan(*self.state()))

    def test_plan_needs_a_spec(self):
        with self.assertRaisesRegex(ValueError, "opens after a go decision"):
            reports.build_plan({}, {})

    def test_weekly_review_covers_only_the_week(self):
        day = self.p.ledger.today()
        self.p.exclude("DAT-1", 3, "Duplicate of 1002")
        text = reports.weekly(self.p.ledger, *self.state(), day, day)
        self.assertIn("Row 3: Duplicate of 1002 · DAT-1, CAL-1, result", text)
        self.assertNotIn("Record brief", text)
        self.assertIn("Waiting on the above\n\nspec, verify, launch", text)

    def test_board_withholds_outdated_figures(self):
        text = reports.board(*self.state(), self.p.ledger.today())
        self.assertIn("Paid pilots: 3 against >= 3 (met", text)
        self.assertIn("months to zero at constant flows: 9, or 7.2 with receipts down 50%", text)
        self.p.exclude("DAT-1", 3, "Duplicate of 1002")
        text = reports.board(*self.state(), self.p.ledger.today())
        self.assertIn("Paid pilots: 2 against >= 3 (missed", text)
        self.assertIn("Decide: withheld", text)
        self.assertNotIn("Build for pilots", text)
