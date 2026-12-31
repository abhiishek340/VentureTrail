"""A council keeps first answers apart, hides who said what, and cannot lose a disagreement."""
import contextlib
import io
import json
import os
import re
import unittest
from unittest import mock

from support import Clock, TempCase
from vtlib import api_live, auto_run, cli, council, runners, runs
from vtlib.engine import Project
from vtlib.store import Ledger

OPENING = dict(weakest="Few customers were asked", would_change="A price test", summary="In short")


class CouncilTests(TempCase):
    def setUp(self):
        super().setUp()
        self.ledger = Ledger(self.dir/"p.db", clock=Clock())
        self.addCleanup(lambda: self.ledger.close())
        self.p = Project(self.ledger, base=self.dir)
        self.sent, self.stance = [], lambda point, me: "agree"

    def model(self, name):
        def ask(text, model=None, timeout=300, usd=None, stop=None):
            self.sent.append((f"{name}:{model}" if model else name, text))
            return runners.Reply(json.dumps(self.answer(text, name)), model or name, 10, 5, .01)
        return ask

    def answer(self, text, name):
        if "Nobody else's answer is shown" in text:
            return dict(OPENING, position=f"POSITION-OF-{name}", points=[dict(text=f"CLAIM-{name}-{n}", basis="assumption") for n in (1, 2)])
        if "## Points to answer" in text:
            me = re.search(r"### Position (\w), which is yours", text)[1]
            asked = re.search(r"## Points to answer\n\n(.+)", text)[1].split(", ")
            return dict(stances=[dict(point=p, stance=self.stance(p, me), why="A reason", would_change="A test") for p in asked], position="Still so", moved_by="Nothing did", summary="In short")
        named = {k: [p for p in re.search(rf"- {k}.*?: (.+)", text)[1].split(", ") if p != "none"] for k in ("agreement", "disagreements", "minority")}
        return dict(agreement=[dict(text="Shared", points=named["agreement"])] if named["agreement"] else [],
                    disagreements=[dict(text="Both sides", points=named["disagreements"], settled_by="A test")] if named["disagreements"] else [],
                    minority=[dict(text="The few say", points=named["minority"])] if named["minority"] else [], unknowns=["Price"], next_action="Run the test", summary="Mixed")

    def hold(self, specs=("claude:haiku", "codex"), views=(), **limits):
        run = council.convene(self.p, "Should we raise the price?", specs, views, None, limits)
        with mock.patch.dict(runners.RUNNERS, {n: self.model(n) for n in runners.RUNNERS}):
            return run, auto_run.drive(self.p, run, "claude", "haiku")

    def test_three_waves_with_the_named_models(self):
        run, found = self.hold()
        self.assertEqual((found["view"]["state"], found["view"]["used"]["calls"]), ("finished", 5))
        self.assertEqual(sorted(s for s, _ in self.sent), ["claude:haiku"]*3+["codex"]*2)
        self.assertEqual(council.outcome(self.p, run)["agreed"], ["A1", "A2", "B1", "B2"])

    def test_the_page_of_its_run_gets_what_it_came_to(self):
        run, _ = self.hold()
        seen = api_live.council_of(self.p, run, self.p.rows())
        self.assertEqual((seen["summary"], seen["next"], len(seen["seats"])), ("Mixed", "Run the test", 2))

    def test_first_answers_are_alone_and_later_ones_name_nobody(self):
        self.hold()
        first = [t for _, t in self.sent if "Nobody else's answer is shown" in t]
        self.assertEqual(len(first), 2)
        self.assertFalse(any("POSITION-OF" in t or "CLAIM-" in t for t in first))
        second = next(t for s, t in self.sent if s == "codex" and "## Points to answer" in t)
        self.assertIn("### Position A\n\nPOSITION-OF-claude", second)
        outside = second.replace("POSITION-OF-claude", "").replace("CLAIM-claude", "").replace("POSITION-OF-codex", "").replace("CLAIM-codex", "")
        for name in ("claude", "haiku", "codex", council.VIEWS["cash"]["name"]):  # Codex sits as customer advocate and may know only that.
            self.assertNotIn(name, outside)
        self.assertIn(council.VIEWS["customer"]["name"], second)

    def test_disputes_and_the_small_side_are_worked_out_from_the_stances(self):
        self.stance = lambda point, me: "disagree" if (point, me) in (("A1", "B"), ("A2", "B"), ("A2", "C")) else "partly" if point == "B1" else "agree"
        run, _ = self.hold(("claude", "codex", "ollama"))
        found = council.outcome(self.p, run)
        self.assertEqual((found["open"], found["minority"]), (["A1", "A2", "B1"], ["A1", "A2"]))
        self.assertEqual((found["points"]["A1"]["minority"], found["points"]["A2"]["minority"]), (dict(side="against", seats=["B"]), dict(side="for", seats=["A"])))
        text = council.report(self.p, run)
        self.assertLess(text.index("## Open disagreement"), text.index("## Minority view"))
        self.assertIn("Would change it: A test", text)

    def wrong(self, step, answer):
        try:
            runs.finish(self.p, "RUN-1", step, answer, "tester")
        except ValueError as error:
            return str(error)
        return ""

    def test_an_answer_that_skips_a_point_or_hides_a_dispute_is_refused(self):
        self.stance = lambda point, me: "disagree" if point == "A1" else "agree"
        self.hold(("claude", "codex", "ollama"))
        rows = self.p.rows()
        done = {k: r["data"]["result"] for k, r in runs.steps_of(rows, "RUN-1").items()}
        reply, end = done["second-b"], done["summary"]
        self.assertIn("Point A1 is not answered", self.wrong("second-b", dict(reply, stances=reply["stances"][1:])))
        self.assertIn("must be one of", self.wrong("second-b", dict(reply, stances=[dict(reply["stances"][0], stance="maybe"), *reply["stances"][1:]])))
        self.assertIn("no would_change", self.wrong("second-b", dict(reply, stances=[dict(reply["stances"][0], would_change=""), *reply["stances"][1:]])))
        self.assertIn("disagreements leaves out A1", self.wrong("summary", dict(end, disagreements=[])))
        self.assertIn("minority leaves out A1", self.wrong("summary", dict(end, minority=[])))
        self.assertIn("names A1, which is disputed", self.wrong("summary", dict(end, agreement=[dict(text="All agree", points=["A1"])])))
        for claim in ("The majority of the council says go", "2 of 3 members agree", "Most models prefer it"):
            self.assertIn("how many agree", self.wrong("summary", dict(end, summary=claim)))
        self.assertEqual(self.wrong("summary", dict(end, summary="Most customers and the majority of orders are in one country")), "")

    def test_limits_hold_and_the_council_can_go_on(self):
        with self.assertRaisesRegex(ValueError, "needs 5 calls"):
            council.convene(self.p, "Should we?", ["claude"], (), None, dict(calls=4))
        run, found = self.hold(usd=.02)
        self.assertIn("$0.02 was reached", found["why"])
        self.assertLessEqual(found["view"]["used"]["usd"], .02)
        self.assertIn("## Not finished", council.report(self.p, run))

    def test_places_are_sides_and_not_people(self):
        for view in council.VIEWS.values():
            self.assertGreaterEqual(len(view["asks"]), 3)
            self.assertTrue(view["basis"])
        for bad, message in ((["claude"], "No view called founder"),):
            with self.assertRaisesRegex(ValueError, message):
                council.plan(bad, ["founder"])
        self.assertEqual(len(council.plan(["claude"])), 5)

    def test_an_ordinary_plan_cannot_use_the_places_of_a_council(self):
        with self.assertRaisesRegex(ValueError, "no known role"):
            runs.start(self.p, "Try", council.plan(["claude"]), "test")

    def test_the_command_shows_first_and_sends_only_with_yes(self):
        self.ledger.close()

        def vt(*args):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()), mock.patch.dict(runners.RUNNERS, {n: self.model(n) for n in runners.RUNNERS}):
                code = cli.main(["--db", str(self.dir/"p.db"), *args])
            return code, out.getvalue()
        here = os.getcwd()
        os.chdir(self.dir)
        self.addCleanup(os.chdir, here)
        code, text = vt("council", "ask", "Raise the price?", "--with", "claude:haiku,codex", "--as", "cash,operator")
        self.assertIn("5 calls", text)
        self.assertIn("Nothing was sent", text)
        self.assertEqual((code, self.sent), (0, []))
        code, text = vt("council", "ask", "Raise the price?", "--with", "claude:haiku,codex", "--as", "cash,operator", "--yes")
        self.assertEqual((code, len(self.sent)), (0, 5))
        self.assertIn("## Agreed", text)
        self.assertIn("## Agreed", vt("council", "show", "RUN-1")[1])
        self.ledger = Ledger(self.dir/"p.db", clock=Clock())


if __name__ == "__main__":
    unittest.main()
