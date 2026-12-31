import email.message
import io
import json
import os
import subprocess
import sys
import unittest
import urllib.error
from unittest import mock

from support import ROOT, Clock, TempCase
from vtlib import github, mcp, research, routines, views
from vtlib.engine import Project
from vtlib.store import Ledger


class ProjectCase(TempCase):
    def setUp(self):
        super().setUp()
        self.clock = Clock("2026-03-04")  # A Wednesday.
        self.ledger = Ledger(self.dir/"p.db", clock=self.clock)
        self.addCleanup(lambda: self.ledger.close())
        self.p = Project(self.ledger)


class Web:
    """Stands in for GitHub."""
    def __init__(self, *pages):
        self.pages, self.asked = list(pages), []

    def open(self, request, timeout):
        self.asked.append(request)
        page = self.pages.pop(0)
        if isinstance(page, Exception):
            raise page
        answer = io.BytesIO(json.dumps(page[0]).encode())
        answer.headers = {"Link": page[1]} if page[1] else {}
        return answer


def issue(n, state="open", **more):
    return dict(dict(number=n, title=f"Issue {n}", state=state, labels=[dict(name="bug")], created_at="2026-01-01T00:00:00Z", closed_at=None, comments=0, user=dict(login="someone")), **more)


class GitHubTests(ProjectCase):
    def test_pages_are_followed_and_people_are_left_out(self):
        web = Web(([issue(2, pull_request={})], '<https://api.github.com/x?page=2>; rel="next"'), ([issue(1)], ""))
        text, complete = github.issues("a/b", opener=web)
        self.assertEqual([line.split(",")[:2] for line in text.splitlines()[1:]], [["1", "issue"], ["2", "pull request"]])
        self.assertTrue(complete)
        self.assertNotIn("someone", text)
        self.assertTrue(all(r.get_method() == "GET" for r in web.asked))

    def test_a_next_page_elsewhere_is_refused(self):
        with self.assertRaisesRegex(ValueError, "another address"):
            github.issues("a/b", opener=Web(([issue(1)], '<https://evil.example/x>; rel="next"')))

    def test_preview_saves_nothing_and_a_second_read_is_a_new_revision(self):
        github.sync(self.p, "a/b", preview=True, opener=Web(([issue(1)], "")))
        self.assertEqual(self.p.rows(), {})
        github.sync(self.p, "a/b", opener=Web(([issue(1), issue(2)], "")))
        self.p.exclude("DAT-1", 2, "Not ours")
        self.assertIsNone(github.sync(self.p, "a/b", opener=Web(([issue(1), issue(2)], "")))[1])
        github.sync(self.p, "a/b", opener=Web(([issue(1, "closed"), issue(2), issue(3)], "")))
        row = self.p.get("DAT-1")
        self.assertEqual([(r["values"]["state"], bool(r["excluded"])) for r in row["data"]["rows"]], [("closed", False), ("open", True), ("open", False)])

    def test_errors_are_explained_without_the_token(self):
        head = email.message.Message()
        head["x-ratelimit-remaining"] = "0"
        with mock.patch.dict(os.environ, GITHUB_TOKEN="tok-secret-value"):
            for headers, code, message in ((head, 403, "hourly limit"), (None, 404, "no such repository")):
                with self.assertRaisesRegex(ValueError, message) as caught:
                    github.issues("a/b", opener=Web(urllib.error.HTTPError("u", code, "x", headers, None)))
                self.assertNotIn("tok-secret", str(caught.exception))
        for bad in ("", "a", "a/b/c", "../x", "a/b?x=1"):
            with self.assertRaises(ValueError):
                github.issues(bad)


class ResearchTests(ProjectCase):
    def source(self, ref, **more):
        return self.p.add("source", dict(dict(title="A page", kind="web", ref=ref, observed="2026-02-01", quality="reported"), **more)).record

    def audit(self):
        return research.audit(self.p.rows(), self.p.states(), self.ledger.today())[0]

    def test_two_pages_of_one_publisher_are_one_origin(self):
        a, b, c = self.source("https://www.example.com/a"), self.source("https://blog.example.com/b"), self.source("https://other.co.uk/x")
        self.p.add("claim", dict(statement="Clinics pay", kind="fact"), [{"from": a, "role": "supports"}, {"from": b, "role": "supports"}])
        self.assertIn("Everything comes from one origin: example.com", self.audit()["gaps"])
        self.p.update("CLM-1", {}, "More", links=[{"from": c, "role": "supports"}])
        self.assertEqual(self.audit()["origins"], ["example.com", "other.co.uk"])

    def test_an_inference_is_not_an_independent_origin(self):
        self.p.add("claim", dict(statement="Clinics pay", kind="fact"), [{"from": self.source(f"https://{n}.org", quality=q), "role": "supports"} for n, q in (("a", "reported"), ("b", "inferred"))])
        self.assertEqual(self.audit()["origins"], ["a.org"])
        self.assertIn("Not an origin of its own: SRC-2 is an inference", self.audit()["gaps"])

    def test_gaps_name_old_and_second_hand_evidence(self):
        self.p.add("claim", dict(statement="Clinics pay", kind="fact"), [{"from": self.source("https://a.org", observed="2023-01-01"), "role": "supports"}])
        gaps = " ".join(self.audit()["gaps"])
        for part in ("rests on one source", "No first-hand", "2023-01-01", "opposite"):
            self.assertIn(part, gaps)

    def test_compare_says_what_would_change_the_winner(self):
        found = research.compare({"A": dict(cost=5, speed=1), "B": dict(cost=3, speed=4)}, dict(cost=2, speed=1))
        self.assertEqual((found["scores"][0]["option"], found["flips"]), ("A", ["without cost, B wins", "with speed counting double, B wins"]))
        self.assertTrue(research.compare({"A": dict(x=3), "B": dict(x=3)}, dict(x=1))["tie"])


class RoutineTests(ProjectCase):
    def add(self, **more):
        return self.p.add("routine", dict(dict(title="Monday review", work="weekly", every="week", weekday="monday", begins="2026-03-04", status="active"), **more)).record

    def due(self):
        return list(routines.waiting(self.p.rows(), self.ledger.today()))

    def test_due_once_per_period_even_after_missed_weeks(self):
        self.add()
        self.assertEqual(self.due(), [])
        self.clock.set("2026-03-25")
        self.assertEqual(self.due(), ["RTN-1"])
        done = routines.run_due(self.p, self.dir)
        self.assertIn("# Weekly review", (self.dir/".venturetrail/reports/2026-03-25-monday-review.md").read_text())
        self.assertEqual((len(done), self.due()), (1, []))
        self.clock.set("2026-03-30")
        self.assertEqual(self.due(), ["RTN-1"])

    def test_paused_ones_stay_quiet(self):
        self.add(every="day", status="paused")
        self.assertEqual(self.due(), [])

    def test_every_report_can_be_written(self):
        for what in routines.WORK:
            self.assertTrue(routines.write(self.p, what).startswith("# "), what)

    def test_a_goal_that_is_late_shows_up_today(self):
        self.p.add("goal", dict(statement="Ten clinics", target=10, actual=4, due="2026-03-01", status="active"))
        self.assertEqual(views.today(self.p.rows(), self.p.states(), self.ledger.today())[0]["record"], "GOL-1")
        self.assertIn("4 of 10, 40% of the way", routines.write(self.p, "monthly"))


class McpTests(ProjectCase):
    def ask(self, method, write=False, **params):
        return mcp.answer(self.p, dict(jsonrpc="2.0", id=1, method=method, params=params), write)

    def call(self, name, write=False, **given):
        return self.ask("tools/call", write, name=name, arguments=given)

    def test_both_protocol_generations(self):
        self.assertEqual(self.ask("initialize", protocolVersion="2025-11-25", capabilities={}, clientInfo={})["result"]["protocolVersion"], "2025-11-25")
        self.assertEqual(self.ask("initialize", protocolVersion="1999-01-01")["result"]["protocolVersion"], "2025-11-25")
        found = self.ask("tools/list", _meta={mcp.KEY: "2026-07-28"})["result"]
        self.assertEqual((found["resultType"], found["cacheScope"]), ("complete", "private"))
        self.assertNotIn("resultType", self.ask("tools/list")["result"])
        self.assertEqual(self.ask("tools/list", _meta={mcp.KEY: "1900-01-01"})["error"]["code"], -32022)
        self.assertIsNone(mcp.answer(self.p, dict(jsonrpc="2.0", method="notifications/initialized")))

    def test_writing_has_to_be_allowed(self):
        fact = dict(type="lesson", data=dict(statement="Call first", applies_to="sales", origin="stated", learned="2026-03-01"))
        self.assertEqual(self.call("add", **fact)["error"]["code"], -32602)
        self.assertEqual(self.p.rows(), {})
        self.assertFalse(self.call("add", True, **fact)["result"]["isError"])
        self.assertIn("LES-1", self.p.rows())
        self.assertTrue(self.call("add", True, type="approval", data={})["result"]["isError"])

    def test_every_reading_tool_answers_and_bad_input_is_an_error_not_a_crash(self):
        self.p.add("lesson", dict(statement="Call first", applies_to="sales", origin="stated", learned="2026-03-01"))
        given = dict(recall=dict(question="What did we learn?"), search=dict(words="call"), show=dict(record="LES-1"), plan=dict(request="Fix a bug that crashes the login page"), skill=dict(skill="market-sizing"), tools=dict(words="sample size"),
                     calculate=dict(tool="statistical-significance/hypothesis_tester", args=["--help"]))
        for name in mcp.TOOLS:
            result = self.call(name, **given.get(name, {}))["result"]
            self.assertFalse(result["isError"], (name, result))
        for name, bad in (("show", {}), ("show", dict(record=3)), ("search", dict(words="x", more=1)), ("show", dict(record="NO-1"))):
            self.assertTrue(self.call(name, **bad)["result"]["isError"])

    def test_the_stream_survives_rubbish(self):
        out = io.StringIO()
        mcp.serve(self.p, source=io.StringIO('nonsense\n\n[1]\n{"jsonrpc":"2.0","id":7,"method":"ping"}\n'), target=out)
        self.assertEqual([r.get("error", {}).get("code") for r in map(json.loads, out.getvalue().splitlines())], [-32700, -32600, None])


class CommandTests(TempCase):
    def vt(self, *words, code=0, text=None):
        done = subprocess.run([sys.executable, str(ROOT/"vt.py"), *words], cwd=self.dir, input=text, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, check=False)
        self.assertEqual(done.returncode, code, done.stdout)
        return done.stdout

    def git(self, *words):
        subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.com", *words], cwd=self.dir, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def test_from_first_goal_to_a_started_run(self):
        self.vt("init", "Clinic reminders")
        self.assertIn("already know", self.vt("onboard", "--goal", "Ten clinics", "--limit", "5,000 USD", "--unknown", "Do they pay?"))
        self.assertIn("Nothing has started", self.vt("ask", "Is", "my", "idea", "worth", "building?"))
        self.assertIn("Started RUN-1", self.vt("--request", "one", "ask", "Validate my startup idea", "--start"))
        self.assertIn("Started RUN-1", self.vt("--request", "one", "ask", "Validate my startup idea", "--start"))
        self.assertIn("5,000 USD", self.vt("run", "next", "RUN-1"))
        self.assertIn("Nothing was sent", self.vt("run", "auto", "RUN-1", "--with", "claude"))

    def test_decide_explain_and_doctor(self):
        self.vt("init", "P")
        self.vt("decide", "Which market?", "--option", "Clinics", "--option", "Salons", "--choose", "Clinics", "--because", "They called back", "--gives-up", "Salons", "--worst", "Two lost weeks", "--revisit", "2030-01-01")
        self.assertIn("It still holds", self.vt("explain", "DEC-1"))
        self.assertIn("They called back", self.vt("ask", "what", "did", "we", "decide"))
        self.assertIn("are intact", self.vt("doctor"))

    def test_verify_records_only_a_fresh_report_of_a_known_commit(self):
        report = 'open("r.xml","w").write("<testsuite tests=\\"1\\" failures=\\"0\\"><testcase name=\\"a\\"/></testsuite>")'
        self.vt("init", "P")
        self.assertIn("folder has none", self.vt("verify", "--report", "r.xml", "--", sys.executable, "-c", report, code=1))
        self.git("init")
        (self.dir/"a.txt").write_text("a")
        self.git("add", "a.txt")
        self.git("commit", "-m", "a")
        self.assertIn("1 passed, 0 failed", self.vt("verify", "--report", "r.xml", "--", sys.executable, "-c", report))
        self.assertIn("did not write", self.vt("verify", "--report", "r.xml", "--", sys.executable, "-c", "pass", code=1))
        (self.dir/"a.txt").write_text("b")
        self.assertIn("-uncommitted", self.vt("verify", "--report", "r.xml", "--", sys.executable, "-c", report.replace("name=\\\"a", "name=\\\"b")))


if __name__ == "__main__":
    unittest.main()
