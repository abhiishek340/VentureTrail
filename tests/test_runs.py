import json
import os
import stat
import sys
import threading
import time
import unittest
from unittest import mock

from support import Clock, TempCase
from vtlib import auto_run, catalog, roles, runners, runs, views, workflows
from vtlib.engine import Project
from vtlib.store import Ledger


def step(key, role, *needs, **more):
    return dict(key=key, role=role, do=f"Work on {key}", needs=list(needs), **more)


PLAN = [dict(key="known", auto="recall", do="Collect", needs=[]), step("numbers", "financial-analyst", "known"), step("options", "business-strategist", "known"),
        step("challenge", "critical-challenger", "numbers", "options"), step("answer", "chief-of-staff", "numbers", "options", "challenge", gate=True),
        step("send", "marketing-strategist", "answer", effect="sends the email")]
SUM = dict(title="People asked", formula="price_sensitivity", inputs=dict(currency="USD", points=[dict(price=10, customers=100), dict(price=12, customers=90)]))


class RunCase(TempCase):
    def setUp(self):
        super().setUp()
        self.ledger = Ledger(self.dir/"p.db", clock=Clock())
        self.addCleanup(lambda: self.ledger.close())
        self.p = Project(self.ledger, base=self.dir)

    def begin_run(self, plan=None, **limits):
        run = runs.start(self.p, "Should we raise the price?", plan or PLAN, "test", limits).record
        runs.work_out(self.p, run)
        return run

    def answer(self, role, basis="assumption"):
        out = roles.example(role)
        point = [dict(text="It holds", basis=basis)]
        for name, kind in roles.ROLES[role]["gives"].items():
            out[name] = dict(text="Plain text", draft="Draft", points=point, list=["One"], queries=["one"], options=[dict(name=n, **{"for": "a", "against": "b"}) for n in ("Wait", "Act")],
                             objections=[dict(text="Customers may leave", severity=4, would_change="A price test")], sums=[self.sum()], tasks=[dict(title="Test it", acceptance="Ten answers", owner="Sam")],
                             checked=[dict(claim="It holds", verdict="not found" if basis == "assumption" else "supported", basis=basis)]).get(kind, out[name])
        return out

    def sum(self):
        from vtlib import finance
        return dict(title="Runway", formula="net_revenue", inputs=NET, value=finance.calculate("net_revenue", NET).get("value") or {k: v for k, v in finance.calculate("net_revenue", NET).items() if k not in ("formula", "notes")})

    def finish(self, run, key, **change):
        role = next(s["role"] for s in self.p.get(run)["data"]["steps"] if s["key"] == key)
        return runs.finish(self.p, run, key, dict(self.answer(role), **change), "tester").record

    def states(self, run):
        return {i["key"]: i["state"] for i in runs.board(self.p, run)["steps"]}

    def up_to_answer(self):
        run = self.begin_run()
        for key in ("numbers", "options", "challenge"):
            self.finish(run, key)
        return run


NET = dict(currency="USD", period="month", periods_per_year=12, recurring=100, one_time=0)


class FlowTests(RunCase):
    def test_steps_open_in_order_and_independent_ones_together(self):
        run = self.begin_run()
        self.assertEqual(runs.board(self.p, run)["ready"], ["numbers", "options"])
        self.finish(run, "numbers")
        self.assertEqual(self.states(run)["challenge"], "waiting")
        self.finish(run, "options")
        self.assertEqual(runs.board(self.p, run)["ready"], ["challenge"])

    def test_an_objection_cannot_be_dropped_in_the_answer(self):
        run = self.up_to_answer()
        with self.assertRaisesRegex(ValueError, "challenge-1 is not answered"):
            self.finish(run, "answer")
        self.finish(run, "answer", answers=[dict(objection="challenge-1", response="We test first", accepted=True)])
        self.assertEqual(runs.board(self.p, run)["objections"][0]["answer"], "We test first")

    def test_nothing_outside_happens_before_a_person_approves_this_exact_result(self):
        run, good = self.up_to_answer(), [dict(objection="challenge-1", response="Yes", accepted=True)]
        record = self.finish(run, "answer", answers=good)
        with self.assertRaisesRegex(ValueError, "cannot start now"):
            runs.begin(self.p, run, "send", "me")
        self.p.review(record, "Sam", "approved", "Read it", self.p.content(record))
        self.assertEqual(runs.board(self.p, run)["ready"], ["send"])
        self.finish(run, "answer", answers=good, answer="A different answer")
        self.assertEqual((self.states(run)["answer"], self.states(run)["send"]), ("approve", "waiting"))

    def test_a_rejection_blocks_and_a_new_result_can_be_judged(self):
        run, good = self.up_to_answer(), [dict(objection="challenge-1", response="Yes", accepted=True)]
        record = self.finish(run, "answer", answers=good)
        self.p.review(record, "Sam", "rejected", "Too vague", self.p.content(record))
        self.assertEqual(self.states(run)["answer"], "rejected")
        self.finish(run, "answer", answers=good, answer="Precise")
        self.assertEqual(self.states(run)["answer"], "approve")

    def test_an_interrupted_outside_action_is_never_repeated_without_asking(self):
        run = self.up_to_answer()
        record = self.finish(run, "answer", answers=[dict(objection="challenge-1", response="Yes", accepted=True)])
        self.p.review(record, "Sam", "approved", "Read it", self.p.content(record))
        runs.begin(self.p, run, "send", "me")
        self.assertEqual(self.states(run)["send"], "unknown")
        with self.assertRaisesRegex(ValueError, "may already have happened"):
            runs.begin(self.p, run, "send", "me")
        self.assertIn("Find out", runs.attention(self.p, self.p.rows(), self.p.states())[0]["action"])
        runs.settle(self.p, run, "send", True, "It is in the sent folder", "Sam")
        self.assertEqual(runs.board(self.p, run)["state"], "finished")

    def test_a_corrected_fact_reopens_only_the_results_that_used_it(self):
        fact = self.p.add("fact", dict(subject="Acme", attribute="price", value="10", origin="stated")).record
        run = self.begin_run()
        runs.finish(self.p, run, "options", self.answer("business-strategist", fact), "tester")
        self.finish(run, "numbers")
        self.finish(run, "challenge")
        self.p.update(fact, dict(value="14"), "Misread")
        runs.work_out(self.p, run)
        found = self.states(run)
        self.assertEqual((found["numbers"], found["options"], found["challenge"]), ("done", "again", "waiting"))
        self.assertIn(f"{fact} · value changed from 10 to 14", runs.board(self.p, run)["steps"][2]["why"])

    def test_a_stopped_run_takes_no_more_results(self):
        run = self.begin_run()
        runs.stop(self.p, run, "Changed plans")
        with self.assertRaisesRegex(ValueError, "was stopped"):
            self.finish(run, "numbers")
        self.assertEqual(runs.board(self.p, run)["ready"], [])

    def test_attempts_are_limited(self):
        run = self.begin_run(attempts=1)
        runs.begin(self.p, run, "numbers", "me")
        runs.fail(self.p, run, "numbers", "No data", "me")
        with self.assertRaisesRegex(ValueError, "limit"):
            runs.begin(self.p, run, "numbers", "me")

    def test_what_a_step_says_is_not_evidence_for_a_claim(self):
        run = self.begin_run()
        record = self.finish(run, "options")
        self.p.add("claim", dict(statement="Customers would pay more", kind="belief"), [{"from": record, "role": "supports"}])
        self.assertEqual(views.standing(self.p.rows(), self.p.states(), "CLM-1")["verdict"], "unsupported")

    def test_runs_and_steps_cannot_be_typed_in(self):
        with self.assertRaisesRegex(ValueError, "cannot be typed in"):
            self.p.add("step", {})

    def test_suggestions_are_added_once_and_only_as_inferences(self):
        run = runs.start(self.p, "Learn", [step("learn", "knowledge-curator")], "test").record
        self.finish(run, "learn")
        found = runs.proposals(self.p, run)
        self.assertEqual((found[0]["type"], found[0]["data"]["origin"]), ("lesson", "inferred"))
        self.p.add(found[0]["type"], found[0]["data"])
        self.assertEqual(runs.proposals(self.p, run), [])

    def test_a_reviewer_sees_the_work_but_not_the_argument_for_it(self):
        run = self.begin_run([step("work", "business-strategist"), step("review", "independent-reviewer", "work")])
        self.finish(run, "work", summary="SECRET ARGUMENT", recommendation="Wait for the test")
        text = runs.packet(self.p, run, "review")
        self.assertIn("Wait for the test", text)
        self.assertNotIn("SECRET ARGUMENT", text)

    def test_the_report_puts_the_answer_first_and_marks_a_reviewer_who_is_not_independent(self):
        run = self.up_to_answer()
        self.finish(run, "answer", answers=[dict(objection="challenge-1", response="We test first", accepted=True)])
        text = runs.report(self.p, run)
        self.assertLess(text.index("## Answer"), text.index("## Objections"))
        self.assertIn("so not independent", text)


class RoleTests(RunCase):
    def test_roles_differ_in_more_than_their_name(self):
        seen = {}
        for key, r in roles.ROLES.items():
            mark = (r["sees"], r["may"], tuple(sorted(r["gives"].items())))
            self.assertNotIn(mark, seen, f"{key} is {seen.get(mark)} under another name")
            seen[mark] = key
        self.assertEqual(len(seen), 19)

    def check(self, role, **change):
        return " ".join(roles.check(role, dict(self.answer(role), **change), self.p.rows(), self.p.states(), self.dir))

    def test_every_role_accepts_a_complete_answer_and_refuses_an_empty_one(self):
        (self.dir/"a.py").write_text("x")
        tests = dict(command="make test", revision="abc", passed=3, failed=0, skipped=0)
        for key, r in roles.ROLES.items():
            more = {n: dict(tests=tests, files=["a.py"], judgement="unverified").get(k) for n, k in r["gives"].items() if k in ("tests", "files", "judgement")}
            self.assertEqual(self.check(key, **more), "", key)
            self.assertTrue(roles.check(key, {}, {}, {}), key)

    def test_made_up_sources_are_caught(self):
        for basis, message in (("SRC-9", "not a record here"), ("everyone knows", "no record, address"), ("../outside.txt", "no record, address"), ("", "no basis")):
            self.assertIn(message, self.check("research-analyst", findings=[dict(text="x", basis=basis)]))

    def test_wrong_sums_are_caught(self):
        wrong = dict(self.sum(), value=1)
        self.assertRegex(self.check("financial-analyst", sums=[wrong]), "not 1|does not match")

    def test_tests_that_did_not_run_or_differ_from_the_report_are_caught(self):
        base = dict(command="make test", revision="abc", passed=0, failed=0, skipped=4)
        self.assertIn("nothing ran", self.check("qa-engineer", tests=base, judgement="unverified"))
        self.assertIn("tests failed", self.check("qa-engineer", tests=dict(base, passed=1, failed=1), judgement="pass"))
        self.p.import_receipt("j.xml", b'<testsuite tests="2" failures="0"><testcase name="a"/><testcase name="b"/></testsuite>', "abc")
        self.assertIn("RCP-1 says 2", self.check("qa-engineer", tests=dict(base, passed=9, skipped=0, receipt="RCP-1"), judgement="pass"))


class PlanTests(unittest.TestCase):
    def test_unsafe_and_broken_plans_are_refused(self):
        for plan, message in (([step("a", "qa-engineer", "b"), step("b", "qa-engineer", "a")], "wait for each other"), ([step("a", "wizard")], "no known role"),
                              ([step("a", "qa-engineer", "zz")], "is no step"), ([step("a", "qa-engineer"), step("a", "qa-engineer")], "same key"),
                              ([step("a", "qa-engineer"), step("b", "devops-engineer", "a", effect="deploys")], "a person approves"), ([], "list of objects")):
            self.assertIn(message, "; ".join(workflows.plan_problems(plan)))

    def test_shipped_workflows_are_sound_and_found_by_their_own_requests(self):
        skills, flows = catalog.load(everything=True), workflows.load()
        self.assertGreaterEqual(len(flows), 14)
        for key, flow in flows.items():
            self.assertEqual(workflows.problems(flow, skills), [], key)
            for request in flow["asks"][:2]:
                self.assertEqual(workflows.compile_plan(request, skills, flows)["source"], key, request)

    def test_a_request_nothing_covers_makes_no_plan(self):
        self.assertEqual(workflows.compile_plan("zxqv blorp", catalog.load(everything=True), workflows.load())["plan"], [])


class ModelTests(RunCase):
    def drive(self, run, reply, **options):
        def ask(text, **_):
            return reply(text)
        return auto_run.drive(self.p, run, "claude", ask=ask, **options)

    def role_of(self, text):
        return next(k for k, r in roles.ROLES.items() if f"You work as {r['name']}." in text)

    def good(self, text):
        role = self.role_of(text)
        more = dict(answers=[dict(objection="challenge-1", response="Yes", accepted=True)]) if role == "chief-of-staff" else {}
        return runners.Reply(json.dumps(dict(self.answer(role), **more)), "fake", 10, 5, .01)

    def test_a_run_goes_on_until_a_person_is_needed(self):
        run = self.begin_run()
        found = self.drive(run, self.good)
        self.assertEqual((found["view"]["state"], self.states(run)["answer"], self.states(run)["send"]), ("needs a person", "approve", "waiting"))
        self.assertEqual(found["view"]["used"], dict(calls=4, usd=.04, unknown=0))

    def test_call_limit_holds_and_unknown_cost_is_not_zero(self):
        run = self.begin_run(calls=2, at_once=1)
        found = self.drive(run, lambda text: runners.Reply(json.dumps(self.answer(self.role_of(text))), "fake"))
        self.assertIn("2 model calls", found["why"])
        self.assertEqual(found["view"]["used"], dict(calls=2, usd=0, unknown=2))
        run = self.begin_run(calls=4, usd=.04, at_once=1)
        self.assertIn("$0.04 was reached", self.drive(run, lambda text: runners.Reply(json.dumps(self.answer(self.role_of(text))), "fake", usd=.02))["why"])

    def test_bad_answers_are_recorded_and_fed_back(self):
        run, seen = self.begin_run([step("work", "business-strategist")], attempts=2), []

        def reply(text):
            seen.append(text)
            return runners.Reply("Sure!" if len(seen) == 1 else json.dumps(self.answer("business-strategist")), "fake")
        self.assertEqual(self.drive(run, reply)["view"]["state"], "finished")
        self.assertIn("holds no JSON object", seen[1])

    def test_a_missing_program_ends_the_run_without_burning_attempts_forever(self):
        run = self.begin_run()

        def reply(text):
            raise runners.Failed("missing", "claude is not installed")
        self.assertIn("not installed", self.drive(run, reply)["why"])

    def test_steps_that_need_files_or_commands_are_left_to_a_person(self):
        run = self.begin_run([step("build", "backend-engineer")])
        self.assertEqual(auto_run.outlook(self.p, run)["by_hand"], ["build"])
        self.assertEqual(self.drive(run, self.good)["view"]["used"]["calls"], 0)

    def test_after_a_crash_an_old_call_is_released_and_a_fresh_one_is_left_alone(self):
        run = self.begin_run([step("work", "business-strategist")])
        runs.begin(self.p, run, "work", "claude", usage=dict(model="claude"))
        self.assertEqual(self.drive(run, self.good)["view"]["used"]["calls"], 1)
        self.ledger.clock.set("2026-03-02")
        self.assertEqual(self.drive(run, self.good)["view"]["state"], "finished")

    def test_stopping_from_another_window_ends_the_calls(self):
        run = self.begin_run([step("work", "business-strategist")])

        def ask(text, stop=None, **_):
            other = Ledger(self.dir/"p.db", clock=Clock())
            runs.stop(Project(other), run, "Enough")
            other.close()
            self.assertTrue(stop.wait(30))
            raise runners.Failed("stopped", "The run was stopped")
        self.assertIn("Enough", auto_run.drive(self.p, run, "claude", ask=ask)["why"])


@unittest.skipIf(os.name == "nt", "uses small shell programs")
class RunnerTests(TempCase):
    def program(self, name, body):
        path = self.dir/name
        path.write_text(f"#!{sys.executable}\nimport sys, json, time, os\n{body}")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        patch = mock.patch.dict(os.environ, PATH=f"{self.dir}{os.pathsep}{os.environ['PATH']}")
        patch.start()
        self.addCleanup(patch.stop)

    FLAGS = "if '--help' in sys.argv: print('--tools --output-format --no-session-persistence --strict-mcp-config --disable-slash-commands --max-budget-usd --safe-mode --sandbox --json --skip-git-repo-check --ephemeral'); sys.exit()\n"

    def test_claude_gets_the_prompt_on_standard_input_with_tools_off(self):
        self.program("claude", self.FLAGS+"a=sys.argv\nprint(json.dumps(dict(type='result', result=json.dumps(dict(said=sys.stdin.read(), tools=a[a.index('--tools')+1], leaked='hello' in ' '.join(a))), total_cost_usd=.5, usage=dict(input_tokens=3, output_tokens=4))))")
        reply = runners.claude("hello")
        self.assertEqual(json.loads(reply.text), dict(said="hello", tools="", leaked=False))
        self.assertEqual((reply.usage["usd"], reply.usage["tokens_in"]), (.5, 3))

    def test_a_program_that_cannot_switch_tools_off_is_not_used(self):
        self.program("claude", "print('--output-format')")
        with self.assertRaisesRegex(runners.Failed, "no --tools"):
            runners.claude("hello")

    def test_codex_reads_the_last_message_and_keeps_cost_unknown(self):
        self.program("codex", self.FLAGS+"sys.stdin.read()\nprint('notice')\nprint(json.dumps(dict(type='item.completed', item=dict(type='agent_message', text='{}'))))\nprint(json.dumps(dict(type='turn.completed', usage=dict(input_tokens=7, output_tokens=2))))")
        self.assertEqual(runners.codex("x").usage, dict(model="codex", tokens_in=7, tokens_out=2, usd=None))

    def test_a_group_that_has_already_ended_is_no_error(self):
        for problem in (PermissionError, ProcessLookupError):  # macOS and Linux say it differently.
            child = mock.Mock(pid=1)
            with mock.patch.object(runners.os, "killpg", side_effect=problem):
                runners._end(child)  # pylint: disable=protected-access
            child.wait.assert_called()

    def test_a_hanging_program_and_its_children_are_ended(self):
        mark = self.dir/"alive"
        self.program("claude", self.FLAGS+f"import subprocess\nsubprocess.Popen([sys.executable, '-c', \"import time; time.sleep(2.5); open({str(mark)!r}, 'w')\"])\ntime.sleep(60)")
        start = time.monotonic()
        with self.assertRaises(runners.Failed) as caught:
            runners.claude("x", timeout=.8)
        self.assertEqual(caught.exception.kind, "timeout")
        self.assertLess(time.monotonic()-start, 10)
        time.sleep(2.5)
        self.assertFalse(mark.exists())

    def test_stop_ends_a_call_quickly(self):
        self.program("claude", self.FLAGS+"time.sleep(60)")
        stop = threading.Event()
        threading.Timer(.3, stop.set).start()
        with self.assertRaisesRegex(runners.Failed, "was stopped"):
            runners.claude("x", stop=stop)

    def test_only_one_json_object_is_accepted(self):
        self.assertEqual(runners.read_answer("```json\n{\"a\": 1}\n```"), dict(a=1))
        for text in ("", "no", "[1]", "{\"a\": 1} {\"a\": 2}", "{\"a\": "):
            with self.assertRaises(runners.Failed):
                runners.read_answer(text)


if __name__ == "__main__":
    unittest.main()
