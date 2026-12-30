import datetime as dt

from story import build
from test_engine_records import CLAIM, SOURCE, RecordCase
from vtlib import views
from vtlib.state import assess


class TodayTests(RecordCase):
    def items(self, p=None, day=None):
        p = p or self.p
        day = day or p.ledger.today()
        return views.today(p.rows(), assess(p.rows(), day), day)

    def story(self):
        p = build()
        self.addCleanup(p.ledger.close)
        return p

    def test_nothing_to_do(self):
        self.assertEqual(self.items(self.story()), [])
        self.assertEqual(self.items(), [])

    def test_reopened_decision_leads_and_followers_are_not_repeated(self):
        p = self.story()
        p.exclude("DAT-1", 3, "Duplicate of 1002")
        items = self.items(p)
        self.assertEqual([i["record"] for i in items], ["decide"])
        self.assertIn("value changed from 3 to 2", items[0]["why"])

    def test_due_review_until_an_outcome_is_recorded(self):
        p = self.story()
        p.ledger.clock.set("2026-04-25")
        self.assertEqual([i["why"] for i in self.items(p)], ["Review was due on 2026-04-25"])
        p.add("outcome", dict(about="decide", expected="Three stay", actual="Two stayed", observed="2026-04-25",
                              result="worse", lesson="Help with setup"))
        self.assertEqual(self.items(p), [])

    def test_task_conflict_and_expiry(self):
        self.p.add("source", dict(SOURCE, expires="2026-03-10"))
        self.p.add("claim", CLAIM, [{"from": "SRC-1", "role": "contradicts"}])
        self.p.add("task", dict(title="Call P3", acceptance="Notes saved", priority=2, status="open", owner="Kim",
                                due="2026-03-01"))
        self.assertEqual([(i["record"], i["rank"]) for i in self.items()], [("CLM-1", 4), ("TSK-1", 5), ("SRC-1", 6)])
        self.p.update("TSK-1", {"status": "done"}, "Called")
        self.assertNotIn("TSK-1", [i["record"] for i in self.items()])

    def test_overdue_test(self):
        from test_engine_records import PLAN
        self.p.add("experiment", PLAN)
        self.assertEqual(self.items(), [])
        self.assertIn("no result", self.items(day=dt.date(2026, 4, 2))[0]["why"])


class TimelineTests(RecordCase):
    def test_undone_changes_are_marked(self):
        p = build()
        self.addCleanup(p.ledger.close)
        change = p.exclude("DAT-1", 3, "Duplicate of 1002").change
        p.undo(change)
        *_, corrected, undone = views.timeline(p.ledger)
        self.assertEqual([r["record"] for r in corrected["records"]], ["DAT-1", "CAL-1", "result"])
        self.assertTrue(corrected["undone"])
        self.assertEqual(undone["undoes"], corrected["id"])
