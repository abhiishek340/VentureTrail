"""Background work, saved states, who does which step, added steps, waiting after a failure and token limits."""
import json
import os
import signal
import stat
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

from support import ROOT, Clock
from test_runs import RunCase, step
from vtlib import auto_run, background, catalog, roles, runners, runs, workflows
from vtlib.engine import Project
from vtlib.store import Ledger

WORK, REVIEW = step("work", "business-strategist"), step("review", "independent-reviewer", "work")


class DriveCase(RunCase):
    """Models are functions here. `self.calls` keeps who got what."""

    def setUp(self):
        super().setUp()
        self.calls = []
        patch = mock.patch.object(auto_run, "WAIT", .05)
        patch.start()
        self.addCleanup(patch.stop)

    def role_of(self, text):
        return next(k for k, r in roles.ROLES.items() if f"You work as {r['name']}." in text)

    def reply(self, text, tokens=10):
        return runners.Reply(json.dumps(self.answer(self.role_of(text))), "fake", tokens, 0, .001)

    def drive(self, run, main="claude", behave=None, **options):
        def runner(name):
            def ask(text, model=None, timeout=300, usd=None, stop=None):
                spec = f"{name}:{model}" if model else name
                self.calls.append((spec, text))
                return (behave or (lambda spec, text: self.reply(text)))(spec, text)
            return ask
        name, model = runners.parse(main)
        with mock.patch.dict(runners.RUNNERS, {n: runner(n) for n in runners.RUNNERS}):
            return auto_run.drive(self.p, run, name, model, **options)

    def by(self, run):
        return {k: r["data"]["by"] for k, r in runs.steps_of(self.p.rows(), run).items()}


class ChoiceTests(DriveCase):
    def test_each_step_can_have_its_own_model(self):
        run = self.begin_run([WORK, step("more", "business-strategist"), dict(step("named", "business-strategist"), **{"with": "ollama:llama3:8b"})])
        self.drive(run, "claude:haiku", per_step=dict(more="codex"))
        self.assertEqual(self.by(run), dict(work="claude haiku", more="codex", named="ollama llama3:8b"))
        with self.assertRaisesRegex(ValueError, "no step typo"):
            self.drive(run, per_step=dict(typo="codex"))

    def test_a_reviewer_is_never_the_author_when_somebody_else_is_named(self):
        run = self.begin_run([WORK, REVIEW])
        self.drive(run, "claude:haiku", reviewer="codex", per_step=dict(work="codex"))
        self.assertEqual(self.by(run), dict(work="codex", review="claude haiku"))
        run = self.begin_run([WORK, REVIEW])
        self.drive(run, "claude:haiku", fallback=["codex"])
        self.assertEqual(self.by(run)["review"], "codex")
        run = self.begin_run([WORK, REVIEW])
        self.drive(run, "claude:haiku")
        self.assertIn("so not independent", runs.report(self.p, run))

    def test_model_names_that_look_like_options_are_refused(self):
        for spec in ("claude:--dangerous", "nobody", "claude:a b"):
            with self.assertRaises(ValueError):
                runners.parse(spec)


class FailureTests(DriveCase):
    def test_a_busy_provider_is_asked_again_after_a_pause(self):
        times = []

        def behave(spec, text):
            times.append(time.monotonic())
            if len(times) < 3:
                raise runners.Failed("limit", "too many requests")
            return self.reply(text)
        run = self.begin_run([WORK])
        self.assertEqual(self.drive(run, behave=behave)["view"]["state"], "finished")
        self.assertGreaterEqual(times[1]-times[0], .05)
        self.assertGreaterEqual(times[2]-times[1], .1)

    def test_a_failure_that_waiting_cannot_cure_is_not_repeated(self):
        for kind in ("exit", "length"):
            self.calls.clear()
            run = self.begin_run([WORK])

            def behave(spec, text, kind=kind):
                raise runners.Failed(kind, "it broke")
            self.assertIn("it broke", self.drive(run, behave=behave)["why"])
            self.assertEqual(len(self.calls), 1, kind)

    def test_the_fallback_takes_over_at_once_and_only_when_named(self):
        def behave(spec, text):
            if spec == "claude":
                raise runners.Failed("missing", "claude is not installed")
            return self.reply(text)
        run = self.begin_run([WORK, step("more", "business-strategist")], at_once=1)
        self.assertEqual(self.drive(run, behave=behave, fallback=["codex"])["view"]["state"], "finished")
        self.assertEqual([c[0] for c in self.calls], ["claude", "codex", "codex"])
        run = self.begin_run([WORK])
        self.assertIn("not installed", self.drive(run, behave=behave)["why"])

    def test_words_of_a_program_are_sorted_into_kinds(self):
        for text, kind in (("API Error: 429 rate_limit_error", "limit"), ("Claude usage limit reached", "limit"), ("connect ECONNREFUSED", "network"), ("max budget reached", "exit"), ("", "exit")):
            self.assertEqual(runners._reason(text), kind, text)  # pylint: disable=protected-access


class TokenTests(DriveCase):
    PLAN = [step(k, "business-strategist") for k in ("a", "b", "c", "d")]

    def test_the_token_limit_ends_the_run_and_counts_what_was_reported(self):
        run = self.begin_run(self.PLAN, calls=4, tokens=40_000, at_once=1)
        found = self.drive(run, behave=lambda spec, text: self.reply(text, 25_000))
        self.assertIn("40000 tokens was reached", found["why"])
        self.assertEqual(found["view"]["tokens"], dict(known=50_000, unknown=0))

    def test_a_call_that_reports_no_tokens_keeps_its_share_set_aside(self):
        run = self.begin_run(self.PLAN, calls=4, tokens=8000, at_once=1)
        found = self.drive(run, behave=lambda spec, text: runners.Reply(self.reply(text).text, "fake"))
        self.assertEqual(found["view"]["tokens"]["known"], 0)
        self.assertEqual(found["view"]["tokens"]["unknown"], found["view"]["used"]["calls"])
        free = 8000-2000*found["view"]["tokens"]["unknown"]
        self.assertTrue(found["view"]["state"] == "finished" or free < 2000)

    def test_reaching_a_limit_does_not_throw_away_a_call_that_is_running(self):
        def behave(spec, text):
            time.sleep(.3)
            return self.reply(text)
        run = self.begin_run(self.PLAN, calls=2, at_once=3)
        found = self.drive(run, behave=behave)
        self.assertEqual(sum(i["state"] == "done" for i in found["view"]["steps"]), 2)


class SavedTests(RunCase):
    def test_a_copy_takes_over_what_still_holds_and_leaves_the_original_alone(self):
        run = self.up_to_answer()
        before = self.ledger.history()
        found = runs.fork(self.p, run, "options")
        self.assertEqual((found["reused"], found["left_out"]), (["known", "numbers", "options"], {}))
        self.assertEqual(runs.board(self.p, found["run"])["ready"], ["challenge"])
        self.assertEqual(self.states(run)["challenge"], "done")
        self.assertEqual([r for r in self.ledger.history() if r["id"] <= before[-1]["id"]], before)
        self.assertEqual(runs.board(self.p, found["run"])["used"]["calls"], 0)
        self.assertIn("taken over from", runs.report(self.p, found["run"]))

    def test_a_result_that_rests_on_a_changed_fact_is_not_taken_over(self):
        fact = self.p.add("fact", dict(subject="Acme", attribute="price", value="10", origin="stated")).record
        run = self.begin_run()
        runs.finish(self.p, run, "options", self.answer("business-strategist", fact), "tester")
        self.finish(run, "numbers")
        self.finish(run, "challenge")
        self.p.update(fact, dict(value="14"), "Misread")
        found = runs.fork(self.p, run, "challenge")
        self.assertIn(f"{fact} changed", found["left_out"]["options"])
        self.assertIn("rests on options", found["left_out"]["challenge"])
        self.assertIn("numbers", found["reused"])

    def test_an_earlier_result_can_be_chosen_after_it_was_replaced(self):
        run = self.begin_run()
        self.finish(run, "options", recommendation="First idea")
        self.finish(run, "options", recommendation="Second idea")
        points = [p for p in runs.saved(self.p, run) if p["step"] == "options"]
        self.assertEqual([p["now"] for p in points], ["replaced since", "stands"])
        new = runs.fork(self.p, run, str(points[0]["revision"]))["run"]
        self.assertEqual(runs.steps_of(self.p.rows(), new)["options"]["data"]["result"]["recommendation"], "First idea")

    def test_approvals_stay_behind_and_an_outside_action_is_not_repeated_unseen(self):
        run = self.up_to_answer()
        record = self.finish(run, "answer", answers=[dict(objection="challenge-1", response="Yes", accepted=True)])
        self.p.review(record, "Sam", "approved", "Read it", self.p.content(record))
        runs.begin(self.p, run, "send", "me")
        runs.settle(self.p, run, "send", True, "Seen", "Sam")
        found = runs.fork(self.p, run, "answer")
        self.assertEqual((self.states(found["run"])["answer"], self.states(found["run"])["send"], found["effects"]), ("approve", "waiting", ["send"]))
        self.assertIn("has already done", runs.packet(self.p, found["run"], "send"))
        with self.assertRaisesRegex(ValueError, "no saved state"):
            runs.fork(self.p, run, "nothing")


class ExtendTests(DriveCase):
    MORE = [dict(key="check", role="data-analyst", do="Count again", needs=["work"])]

    def test_steps_join_only_when_a_person_accepts_exactly_this_proposal(self):
        run = self.begin_run([WORK, step("answer", "chief-of-staff", "work", gate=True)])
        self.finish(run, "work")
        record = self.finish(run, "answer")
        self.p.review(record, "Sam", "approved", "Read it", self.p.content(record))
        code = runs.propose(self.p, run, self.MORE, "The count is missing", "planner")
        self.assertNotIn("check", self.states(run))
        with self.assertRaisesRegex(ValueError, "no proposal"):
            runs.decide(self.p, run, "0"*10, True, "Sam")
        runs.decide(self.p, run, code, True, "Sam")
        self.assertEqual(self.states(run), dict(work="done", answer="done", check="ready"))  # The approval still holds.
        with self.assertRaisesRegex(ValueError, "already accepted"):
            runs.decide(self.p, run, code, True, "Sam")

    def test_unsafe_or_too_many_steps_are_refused(self):
        run = self.begin_run([WORK], steps=2)
        for steps, message in (([dict(self.MORE[0], effect="sends mail")], "Not: effect"), ([dict(self.MORE[0], key="work")], "same key"), ([dict(self.MORE[0], needs=["zz"])], "is no step"),
                               ([dict(self.MORE[0], role="council-opening")], "known role"), (self.MORE+[dict(self.MORE[0], key="two")], "Keep it to 2"), ([], "list of objects")):
            with self.assertRaisesRegex(ValueError, message):
                runs.propose(self.p, run, steps, "Because", "planner")

    def test_a_planner_is_asked_once_its_call_counts_and_nothing_joins(self):
        def behave(spec, text):
            if "needs more steps" in text:
                return runners.Reply(json.dumps(dict(why="No count", steps=self.MORE)), "fake", 5, 5, .5)
            return self.reply(text)
        run = self.begin_run([WORK])
        view = self.drive(run, behave=behave, planner="codex")["view"]
        self.assertEqual(([c[0] for c in self.calls], view["used"]["calls"], view["used"]["usd"]), (["claude", "codex"], 2, .501))
        self.assertEqual((list(self.states(run)), view["proposals"][0]["steps"]), (["work"], self.MORE))

    def test_a_planner_cannot_go_over_the_call_limit_or_slip_in_an_action(self):
        def behave(spec, text):
            return runners.Reply(json.dumps(dict(why="Go", steps=[dict(self.MORE[0], effect="pays", gate=True)])), "fake") if "needs more steps" in text else self.reply(text)
        run = self.begin_run([WORK], calls=1)
        self.drive(run, behave=behave, planner="codex")
        self.assertEqual(len(self.calls), 1)
        run = self.begin_run([WORK])
        self.assertEqual(self.drive(run, behave=behave, planner="codex")["view"]["proposals"], [])


class IncludeTests(unittest.TestCase):
    INNER = dict(id="inner", steps=[step("find", "research-analyst"), step("judge", "chief-of-staff", "find", gate=True)])

    def test_an_included_workflow_is_written_out_in_place(self):
        plan = workflows.expand([step("begin", "product-manager"), dict(key="sub", workflow="inner", needs=["begin"]), step("send", "marketing-strategist", "sub", effect="sends")], dict(inner=self.INNER))
        self.assertEqual({s["key"]: s["needs"] for s in plan}, {"begin": [], "sub-find": ["begin"], "sub-judge": ["sub-find"], "send": ["sub-judge"]})
        self.assertEqual(workflows.plan_problems(plan), [])  # The gate inside counts for the action after it.

    def test_circles_and_unknown_names_are_refused(self):
        known = dict(a=dict(id="a", steps=[dict(key="x", workflow="b")]), b=dict(id="b", steps=[dict(key="y", workflow="a")]))
        with self.assertRaisesRegex(ValueError, "a → b → a"):
            workflows.expand(known["a"]["steps"], known, ("a",))
        with self.assertRaisesRegex(ValueError, "no workflow here"):
            workflows.expand([dict(key="x", workflow="zz")], known)
        entry = dict(id="a", name="A", summary="s", use_when=["x"], not_when=["x"], asks=["x"], inputs=["x"], outputs=["x"], steps=known["a"]["steps"])
        self.assertIn("include each other", workflows.problems(entry, catalog.load(everything=True), dict(known, a=entry))[0])


@unittest.skipUnless(background.fcntl, "needs file locks")
class HoldTests(DriveCase):
    def test_two_workers_never_share_a_run(self):
        run = self.begin_run([WORK])
        with background.hold(self.p, run):
            with self.assertRaisesRegex(ValueError, "already working on RUN-1"):
                self.drive(run)
        self.assertEqual(self.drive(run)["view"]["state"], "finished")

    def test_no_sign_of_life_is_written_after_the_run_was_let_go(self):
        run, begun, written, write = self.begin_run([WORK]), threading.Event(), [], background._write

        def slow(path, data):
            if path.name == "alive.json":
                begun.set()
                time.sleep(.3)
            write(path, data)
            written.append(path.name)
        with mock.patch.object(background, "_write", slow):
            with background.hold(self.p, run):
                self.assertTrue(begun.wait(30))
            at_the_end = list(written)
            time.sleep(.5)
        self.assertEqual(written, at_the_end)
        self.assertEqual(written[-1], "holder.json")

    def test_after_a_crash_the_step_is_given_back_at_once(self):
        run = self.begin_run([WORK])
        home = background.folder(self.p, run)
        home.mkdir(parents=True)
        (home/"holder.json").write_text(json.dumps(dict(pid=1, started="long ago", token="x", kind="background", begun="2026-03-01T00:00:00+00:00", ended=None)))
        runs.begin(self.p, run, "work", "claude", usage=dict(model="claude"))
        self.assertTrue(background.look(self.p, run)["crashed"])
        self.assertEqual(self.drive(run)["view"]["state"], "finished")

    def test_a_process_with_the_same_number_but_another_start_is_left_alone(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        run = self.begin_run([WORK])
        home = background.folder(self.p, run)
        home.mkdir(parents=True)
        (home/"programs.json").write_text(json.dumps({str(child.pid): "Mon Jan 1 00:00:00 2001"}))
        self.assertEqual(background.end_programs(home), [])
        self.assertIsNone(child.poll())
        (home/"programs.json").write_text(json.dumps({str(child.pid): background.identity(child.pid)}))
        self.assertEqual(background.end_programs(home), [child.pid])
        child.wait(30)

    def test_cancelling_in_another_window_gives_the_step_back_and_the_run_can_go_on(self):
        run, asked = self.begin_run([WORK]), threading.Event()

        def ask(text, stop=None, **_):
            asked.set()
            self.assertTrue(stop.wait(10))
            raise runners.Failed("stopped", "The run was stopped")
        found = {}

        def other():
            asked.wait(10)
            ledger = Ledger(self.dir/"p.db", clock=Clock())
            found.update(background.cancel(Project(ledger, base=self.dir), run))
            ledger.close()
        window = threading.Thread(target=other)
        window.start()
        self.assertIn("cancelled", auto_run.drive(self.p, run, "claude", ask=ask)["why"])
        window.join(20)
        self.assertEqual((found["was_working"], self.states(run)["work"], runs.board(self.p, run)["stopped"]), (True, "failed", None))
        self.assertEqual(self.drive(run)["view"]["state"], "finished")


@unittest.skipUnless(background.fcntl and os.name == "posix", "needs process groups")
class WorkerTests(RunCase):
    """The real command line with a program called claude that answers, or hangs with a child of its own."""

    def setUp(self):
        super().setUp()
        self.ledger.close()
        self.bin = self.dir/"bin"
        self.bin.mkdir()
        answer = json.dumps(self.answer("business-strategist"))
        flags = "--tools --output-format --no-session-persistence --strict-mcp-config --disable-slash-commands --max-budget-usd --safe-mode"
        (self.bin/"claude").write_text(f"""#!{sys.executable}
import json, os, subprocess, sys, time
if '--help' in sys.argv: print({flags!r}); sys.exit()
sys.stdin.read()
if os.path.exists({str(self.dir/'hang')!r}):
    child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])
    open({str(self.dir/'part')!r}, 'w').write(f'{{os.getpid()}} {{child.pid}}')
    os.replace({str(self.dir/'part')!r}, {str(self.dir/'pids')!r})
    time.sleep(120)
time.sleep(.5)
print(json.dumps(dict(type='result', result={answer!r}, total_cost_usd=.01, usage=dict(input_tokens=3, output_tokens=4))))
""")
        (self.bin/"claude").chmod(0o755 | stat.S_IXUSR)
        self.env = dict(os.environ, PATH=f"{self.bin}{os.pathsep}{os.environ['PATH']}")
        self.reopen()
        self.run_ = runs.start(self.p, "Should we?", [WORK], "test").record
        self.addCleanup(self.clean)

    def reopen(self):
        self.ledger = Ledger(self.dir/"p.db")
        self.p = Project(self.ledger, base=self.dir)

    def clean(self):
        try:
            background.cancel(self.p, self.run_)
        except ValueError:
            pass

    def vt(self, *args):
        return subprocess.run([sys.executable, str(ROOT/"vt.py"), "--db", str(self.dir/"p.db"), *args], cwd=str(self.dir), env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              universal_newlines=True, timeout=60, check=False)

    def until(self, test, seconds=20):
        end = time.monotonic()+seconds
        while time.monotonic() < end:
            if test():
                return
            time.sleep(.05)
        self.fail("It did not happen in time")

    def gone(self, pid):
        # A process that ended but was not collected yet has no command any more.
        return background.identity(pid) is None or "sleep" not in background.command_of(pid) and "claude" not in background.command_of(pid)

    def hang(self):
        (self.dir/"hang").write_text("")
        self.assertIn("goes on in the background", self.vt("run", "auto", self.run_, "--with", "claude", "--yes", "--background").stdout)
        self.until((self.dir/"pids").exists)
        return [int(p) for p in (self.dir/"pids").read_text().split()]

    def test_work_goes_on_after_the_command_has_returned(self):
        (self.dir/"json.py").write_text("raise SystemExit('a file of the project was run')")
        said = self.vt("run", "auto", self.run_, "--with", "claude", "--yes", "--background")
        self.assertIn("goes on in the background", said.stdout)
        self.assertNotEqual(self.states(self.run_)["work"], "done")
        self.until(lambda: self.states(self.run_)["work"] == "done")
        self.until(lambda: not background.look(self.p, self.run_)["working"])
        self.until(lambda: "ended: " in background.look(self.p, self.run_)["lines"][-1])  # Written just after it let go.
        shown = self.vt("run", "watch", self.run_).stdout
        self.assertIn("ended: finished", shown)
        self.assertIn("Nobody is working on it", shown)

    def test_a_run_nobody_has_worked_on_can_be_watched_and_not_cancelled(self):
        self.assertIn("Nobody is working on it", self.vt("run", "watch", self.run_).stdout)
        self.assertIn("Nothing has worked on RUN-1", self.vt("run", "cancel", self.run_).stdout)

    def test_cancel_ends_the_worker_the_program_and_its_child(self):
        pids = self.hang()
        self.assertIn("already working", self.vt("run", "auto", self.run_, "--with", "claude", "--yes").stdout)
        self.assertIn("Being worked on in the background", self.vt("run", "watch", self.run_, "--once").stdout)
        worker = background.look(self.p, self.run_)["pid"]
        said = self.vt("run", "cancel", self.run_).stdout
        self.assertIn("It ended in good order", said)
        self.until(lambda: all(map(self.gone, pids)) and self.token_gone(worker), 5)
        self.assertEqual((self.states(self.run_)["work"], runs.board(self.p, self.run_)["ready"]), ("failed", ["work"]))

    def token_gone(self, pid):
        return "vtlib import background" not in background.command_of(pid)

    def test_a_killed_worker_leaves_nothing_behind_once_the_run_is_taken_over(self):
        pids = self.hang()
        os.kill(background.look(self.p, self.run_)["pid"], signal.SIGKILL)
        self.until(lambda: background.look(self.p, self.run_)["crashed"])
        self.assertFalse(any(map(self.gone, pids)))
        (self.dir/"hang").unlink()
        self.assertIn("Ended: finished", self.vt("run", "auto", self.run_, "--with", "claude", "--yes").stdout)
        self.until(lambda: all(map(self.gone, pids)), 5)

    def test_a_worker_that_does_not_react_is_ended_by_force(self):
        pids = self.hang()
        os.kill(background.look(self.p, self.run_)["pid"], signal.SIGSTOP)
        with mock.patch.object(background, "GRACE", .5):
            found = background.cancel(self.p, self.run_)
        self.assertIn("by force", found["said"])
        self.assertEqual(found["freed"], ["work"])
        self.until(lambda: all(map(self.gone, pids)), 5)


if __name__ == "__main__":
    unittest.main()
