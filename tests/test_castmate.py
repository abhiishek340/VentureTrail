"""Process handling of castmates with fake programs, through the real command line.

Adapted from skills/castmate/scripts/test_castmate.py in https://github.com/coreyhaines31/makerskills, commit
d1ca17e61d017b2c68570e7b5261546efcda88d2. Copyright (c) 2026 Corey Haines. MIT License, see THIRD_PARTY.md.
Changed for VentureTrail: it goes through vt.py, write mode has to be refused, and answers are kept in a run.
"""
import json
import os
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from support import ROOT, Clock, TempCase
from vtlib import castmate, runs, views
from vtlib.engine import Project
from vtlib.store import Ledger

FAKE_CLI = r'''
import os, subprocess, sys, time
mode = sys.argv[1]
if mode == "echo":
    sys.stdout.write("args=" + " ".join(sys.argv[2:]) + "\ncwd=" + os.getcwd() + "\nloader=" + os.environ.get("NODE_OPTIONS", "none") + "\n" + sys.stdin.read())
elif mode == "hang":
    print("partial line", flush=True)
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    open(os.environ["FAKE_PIDFILE"]+".part", "w").write(str(child.pid))
    os.replace(os.environ["FAKE_PIDFILE"]+".part", os.environ["FAKE_PIDFILE"])
    time.sleep(120)
elif mode == "authfail":
    sys.stderr.write("banner line\nHTTP 401 Unauthorized\n")
    sys.exit(1)
elif mode == "fail":
    sys.stderr.write("boom\n")
    sys.exit(3)
'''


@unittest.skipIf(os.name == "nt", "castmates need process groups")
class CastmateTests(TempCase):
    def setUp(self):
        super().setUp()
        fake = self.dir/"fakecli"
        fake.write_text(f"#!{sys.executable}{FAKE_CLI}")
        fake.chmod(0o755)
        self.pidfile = self.dir/"grandchild.pid"
        tool = {"name": "Fake", "binary": str(fake), "verified": True, "prompt": "stdin", "model": ["--model", "{model}"], "readOnly": {"level": "enforced", "args": ["--ro"]}}
        self.config = {
            "tools": {"echo": {**tool, "args": ["echo"]}, "hang": {**tool, "args": ["hang"]}, "fail": {**tool, "args": ["fail"]},
                      "authfail": {**tool, "args": ["authfail"], "install": "https://example.com/login"},
                      "shut": {**tool, "args": ["echo"], "closed": {"level": "enforced", "args": ["--shut"]}},
                      "writeonly": {"binary": str(fake), "args": ["echo"], "write": {"args": ["--rw"]}}},
            "castmates": {"e": {"tool": "echo"}, "prompt": {"tool": "echo"}}, "groups": {}, "defaults": {"maxParallel": 1}}
        self.write_config()
        self.prompt = self.dir/"prompt.md"
        self.prompt.write_text("hello castmate\n")
        self.env = {**os.environ, "VENTURETRAIL_CONFIG": str(self.dir), "FAKE_PIDFILE": str(self.pidfile), "NODE_OPTIONS": "--require evil.js"}

    def write_config(self):
        (self.dir/"castmate.json").write_text(json.dumps(self.config))

    def command(self, *args):
        return [sys.executable, str(ROOT/"vt.py"), "--json", "castmate", *args]

    def cli(self, *args):
        return subprocess.run(self.command(*args), env=self.env, cwd=str(self.dir), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=120, check=False)

    def send(self, who, *args, out="out"):
        proc = self.cli("run", "--file", str(self.prompt), "--out", str(self.dir/out), "--yes", "--with", who, *args)
        return proc, json.loads(proc.stdout) if proc.stdout.strip().startswith("{") else None

    def test_prompt_arrives_on_stdin_with_read_only_args(self):
        proc, manifest = self.send("e")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = manifest["castmates"][0]
        self.assertEqual(report["status"], "success")
        text = Path(report["outputFile"]).read_text()
        self.assertIn("hello castmate", text)
        self.assertIn("--ro", text)

    def test_nothing_is_sent_without_yes(self):
        proc = self.cli("run", "--file", str(self.prompt), "--out", str(self.dir/"out"), "--with", "e")
        self.assertIn("Nothing was sent", proc.stdout)
        self.assertFalse((self.dir/"out").exists())

    def test_without_a_folder_they_start_in_an_empty_one_and_with_tools_shut(self):
        _, manifest = self.send("shut")
        text = Path(manifest["castmates"][0]["outputFile"]).read_text()
        self.assertIn("--shut", text)
        self.assertIn("castmate-empty-", text)
        _, manifest = self.send("shut", "--cwd", str(ROOT/"tests"), out="out2")
        text = Path(manifest["castmates"][0]["outputFile"]).read_text()
        self.assertIn("--ro", text)
        self.assertIn(f"cwd={ROOT/'tests'}", text)

    def test_variables_that_load_code_are_not_passed_on(self):
        _, manifest = self.send("e")
        self.assertIn("loader=none", Path(manifest["castmates"][0]["outputFile"]).read_text())

    def test_duplicates_get_distinct_outputs(self):
        _, manifest = self.send("e,e")
        self.assertEqual([r["label"] for r in manifest["castmates"]], ["e", "e-2"])
        self.assertNotEqual(manifest["castmates"][0]["outputFile"], manifest["castmates"][1]["outputFile"])

    def test_labels_stay_unique_when_a_name_looks_like_a_suffix(self):
        labels = [c["label"] for c in castmate.label_castmates([{"castmate": "x"}, {"castmate": "x-2"}, {"castmate": "x"}])]
        self.assertEqual(len(set(labels)), 3, labels)

    def test_raw_tool_model_passthrough(self):
        _, manifest = self.send("echo:brand-new-model")
        self.assertIn("--model brand-new-model", Path(manifest["castmates"][0]["outputFile"]).read_text())
        self.assertIn("unusable model", self.send("echo:--yolo", out="o2")[0].stderr)

    def test_timeout_keeps_partial_output_and_kills_grandchild(self):
        _, manifest = self.send("hang", "--timeout", "2")
        report = manifest["castmates"][0]
        self.assertEqual(report["status"], "timeout")
        text = Path(report["outputFile"]).read_text()
        self.assertIn("partial line", text)
        self.assertIn("timed out", text)
        self.assert_dead(int(self.pidfile.read_text()))

    def test_failure_reports_error_and_stderr(self):
        proc, manifest = self.send("fail")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(manifest["castmates"][0]["status"], "error")
        self.assertIn("boom", Path(manifest["castmates"][0]["stderrFile"]).read_text())

    def test_there_is_no_write_mode(self):
        proc, _ = self.send("e", "--write")
        self.assertEqual(proc.returncode, 2)
        self.assertFalse((self.dir/"out").exists())
        for name, tool in json.loads(castmate.TABLE.read_text())["tools"].items():
            self.assertNotIn("write", tool, name)

    def test_reserved_label_does_not_overwrite_prompt(self):
        _, manifest = self.send("prompt")
        self.assertEqual(manifest["castmates"][0]["label"], "prompt_castmate")
        self.assertEqual((self.dir/"out"/"prompt.md").read_text(), "hello castmate\n")

    def test_minimal_user_adapter_without_read_only_is_not_used(self):
        proc, _ = self.send("writeonly")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("no read-only mode", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertFalse((self.dir/"out").exists())

    def start_background(self, who):
        proc = subprocess.Popen(self.command("run", "--file", str(self.prompt), "--out", str(self.dir/"out"), "--yes", "--with", who, "--timeout", "60"), env=self.env, cwd=str(self.dir),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                                preexec_fn=lambda: signal.signal(signal.SIGINT, signal.default_int_handler))  # A shell job started with & ignores Ctrl+C, and children inherit that.
        deadline = time.time()+20
        while not self.pidfile.exists() and time.time() < deadline:
            time.sleep(.05)
        self.assertTrue(self.pidfile.exists(), "castmate never started")
        time.sleep(.2)
        return proc

    def assert_dead(self, pid):
        for _ in range(50):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(.1)
        self.fail(f"pid {pid} still alive")

    def test_sigterm_reaps_castmates_and_exits_143(self):
        proc = self.start_background("hang")
        proc.send_signal(signal.SIGTERM)
        proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, 143)
        self.assert_dead(int(self.pidfile.read_text()))
        manifest = json.loads((self.dir/"out"/"run.json").read_text())
        self.assertTrue(manifest["aborted"])
        self.assertEqual(manifest["castmates"][0]["status"], "aborted")
        self.assertIn("partial line", Path(manifest["castmates"][0]["outputFile"]).read_text())

    def test_signal_before_dispatch_exits_cleanly(self):
        for pause in (1.5, 6, 20):
            proc = subprocess.Popen(self.command("run", "--with", "e", "--file", "-", "--yes"), env=self.env, cwd=str(self.dir), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    universal_newlines=True)
            time.sleep(pause)
            proc.send_signal(signal.SIGTERM)
            _, err = proc.communicate(timeout=30)
            if proc.returncode != -signal.SIGTERM:  # Otherwise the signal came before Python had started the program.
                break
        self.assertEqual(proc.returncode, 143)
        self.assertNotIn("Traceback", err)

    def test_interrupt_does_not_start_queued_castmates(self):
        proc = self.start_background("hang,e")
        proc.send_signal(signal.SIGINT)
        proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, 130)
        reports = json.loads((self.dir/"out"/"run.json").read_text())["castmates"]
        self.assertEqual([r["status"] for r in reports], ["aborted", "aborted"])
        self.assertNotIn("pid", reports[1])
        self.assertFalse((self.dir/"out"/"e.raw").exists())

    def test_partial_read_only_override_keeps_shipped_args(self):
        shipped = self.dir/"shipped.json"
        shipped.write_text(json.dumps({"tools": {"echo": {"binary": "x", "readOnly": {"level": "enforced", "args": ["--ro"]}}}, "castmates": {}, "groups": {}, "defaults": {}}))
        self.config["tools"]["echo"]["readOnly"] = {"env": {"EXTRA": "1"}}
        self.write_config()
        with mock.patch.dict(os.environ, VENTURETRAIL_CONFIG=str(self.dir)), mock.patch.object(castmate, "TABLE", shipped):
            self.assertEqual(castmate.load_registry()["tools"]["echo"]["readOnly"], {"args": ["--ro"], "level": "enforced", "env": {"EXTRA": "1"}})

    def test_test_command_rejects_answers_that_only_contain_ok(self):
        proc = self.cli("test", "e")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("FAIL e", proc.stdout)

    def test_run_paths_are_validated_before_dispatch(self):
        for extra, message in ((["--file", str(self.dir/"missing.md")], "Cannot read"), (["--file", str(self.prompt), "--cwd", str(self.dir/"nope")], "is not a directory"),
                               (["--file", str(self.prompt), "--out", str(self.dir)], "new or empty directory"),
                               (["--file", str(self.prompt), "--cwd", str(self.dir), "--out", str(self.dir/"inside")], "inside --cwd")):
            proc = self.cli("run", "--with", "e", "--yes", *extra)
            self.assertEqual(proc.returncode, 1, extra)
            self.assertIn(message, proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)

    def test_known_failures_carry_a_setup_hint(self):
        _, manifest = self.send("authfail")
        self.assertIn("example.com/login", manifest["castmates"][0]["hint"])
        proc = self.cli("test", "authfail")
        self.assertIn("HTTP 401 Unauthorized", proc.stdout)
        self.assertIn("hint: Not logged in", proc.stdout)
        self.assertIn("API key", castmate.setup_hint({"setup": "gemini-cli"}, "HTTP 401 Unauthorized"))
        self.assertNotIn("hint", self.send("fail", out="out-fail")[1]["castmates"][0])

    def test_shipped_claude_can_neither_write_nor_reach_the_web(self):
        reg = json.loads(castmate.TABLE.read_text())
        claude = reg["tools"]["claude"]
        for mode in ("closed", "readOnly"):
            args = claude[mode]["args"]
            self.assertIn(args[args.index("--tools")+1], ("", "Read,Glob,Grep"))
        self.assertEqual({t: r["readOnly"]["level"] for t, r in reg["tools"].items() if r["verified"]}, dict(claude="enforced", codex="enforced", gemini="enforced", antigravity="best-effort"))

    def test_answers_join_a_run_as_opinions_and_never_as_evidence(self):
        self.send("e,fail")
        ledger = Ledger(self.dir/"p.db", clock=Clock("2030-03-01"))
        self.addCleanup(ledger.close)
        project = Project(ledger, base=self.dir)
        run = runs.start(project, "Should we?", [dict(key="a", role="business-strategist", do="Compare", needs=[]), dict(key="b", role="independent-reviewer", do="Judge", needs=["a"])], "test").record
        found = castmate.keep(project, run, self.dir/"out")
        self.assertEqual((found["kept"], found["skipped"]), (["SRC-1"], {"fail": "error"}))
        text = runs.packet(project, run, "a")
        self.assertIn("hello castmate", text)
        self.assertIn("are not evidence", text)
        project.add("claim", dict(statement="We should", kind="belief"), [{"from": "SRC-1", "role": "supports"}])
        self.assertEqual(views.standing(project.rows(), project.states(), "CLM-1")["verdict"], "unsupported")


if __name__ == "__main__":
    unittest.main()
