import json
from unittest import mock

from test_api import ApiTests as Base
from test_server import ServerCase
from vtlib import finance, github, runners


class WorkApiTests(ServerCase):
    good, bad = Base.good, Base.bad

    def test_a_plan_is_shown_before_anything_is_recorded(self):
        seen = self.good("plan?workflow=decide&q=Should+we+raise+the+price")
        self.assertEqual((seen["kind"], seen["steps"][0]["order"]), ("plan", 1))
        self.assertTrue(any(s["gate"] for s in seen["steps"]))
        self.assertEqual(self.good("work")["runs"], [])
        self.assertIn("Say what", self.bad("plan?q="))
        self.assertIn("No skill called", self.bad("plan?q=x&skill=nothing-here"))

    def test_a_model_chooses_only_when_it_was_set_and_asked(self):
        reply = json.dumps(dict(answers=[dict(request=1, wishes=[dict(wish="deck", picks=[dict(id="pitch-deck", confidence=.9, reason="It is about a deck")])])]))
        fake = mock.Mock(return_value=runners.Reply(reply, "fake"))
        with mock.patch.dict(runners.RUNNERS, claude=fake), mock.patch.dict("os.environ", VENTURETRAIL_ROUTER=""):
            self.assertIsNone(self.good("plan?q=zxqv+blorp")["helper"])
            self.assertIn("No model is set", self.bad("pick", dict(q="zxqv blorp")))
        with mock.patch.dict(runners.RUNNERS, claude=fake), mock.patch.dict("os.environ", VENTURETRAIL_ROUTER="claude:haiku"):
            self.assertIn("claude haiku", self.good("plan?q=zxqv+blorp")["helper"]["name"])
            fake.assert_not_called()
            seen = self.good("pick", dict(q="zxqv blorp"))
        self.assertEqual((seen["kind"], seen["skills"][0]["id"], seen["steps"][1]["skill"]), ("plan", "pitch-deck", "pitch-deck"))

    def test_a_recorded_question_is_answered_from_memory(self):
        seen = self.good("plan?q=what+did+we+decide")
        self.assertEqual(seen["kind"], "answer")
        self.assertIn("decide", seen["records"])

    def start(self):
        return self.good("begin", dict(goal="Raise the price?", workflow="decide", request="r1"))["run"]

    def test_a_step_goes_out_comes_back_and_is_checked(self):
        key = self.start()
        self.assertEqual(self.start(), key)
        view = self.good("run?id="+key)
        first = view["ready"][0]
        text = self.good(f"packet?run={key}&step={first}")["text"]
        self.assertIn("Raise the price?", text)
        self.good("step", dict(run=key, step=first, what="begin", by="Kim"))
        self.assertIn("cannot start now", self.bad("step", dict(run=key, step=first, what="begin")))
        self.assertIn("not accepted yet", self.bad("step", dict(run=key, step=first, what="finish", answer='{"summary": "x"}')))
        self.assertIn("no JSON object", self.bad("step", dict(run=key, step=first, what="finish", answer="done!")))
        self.good("step", dict(run=key, step=first, what="release"))
        self.assertEqual(next(s for s in self.good("run?id="+key)["steps"] if s["key"] == first)["state"], "failed")
        self.good("step", dict(run=key, what="stop", why="Not now"))
        self.assertEqual(self.good("work")["runs"][0]["state"], "stopped")

    def test_only_the_version_that_was_read_can_be_approved(self):
        key = self.start()
        for step in self.good("run?id="+key)["steps"]:
            if step["auto"]:
                continue
            answer = json.dumps(self.answer(step["role"], key, step["key"]))
            self.good("step", dict(run=key, step=step["key"], what="finish", answer=answer, by="Kim"))
        view = self.good("run?id="+key)
        gate = next(s for s in view["steps"] if s["state"] == "approve")
        self.assertEqual(self.good("state")["waiting"][0]["record"], gate["record"])
        body = dict(run=key, step=gate["key"], reviewer="Kim", verdict="approved", note="Read it", code="0")
        self.assertIn("not the version", self.bad("decide", body))
        self.good("decide", dict(body, code=gate["code"]))
        self.assertEqual(self.good("run?id="+key)["state"], "finished")
        self.assertIn("# Raise the price?", self.good("paper?run="+key)["text"])

    def answer(self, role, run, step):
        from vtlib import roles
        found = roles.example(role)
        for name, kind in roles.ROLES[role]["gives"].items():
            found[name] = {"text": "Words", "points": [dict(text="It costs more", basis="assumption")], "options": [dict(name="Raise", **{"for": "More money"}, against="Some leave"), dict(name="Do nothing", **{"for": "Calm"}, against="Same money")],
                           "objections": [], "list": ["One"], "verdict": "wait", "answers": []}.get(kind, found[name])
        return found

    def test_skills_can_be_found_read_and_switched_off(self):
        seen = self.good("skills")
        self.assertEqual((seen["skills"], seen["total"]), ([], sum(c["count"] for c in seen["categories"])))
        name = self.good("skills?q=pricing")["skills"][0]["id"]
        self.assertIn("## ", self.good("skill?id="+name)["text"])
        self.assertEqual(self.good("switch", dict(name=name, on=False))["off"], [name])
        self.assertFalse(self.good("skill?id="+name)["enabled"])
        self.assertTrue((self.dir/".venturetrail/skills.json").exists() or self.good("skills")["off"] == [name])
        self.good("switch", dict(name=name, on=True))
        self.assertIn("No skill", self.bad("skill?id=../../etc"))

    def test_memory_shows_what_disagrees(self):
        for value in ("Pro", "Basic"):
            self.good("remember", dict(text=f"Alder Falls | plan | {value}", since="2026-01-05"))
        seen = self.good("known")
        self.assertEqual(len(seen["conflicts"]), 1)
        self.assertIn("Alder Falls", self.good("recall?q=Alder+Falls+plan")["lines"][0])
        self.assertIn("Say what this is", self.bad("remember", dict(text="Something")))

    def test_two_names_can_be_joined_or_kept_apart(self):
        for name in ("Alder Falls Library", "Alder Falls Libary"):
            self.good("add", dict(type="company", data=dict(name=name)))
        self.assertEqual(len(self.good("known")["duplicates"]), 1)
        self.good("pair", dict(record="ORG-2", other="ORG-1", same=True))
        self.assertEqual(self.good("known")["duplicates"], [])
        self.assertIn("one already", self.bad("pair", dict(record="ORG-2", other="ORG-1", same=True)))

    def test_every_example_calculates_and_can_be_saved(self):
        seen = self.good("formulas")
        self.assertEqual(set(finance.FORMULAS)-set(seen), {"count_rows", "sum_rows"})
        for name, formula in seen.items():
            self.assertIn("formula", self.good("calculate", dict(formula=name, inputs=formula["example"])), name)
        made = self.good("add", dict(type="calculation", data=dict(title="Units to cover costs", formula="break_even", inputs=seen["break_even"]["example"])))
        self.assertEqual(self.good("record?id="+made["records"][0])["computed"]["units"], 125)

    def test_claims_goals_and_health(self):
        self.good("add", dict(type="claim", data=dict(statement="Libraries will pay", kind="belief")))
        self.assertEqual(self.good("audit")["claims"][0]["gaps"][0], "Nothing supports this yet")
        self.good("onboard", dict(goal="Ten paying libraries", question="Who signs?"))
        self.assertIn("at least one", self.bad("onboard", dict(goal=" ")))
        self.assertEqual([len(self.good("aims")[k]) for k in ("goal", "question")], [1, 1])
        self.assertTrue(all(c["ok"] for c in self.good("health")["checks"]))

    def test_a_routine_writes_only_when_asked(self):
        made = self.good("routine", dict(what="add", title="Monday look", work="weekly", every="day"))["record"]
        self.assertTrue(self.good("links")["routines"][0]["due"])
        self.good("routine", dict(what="pause", id=made))
        self.assertEqual(self.good("routine", dict(what="run"))["written"], [])
        self.good("routine", dict(what="resume", id=made))
        written = self.good("routine", dict(what="run"))["written"]
        self.assertTrue(written[0]["file"].startswith(str(self.dir)))

    def test_github_is_read_only_when_a_person_asks_and_saved_only_when_they_agree(self):
        page = [dict(number=1, title="Broken", state="open", labels=[], created_at="2026-01-02T00:00:00Z", closed_at=None, comments=0)]
        with mock.patch.object(github, "fetch", return_value=(page, None)) as fetch:
            self.good("links")
            fetch.assert_not_called()
            before = len(self.good("state")["records"])
            self.assertFalse(self.good("github", dict(repository="a/b"))["saved"])
            self.assertEqual(len(self.good("state")["records"]), before)
            self.good("github", dict(repository="a/b", save=True))
        self.assertEqual(self.good("links")["repositories"][0]["title"], "Issues and pull requests of a/b")
        self.assertIn("owner/name", self.bad("github", dict(repository="../x")))

    def test_suggestions_are_added_only_when_ticked(self):
        key = self.start()
        self.assertEqual(self.good("keep", dict(run=key, chosen=[])), dict(records=[]))


del Base
