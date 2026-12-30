import datetime as dt

from story import build
from test_engine_records import PLAN, RecordCase
from vtlib import views

TALK = dict(participant="P1", observed="2026-02-20", segment="Small towns", basis="firsthand",
            past_behavior="Called two borrowers last Friday", tags=["Chasing"], quote="I dread Fridays")
RIVAL = dict(name="Shared calendar", kind="substitute", offer="Reminders", strength="Free", weakness="No history",
             observed="2026-02-20", ref="Interview P1")


class InterviewTests(RecordCase):
    def view(self):
        return views.interviews(self.p.rows(), self.p.states())

    def test_two_talks_with_one_person_count_once(self):
        self.p.add("interview", TALK)
        self.p.add("interview", dict(TALK, participant=" p1 ", tags=["chasing", "Budget"]))
        self.p.add("interview", dict(TALK, participant="P2", segment="Cities"))
        view = self.view()
        self.assertEqual((view["people"], view["conversations"]), (2, 3))
        self.assertEqual([(t["theme"], t["people"], t["of"]) for t in view["themes"]], [("chasing", 2, 2), ("budget", 1, 2)])
        self.assertEqual(view["segments"], {"Cities": 1, "Small towns": 1})

    def test_simulated_buyers_are_left_out(self):
        self.p.add("interview", dict(TALK, basis="simulated"))
        view = self.view()
        self.assertEqual((view["people"], view["themes"], view["quotes"]), (0, [], []))
        self.assertEqual(view["left_out"][0]["record"], "INT-1")

    def test_no_interviews(self):
        self.assertEqual(self.view()["people"], 0)


class RankingTests(RecordCase):
    def test_riskiest_open_assumption_comes_first(self):
        for impact, unknown, status in ((2, 2, "open"), (5, 4, "open"), (5, 5, "held")):
            self.p.add("assumption", dict(statement=f"{impact}{unknown}", impact=impact, uncertainty=unknown, status=status))
        table = views.assumptions(self.p.rows(), self.p.states())
        self.assertEqual([a["record"] for a in table], ["ASM-2", "ASM-1", "ASM-3"])
        self.assertEqual(table[0]["priority"], 20)

    def test_competitor_gaps(self):
        self.p.add("competitor", dict(RIVAL, price=0, currency="USD", period="year"))
        self.p.add("competitor", dict(RIVAL, name="Suite", kind="direct", price=90, currency="EUR", period="month"))
        notes = views.competitors(self.p.rows(), self.p.states())["notes"]
        self.assertEqual(len(notes), 2)
        self.p.add("competitor", dict(RIVAL, name="Nothing", kind="do_nothing"))
        self.assertEqual(len(views.competitors(self.p.rows(), self.p.states())["notes"]), 1)


class ExperimentViewTests(RecordCase):
    def test_overdue_plan(self):
        self.p.add("experiment", PLAN)
        rows, states = self.p.rows(), self.p.states()
        self.assertFalse(views.experiments(rows, states, dt.date(2026, 3, 30))[0]["overdue"])
        self.assertTrue(views.experiments(rows, states, dt.date(2026, 3, 31))[0]["overdue"])

    def test_stage_experiment_is_included(self):
        p = build()
        self.addCleanup(p.ledger.close)
        entry = views.experiments(p.rows(), p.states(), dt.date(2026, 4, 1))[0]
        self.assertEqual((entry["record"], entry["results"][0]["verdict"]), ("experiment", "met"))
