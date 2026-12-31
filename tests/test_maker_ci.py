import contextlib
import io
import unittest
import unittest.mock

import support
from vtlib import cmd_maker, cli  # noqa: F401  pylint: disable=unused-import
from vtlib.maker import ci, yaml_lite

BAD = """name: Tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: someone/thing@v1
      - run: |
          npm ci
          echo "${{ github.event.pull_request.title }}"
  mac:
    runs-on: macos-latest
    permissions: write-all
    steps: [{run: make}]
"""
GOOD = f"""name: Tests
on:
  push: {{branches: [main]}}
  pull_request:
concurrency:
  group: x
  cancel-in-progress: true
permissions:
  contents: read
jobs:
  test:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@{'a'*40} # v4
      - uses: actions/setup-node@{'b'*40}
        with:
          cache: npm
      - run: npm ci
"""


def rules(text):
    return {f["rule"] for f in ci.check_text(text)}


class FileTests(unittest.TestCase):
    def test_a_wasteful_file_gets_each_finding_and_a_careful_one_gets_none(self):
        self.assertLessEqual({"no-cancel", "runs-twice", "permissions-unset", "permissions-broad", "macos-first", "no-timeout", "not-pinned", "no-cache", "text-becomes-code"}, rules(BAD))
        self.assertEqual(ci.check_text(GOOD), [])

    def test_every_fix_is_there_and_the_macos_job_waits_for_a_real_job(self):
        found = ci.check_text(BAD)
        self.assertTrue(all(f["fix"] and f["what"] for f in found))
        self.assertEqual(next(f["fix"] for f in found if f["rule"] == "macos-first"), "needs: [test]")

    def test_single_faults_put_into_the_careful_file_are_found(self):
        for old, new, rule in (("  contents: read", "  issues: write", "checkout-blocked"), ("    timeout-minutes: 10\n", "", "no-timeout"), ("          cache: npm", "          node-version: 20", "no-cache"),
                               ("  cancel-in-progress: true", "  cancel-in-progress: false", "no-cancel"), ("  pull_request:\n", "  schedule:\n    - cron: '*/30 * * * *'\n", "busy-schedule")):
            self.assertIn(old, GOOD)
            self.assertEqual(rules(GOOD.replace(old, new)), {rule}, rule)

    def test_a_trigger_that_ignores_new_commits_needs_no_cancelling(self):
        text = "on:\n  push:\n  pull_request:\n    types: [closed]\npermissions: {contents: read}\njobs:\n  a: {runs-on: ubuntu-latest}\n  b: {runs-on: ubuntu-latest}\n"
        self.assertEqual(rules(text), {"no-timeout", "docs-run-all"})
        self.assertEqual(next(f["where"] for f in ci.check_text(text) if f["rule"] == "no-timeout"), "jobs.a, jobs.b")
        self.assertIn("no-cancel", rules(text.replace("closed", "synchronize")))

    def test_two_schedules_at_one_time_and_an_unreadable_file(self):
        self.assertIn("same-time", rules("on:\n  schedule:\n    - cron: '5 4 * * *'\n    - cron: '5 4 * * 1'\njobs: {a: {uses: ./x}}\n"))
        self.assertEqual(rules("jobs: &x\n  a: 1\n"), {"not-read"})


class YamlTests(unittest.TestCase):
    def test_the_shapes_workflows_use(self):
        got = yaml_lite.read("a: 'x: y' # note\nb:\n- c: 1\n  d: [1, \"two, three\"]\n-  e\nf: |\n  one\n    two\n\ng: {h: true}\ni: a#b\n'on': >-\n  x\n  y\n")
        self.assertEqual(got, {"a": "x: y", "b": [{"c": 1, "d": [1, "two, three"]}, "e"], "f": "one\n  two\n", "g": {"h": True}, "i": "a#b", "on": "x y"})

    def test_what_it_does_not_know_is_refused(self):
        for text in ("a: *b", "a: [1,\n 2]", "a: 1\na: 2", "\ta: 1", "a: 1\n   b: 2"):
            with self.assertRaises(ValueError, msg=text):
                yaml_lite.read(text)


class ScheduleTests(unittest.TestCase):
    def test_cron_lines(self):
        for line, want in (("0 * * * *", 730), ("*/15 9-17 * * 1-5", 783), ("0 0 1 * *", 1), ("0 6 * * MON", 52/12), ("0 0 * * 7", 52/12), ("0 0 1 JAN *", 1/12)):
            self.assertAlmostEqual(ci.runs_per_month(line), want, delta=0.6, msg=line)
        self.assertAlmostEqual(ci.runs_per_month("0 0 13 * 5"), (12+52-1)/12, delta=0.2)  # Either day counts when both are set.
        self.assertEqual([ci.smallest_gap(x) for x in ("17 8 * * 1-5", "0,10 * * * *", "50 23 * * *", "0 0 1 1 *")], [1440, 10, 1440, None])
        for wrong in ("* * * *", "61 * * * *", "a * * * *", "*/0 * * * *"):
            with self.assertRaises(ValueError):
                ci.runs_per_month(wrong)


def job(name, seconds, label="ubuntu-latest", end="success"):
    return dict(name=name, conclusion=end, labels=[label], created_at="2026-03-01T00:00:00Z", started_at="2026-03-01T00:00:10Z",
                completed_at=f"2026-03-01T00:{(10+seconds)//60:02}:{(10+seconds)%60:02}Z",
                steps=[dict(name="Set up job", started_at="2026-03-01T00:00:10Z", completed_at="2026-03-01T00:00:15Z")])


class MeasureTests(unittest.TestCase):
    def test_minutes_are_rounded_per_job_and_macos_counts_ten_times(self):
        asked = []

        def get(path):
            asked.append(path)
            if "/jobs" in path:
                return dict(jobs=[job("a", 61), job("b", 30, "macos-latest", "failure"), job("c", 30, "self-hosted"), job("d", 30, end="skipped")])
            return dict(total_count=9, workflow_runs=[dict(id=1, name="CI"), dict(id=2, name="CI")])
        found = ci.audit("a/b", cap=2, get=get)
        self.assertEqual((found["minutes"], found["macos_minutes"], found["runs_read"], found["runs_in_period"]), (24, 20, 2, 9))
        rows = {r["name"]: r for r in found["jobs"]}
        self.assertEqual({k: rows["CI / a"][k] for k in ("jobs", "queue", "setup", "work", "billed")}, dict(jobs=2, queue=10, setup=5, work=56, billed=4))
        self.assertEqual((rows["CI / b"]["failed"], rows["CI / c"]["billed"]), (2, 0))
        self.assertNotIn("CI / d", rows)
        self.assertEqual(len(asked), 3)  # The limit on runs held.

    def test_more_than_a_page_of_jobs_is_read(self):
        pages = {1: [job(str(i), 5) for i in range(100)], 2: [job("last", 5)]}
        self.assertEqual(len(list(ci.finished_jobs("a/b", 1, lambda p: dict(jobs=pages[int(p.rsplit("=", 1)[1])])))), 101)

    def test_only_get_requests_and_plain_names(self):
        with self.assertRaises(ValueError):
            ci.audit("a/../b", get=lambda p: self.fail("asked"))
        with unittest.mock.patch.object(ci, "program", return_value="gh"), unittest.mock.patch.object(ci.subprocess, "run") as run:
            run.return_value = unittest.mock.Mock(returncode=0, stdout="{}", stderr="")
            ci.gh("repos/a/b")
            self.assertEqual(run.call_args[0][0][1:4], ["api", "--method", "GET"])


class CommandTests(support.TempCase):
    def test_the_command_fails_on_serious_findings(self):
        home = self.dir/".github/workflows"
        home.mkdir(parents=True)
        (home/"a.yml").write_text(BAD)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["ci", "check", str(self.dir)]), 1)
        self.assertIn("HIGH  a.yml", out.getvalue())
        (home/"a.yml").write_text(GOOD)
        with contextlib.redirect_stdout(out):
            self.assertFalse(cli.main(["ci", "check", str(self.dir)]))


if __name__ == "__main__":
    unittest.main()
