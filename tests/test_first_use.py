"""What a new person sees: nothing waiting is said only when it is true, and each suggested command can be typed."""
import contextlib
import datetime as dt
import io
import os
import time
import unittest
from unittest import mock

from support import Clock, TempCase
from test_runs import step
from vtlib import cli, router, runs, store, views
from vtlib.engine import Project
from vtlib.store import Ledger

REPORT = '<testsuite name="s" tests="2" failures="1" timestamp="2026-02-28T10:00:00"><testcase name="a"/><testcase name="b"><failure/></testcase></testsuite>'


class FirstUseCase(TempCase):
    def setUp(self):
        super().setUp()
        self.path = self.dir/"p.db"

    def vt(self, *args, code=0):
        out, wrong = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(wrong):
            self.assertEqual(cli.main(["--db", str(self.path), *args]), code, wrong.getvalue())
        return out.getvalue()+wrong.getvalue()


class AttentionTests(FirstUseCase):
    def setUp(self):
        super().setUp()
        self.ledger = Ledger(self.path, clock=Clock())
        self.addCleanup(self.ledger.close)
        self.ledger.create_project("Test")
        self.p = Project(self.ledger)

    def items(self):
        return [i["record"] for i in views.today(self.p.rows(), self.p.states(), self.ledger.today())]

    def both_pages(self):
        return self.vt("today"), self.vt("weekly")

    def test_facts_that_cannot_both_hold(self):
        for value in ("12", "15"):
            self.p.add("fact", dict(subject="Lunchbox", attribute="price", value=value, since="2026-02-01", origin="stated"))
        for page in self.both_pages():
            self.assertIn("These cannot both hold: Lunchbox · price: 12 (FCT-1", page)

    def test_a_failing_report_without_a_verification(self):
        self.p.import_receipt("r.xml", REPORT.encode(), "abc1234")
        self.assertEqual(self.items(), ["RCP-1"])
        self.p.import_receipt("r2.xml", REPORT.replace("<failure/>", "").replace('failures="1"', 'failures="0"').encode(), "def5678")
        self.assertEqual(self.items(), [])

    def test_a_run_with_work_to_do(self):
        run = runs.start(self.p, "Plan the week", [step("a", "project-manager")], "test").record
        for page in self.both_pages():
            self.assertIn("Ready to be done: a", page)
        runs.stop(self.p, run, "Not now")
        self.assertIn("Nothing is waiting", self.vt("today"))


class DayTests(FirstUseCase):
    def tearDown(self):
        os.environ.pop("TZ", None)
        time.tzset()

    @unittest.skipUnless(hasattr(time, "tzset"), "needs a system that can change its time zone")
    def test_the_day_is_the_one_on_the_persons_calendar(self):
        moment = dt.datetime(2026, 12, 30, 23, 30, tzinfo=dt.timezone.utc)
        for zone, day in (("Pacific/Auckland", "2026-12-31"), ("America/Los_Angeles", "2026-12-30"), ("UTC", "2026-12-30")):
            os.environ["TZ"] = zone
            time.tzset()
            with mock.patch.object(store.dt, "datetime", mock.Mock(wraps=dt.datetime, now=lambda tz, at=moment: at)):
                ledger = Ledger(self.dir/f"{day}-{zone[:3]}.db")
                ledger.create_project("Test")
                p = Project(ledger)
                p.add("event", dict(title="Today", observed=day, origin="stated"))
                self.assertEqual(ledger.today().isoformat(), day)
                self.assertTrue(views.timeline(ledger)[0]["at"].startswith(day))
                self.assertIn("EVT-1", ledger.rows(dt.date.fromisoformat(day)))
                self.assertNotIn("EVT-1", ledger.rows(dt.date.fromisoformat(day)-dt.timedelta(days=1)))
                p.import_receipt("r.xml", REPORT.replace("2026-02-28T10:00:00", "2026-12-30T23:29:00Z").encode(), "abc1234")
                ledger.close()


class WordingTests(FirstUseCase):
    def test_a_missing_field_message_names_all_of_them(self):
        said = self.vt("add", "interview", "participant=P1", code=1)
        self.assertIn("An interview still needs: observed (a day that is not in the future), segment (text), basis (firsthand or reported or simulated), past_behavior (text)", said)

    def test_a_mistyped_formula_or_file(self):
        self.assertIn("Did you mean break_even?", self.vt("calc", "brek_even", code=1))
        self.assertIn("Put the inputs in a JSON file", self.vt("calc", "break_even", '{"a": 1}', code=1))

    def test_suggested_commands_name_the_program_as_it_was_called(self):
        for called, shown in (("/x/bin/vt", "vt init"), ("/y/my folder/vt.py", "python3 '/y/my folder/vt.py' init"), ("/z/venturetrail/__main__.py", "python3 -m venturetrail init")):
            with mock.patch("sys.argv", [called]):
                self.assertIn(shown, self.vt("today"))

    def test_the_first_message_gives_commands(self):
        said = self.vt("init", "Lunch", "--path", "existing")
        self.assertIn("onboard --goal", said)
        self.assertNotIn("buyer", said)

    def test_evidence_shows_both_sides(self):
        self.vt("init", "Lunch")
        for n in (1, 2):
            self.vt("add", "source", f"title=Call {n}", "kind=interview", f"ref=c{n}", "observed=2026-01-01", "quality=firsthand")
        self.vt("add", "claim", "statement=People pay more", "kind=belief", "--link", "supports:SRC-1", "--link", "contradicts:SRC-2")
        self.assertIn("For: SRC-1. Against: SRC-2", self.vt("evidence", "CLM-1"))

    def test_the_reason_for_a_choice_uses_the_words_that_were_typed(self):
        found = router.Index({"a": dict(id="a", summary="pricing for customers and users", use_when=["set a price"])}).search("Raising prices for clients")
        self.assertLessEqual(set(found[0]["because"]), {"Raising", "prices", "clients"})


if __name__ == "__main__":
    unittest.main()
