"""Connections to other programs. Every server here is a small fake on this computer."""
import contextlib
import io
import json
import os
import signal
import socket
import sys
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from support import Clock, TempCase
from vtlib import cli, cmd_connect, connect, engine, mcp_client  # noqa: F401  pylint: disable=unused-import
from vtlib.mcp_client import Failed, Http, Session, Stdio
from vtlib.store import Ledger

MCP = Path(__file__).parent/"fixtures/mcp"
sys.path.insert(0, str(MCP))
from web import Web  # noqa: E402  pylint: disable=wrong-import-position

LISTS = json.loads((MCP/"lists.json").read_text(encoding="utf-8"))
KEY = "tok-1234567890"


def gone(pid):
    for _ in range(100):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(.02)
    return False


class Base(TempCase):
    def setUp(self):
        super().setUp()
        self.log = self.dir/"log"
        self.log.mkdir()
        self.home = self.dir/"home"

    def command(self, mode="good"):
        return [sys.executable, str(MCP/"server.py"), mode, str(self.log)]

    def noted(self, name):
        path = self.log/name
        return path.read_text(encoding="utf-8").split() if path.exists() else []

    def web(self, mode="json"):
        server = Web(mode)
        self.addCleanup(server.stop)
        return server

    def fails(self, kind, run, *args, **more):
        with self.assertRaises(Failed) as caught:
            run(*args, **more)
        self.assertEqual(caught.exception.kind, kind, str(caught.exception))
        return caught.exception


class ProgramServer(Base):
    def talk(self, mode, timeout=10, name="read_note", stop=None):
        with Session(Stdio(self.command(mode)), timeout, stop) as session:
            return session.call(name, dict(id="1"))

    def test_handshake_and_all_pages(self):
        with Session(Stdio(self.command())) as session:
            self.assertEqual((session.version, session.server["name"]), ("2025-11-25", "fake"))
            self.assertEqual(len(session.tools()), 7)
        self.assertEqual(self.noted("seen"), ["initialize", "notifications/initialized"]+["tools/list"]*3)
        self.assertTrue(gone(int(self.noted("pids")[0])))

    def test_older_and_unknown_revisions(self):
        with Session(Stdio(self.command("old"))) as session:
            self.assertEqual(session.version, "2025-03-26")
        self.assertEqual(self.noted("seen").count("initialize"), 2)
        self.assertIn("2099-01-01", str(self.fails("protocol", self.talk, "future")))

    def test_requests_from_the_server(self):
        self.assertEqual(json.loads(self.talk("asks")["content"][0]["text"]), [{}, -32601, -32601, -32601])

    def test_end_without_an_answer(self):
        error = self.fails("crash", self.talk, "crash")
        self.assertIn("code 3: out of paper", str(error))
        self.assertTrue(error.sent)

    @unittest.skipUnless(os.name == "posix", "Uses process groups")
    def test_silence_ends_the_whole_group(self):
        begun = time.monotonic()
        with mock.patch.object(Stdio.close, "__defaults__", (.2,)):
            self.fails("timeout", self.talk, "hang", 1)
            self.assertLess(time.monotonic()-begun, 8)
            self.assertTrue(gone(int(self.noted("pids")[0])))
            self.talk("child")
            self.talk("orphan")
        self.assertEqual(len(self.noted("pids")), 5)
        for pid in self.noted("pids"):
            self.assertTrue(gone(int(pid)))

    def test_stop_from_another_thread(self):
        stop = threading.Event()
        threading.Timer(.5, stop.set).start()
        begun = time.monotonic()
        with mock.patch.object(Stdio.close, "__defaults__", (.2,)):
            self.fails("stopped", self.talk, "hang", 30, stop=stop)
        self.assertLess(time.monotonic()-begun, 8)

    def test_too_much_output(self):
        with mock.patch.object(Stdio.close, "__defaults__", (.2,)):
            for mode in ("giant", "flood"):
                self.fails("limit", self.talk, mode)
        with Session(Stdio(self.command("endless"))) as session:
            self.fails("limit", session.tools)

    def test_only_named_variables_are_handed_over(self):
        with mock.patch.dict(os.environ, SOME_OTHER_KEY="do-not-pass", GITHUB_TOKEN="nor-this"):
            with Session(Stdio(self.command(), dict(NAMED="yes"))) as session:
                seen = json.loads(session.call("env", {})["content"][0]["text"])
        self.assertEqual(seen["NAMED"], "yes")
        self.assertLessEqual(set(seen)-{"NAMED", "__CF_USER_TEXT_ENCODING", "LC_CTYPE", "PWD", "OLDPWD", "SHLVL", "_", "__PYVENV_LAUNCHER__"}, set(mcp_client.BASE_ENV)|{"CPATH", "LIBRARY_PATH", "MANPATH", "SDKROOT"})
        self.assertNotIn("do-not-pass", str(seen))

    def test_missing_program(self):
        self.fails("missing", Stdio, ["venturetrail-no-such-program"])


class AddressServer(Base):
    def talk(self, web, timeout=10, stop=None):
        with Session(Http(web.url, dict(Authorization="Bearer "+KEY)), timeout, stop) as session:
            return session.call("read_note", {})["content"][0]["text"]

    def test_json_and_events(self):
        for mode in ("json", "events"):
            web = self.web(mode)
            self.assertEqual(self.talk(web), "the key was Bearer "+KEY)
            called = web.calls("tools/call")[0]["headers"]
            self.assertEqual((called["mcp-session-id"], called["mcp-protocol-version"]), ("session-1", "2025-11-25"))
            self.assertEqual(len(web.calls("DELETE")), 1)
        self.assertEqual(web.calls("reply")[0]["message"], dict(jsonrpc="2.0", id="p", result={}))

    def test_old_revision_and_forgotten_session(self):
        web = self.web("old")
        with Session(Http(web.url)) as session:
            self.assertEqual(session.version, "2024-11-05")
        web = self.web("forgets")
        self.talk(web)
        self.assertEqual([s["headers"].get("mcp-session-id") for s in web.calls("tools/call")], ["session-1", "session-2"])

    def test_asked_too_often(self):
        web = self.web("busy")
        self.talk(web)
        self.assertEqual(len(web.calls("tools/call")), 2)
        web = self.web("busy for long")
        self.assertIn("3600 seconds", str(self.fails("limit", self.talk, web)))
        self.assertEqual(len(web.calls("tools/call")), 1)
        self.assertEqual(mcp_client.retry_after("Thu, 01 Jan 2015 00:00:00 GMT", 5), 0)
        self.assertEqual(mcp_client.retry_after("soon", 5), 5)

    def test_no_redirect_is_followed(self):
        web, other = self.web("redirect"), self.web()
        web.elsewhere = other.url
        self.assertIn("points to 127.0.0.1", str(self.fails("refused", self.talk, web)))
        self.assertEqual(other.seen, [])

    def test_key_not_accepted(self):
        self.assertIn("did not accept the key", str(self.fails("refused", self.talk, self.web("locked"))))

    def test_answers_that_stop_or_never_end(self):
        web = self.web("resume")
        self.assertEqual(self.talk(web), "picked up again")
        self.assertEqual(web.calls("GET")[0]["headers"]["last-event-id"], "7")
        self.fails("network", self.talk, self.web("cut"))
        begun = time.monotonic()
        self.fails("timeout", self.talk, self.web("trickle"), 1)
        self.assertLess(time.monotonic()-begun, 6)

    def test_only_https_away_from_this_computer(self):
        for url in ("http://example.com/mcp", "https://{}@example.com/".format("me:pass"), "ftp://example.com", "https://example.com/a b"):
            with self.assertRaises(ValueError):
                Http(url)
        Http("https://example.com/mcp")
        with self.assertRaises(ValueError):
            Http("https://example.com/mcp", dict(Authorization="Bearer a\r\nX: 1"))

    def test_nobody_there(self):
        with closing(socket.socket()) as free:
            free.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{free.getsockname()[1]}/"
        self.assertFalse(self.fails("network", Session(Http(url)).__enter__).sent)


class Permission(Base):
    def setUp(self):
        super().setUp()
        connect.add(self.home, "mine", program=self.command())

    def accept(self):
        return connect.accept(self.home, "mine", connect.accept(self.home, "mine")["code"])

    def call(self, tool, given=None, **more):
        return connect.call(self.home, "mine", [(tool, given or {})], **more)

    def refused(self, words, run, *args, **more):
        with self.assertRaises(ValueError) as caught:
            run(*args, **more)
        self.assertIn(words, str(caught.exception))

    def test_nothing_runs_before_it_is_accepted(self):
        self.assertEqual(self.noted("pids"), [])
        self.refused("not an accepted tool", self.call, "read_note")
        self.assertEqual(self.noted("pids"), [])
        shown = connect.accept(self.home, "mine")
        self.refused("not an accepted tool", self.call, "read_note")
        self.refused("does not fit", connect.accept, self.home, "mine", "00000000")
        connect.accept(self.home, "mine", shown["code"])
        self.assertIn('read_note: {"id": "1"}', self.call("read_note", dict(id="1"))["results"][0]["text"])

    def test_only_reading_unless_allowed(self):
        kinds = {t["name"]: t["kind"] for t in self.accept()["tools"]}
        self.assertEqual(kinds, dict(read_note="read", env="read", save_note="write", delete_note="write", plain="write", broken="read", odd="read"))
        for name in ("save_note", "delete_note", "plain"):
            self.refused("only reads", self.call, name)
        self.refused("needs no permission", connect.allow, self.home, "mine", "read_note")
        self.assertEqual(self.noted("calls"), [])

    def test_a_change_needs_a_code_for_exactly_that_call_once(self):
        self.accept()
        connect.allow(self.home, "mine", "save_note")
        started = len(self.noted("pids"))
        shown = self.call("save_note", dict(text="a"))
        self.assertFalse(shown["called"])
        self.assertEqual(len(self.noted("pids")), started)
        self.refused("not for exactly this call", self.call, "save_note", dict(text="b"), code=shown["code"])
        self.refused("not for exactly this call", self.call, "save_note", dict(text="a"), code="00000000")
        self.assertTrue(self.call("save_note", dict(text="a"), code=shown["code"])["called"])
        self.refused("used already", self.call, "save_note", dict(text="a"), code=shown["code"])
        self.assertEqual(self.noted("calls"), ["save_note"])
        connect.allow(self.home, "mine", "save_note", False)
        self.refused("only reads", self.call, "save_note", dict(text="a"))

    def test_code_runs_out(self):
        self.accept()
        connect.allow(self.home, "mine", "save_note")
        with mock.patch.object(connect, "CODE_MINUTES", -1):
            code = self.call("save_note")["code"]
        self.refused("older than", self.call, "save_note", code=code)

    def test_unknown_outcome_of_a_change_is_said(self):
        self.accept()
        connect.allow(self.home, "mine", "save_note")
        path = self.home/connect.CONFIG
        path.write_text(path.read_text(encoding="utf-8").replace('"good"', '"crash"'), encoding="utf-8")
        code = self.call("save_note")["code"]
        self.refused("not known whether save_note took effect", self.call, "save_note", code=code)
        self.refused("used already", self.call, "save_note", code=code)

    def test_changed_tool_stays_closed(self):
        self.accept()
        connect.allow(self.home, "mine", "save_note")
        (self.log/"changed").touch()
        self.fails("changed", self.call, "read_note")
        self.assertEqual(self.noted("calls"), [])
        self.assertEqual([t["name"] for t in connect.look(self.home, "mine")["tools"] if t["standing"] == "changed"], ["read_note"])
        self.assertTrue(self.call("env")["called"])
        self.accept()
        self.assertTrue(self.call("read_note")["called"])
        self.assertEqual(connect.get(self.home, "mine")["allow"], ["save_note"])

    def test_all_steps_are_checked_before_the_first(self):
        self.accept()
        self.refused("only reads", connect.call, self.home, "mine", [("read_note", {}), ("save_note", {})])
        done = connect.call(self.home, "mine", [("read_note", {}), ("broken", {}), ("env", {})])
        self.assertEqual(([r["failed"] for r in done["results"]], done["skipped"]), ([False, True], ["env"]))

    def test_limit_per_minute_counts_all_commands(self):
        self.accept()
        path = self.home/connect.CONFIG
        path.write_text(path.read_text(encoding="utf-8").replace('"per_minute": 60', '"per_minute": 3'), encoding="utf-8")
        self.call("read_note")
        self.assertIn("3 calls a minute", str(self.fails("limit", self.call, "read_note")))
        self.assertEqual(connect.health(self.home)[0]["state"], "working")

    def test_secrets_in_the_input(self):
        self.accept()
        self.refused("AWS key", self.call, "read_note", dict(id="AKIA"+"ABCDEFGHIJKLMNOP"))


class Files(Base):
    def test_a_key_is_never_written_down(self):
        bad = [dict(url="https://example.com/mcp", headers={"Authorization": "Bearer abcdef"}), dict(url="https://example.com/mcp?k=a1b2c3d4e5f6a7b8c9d0e1f2a3"),
               dict(url="https://example.com/mcp", headers={"X-Any": "sk_live_"+"abcdefghij1234567890"}), dict(program=["server"], env=dict(MY_TOKEN="abc")),
               dict(program=["server", "--api-key", "abc"]), dict(program=["server", "--token=abc"]), dict(program=["server", "ghp_"+"a1"*20])]
        for entry in bad:
            with self.assertRaises(ValueError, msg=str(entry)):
                connect.add(self.home, "x", **entry)
        self.assertFalse((self.home/connect.CONFIG).exists())
        connect.add(self.home, "x", url="https://example.com/mcp", headers={"Authorization": "Bearer ${MY_KEY}"})
        self.assertIn("${MY_KEY}", (self.home/connect.CONFIG).read_text(encoding="utf-8"))

    @unittest.skipUnless(os.name == "posix", "Uses file permissions")
    def test_file_is_private_and_a_foreign_one_is_refused(self):
        connect.add(self.home, "time")
        path = self.home/connect.CONFIG
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        path.chmod(0o644)
        with self.assertRaisesRegex(ValueError, "can be read by others"):
            connect.look(self.home, "time")

    def test_key_does_not_show_up_anywhere(self):
        web = self.web()
        connect.add(self.home, "web", url=web.url, headers={"Authorization": "Bearer ${MY_KEY}"})
        self.assertEqual(connect.health(self.home)[0]["reason"], "Set MY_KEY")
        with mock.patch.dict(os.environ, MY_KEY=KEY):
            self.assertEqual(connect.health(self.home)[0]["state"], "never tested")
            connect.accept(self.home, "web", connect.accept(self.home, "web")["code"])
            self.assertEqual(connect.call(self.home, "web", [("read_note", {})])["results"][0]["text"], "the key was Bearer [MY_KEY]")
            self.assertEqual(connect.health(self.home)[0]["state"], "working")
            web.mode = "locked"
            self.fails("refused", connect.look, self.home, "web")
            now = connect.health(self.home)[0]
        self.assertEqual((now["state"], "did not accept" in now["reason"], bool(now["when"])), ("failing", True, True))
        for path in self.home.iterdir():
            self.assertNotIn(KEY, path.read_text(encoding="utf-8"))

    def test_missing_program_and_removal(self):
        connect.add(self.home, "x", program=["venturetrail-no-such-program"])
        self.assertEqual(connect.health(self.home)[0]["state"], "program missing")
        connect.remove(self.home, "x")
        self.assertEqual(connect.health(self.home), [])

    def test_own_variable_name(self):
        entry = connect.add(self.home, "work", "github", renamed=dict(GITHUB_PERSONAL_ACCESS_TOKEN="WORK_TOKEN"))
        self.assertEqual(entry["headers"]["Authorization"], "Bearer ${WORK_TOKEN}")


class Commands(Base):
    def run_(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--db", str(self.home/"p.db"), *args])
        return code, out.getvalue(), err.getvalue()

    def test_from_adding_to_a_saved_source(self):
        self.assertEqual(self.run_("connect", "add", "mine", "--env", "KIND=test", "--program", *self.command())[0], 0)
        _, shown, told = self.run_("connect", "accept", "mine")
        self.assertIn("server.py good", told)
        self.assertIn("reads like an instruction", shown)
        self.assertEqual(self.run_("connect", "accept", "mine", "--code", shown.split()[-1])[0], 0)
        code, out, err = self.run_("connect", "call", "mine", "read_note", "--input", '{"id": "7"}', "--then", 'read_note {"id": "8"}', "--save")
        self.assertEqual((code, out), (0, 'read_note: {"id": "7"}[31m\n\nread_note: {"id": "8"}[31m\n'))
        self.assertIn("Saved as SRC-1", err)
        with closing(Ledger(self.home/"p.db")) as ledger:
            data = engine.Project(ledger).get("SRC-1")["data"]
        self.assertEqual((data["quality"], data["kind"]), ("reported", "document"))
        self.assertIn('"id":"7"', data["ref"])
        self.assertEqual(self.run_("connect", "call", "mine", "broken")[0], 1)
        self.assertEqual(self.run_("connect", "call", "mine", "save_note")[0], 1)
        self.assertEqual(self.run_("connect", "call", "mine", "read_note", "--input", "{")[0], 1)
        self.assertIn("7 tools accepted. Only reads", self.run_("connect", "list")[1])

    def test_saving_refuses_secrets(self):
        with closing(Ledger(self.dir/"q.db", clock=Clock())) as ledger:
            project, found = engine.Project(ledger), [dict(tool="read", input={}, text="password: "+"hunter2hunter2", failed=False)]
            connect.add(self.home, "time")
            with self.assertRaisesRegex(ValueError, "password"):
                connect.save(project, self.home, "time", found)
            result, _ = connect.save(project, self.home, "time", found, redact=True)
            self.assertNotIn("hunter2", project.get(result.record)["data"]["text"])

    def test_presets_are_shown_without_contact(self):
        with mock.patch.object(mcp_client, "Stdio", side_effect=AssertionError), mock.patch.object(mcp_client, "Http", side_effect=AssertionError):
            for name in connect.presets():
                self.assertEqual(self.run_("connect", "presets", name)[0], 0)
                folder = ["--folder", str(self.dir)] if "asks" in connect.presets()[name] else []
                self.assertEqual(self.run_("connect", "add", name, *folder)[0], 0, name)
            self.assertEqual(self.run_("connect", "list")[0], 0)


class Presets(unittest.TestCase):
    """The read lists against lists of tools recorded from the real servers."""

    def test_facts_are_complete(self):
        for name, spec in connect.presets().items():
            for field in ("title", "about", "source", "license", "version", "checked", "setup", "proof", "list"):
                self.assertTrue(spec.get(field), f"{name} {field}")
            self.assertIn(spec["proof"], cmd_connect.PROOF)
            self.assertFalse(set(spec["read"] or ()) & set(spec["never"]))

    def test_programs_are_pinned(self):
        for name, spec in connect.presets().items():
            if "program" in spec:
                self.assertTrue(any(c.endswith(("@"+spec["version"], ":v"+spec["version"])) for c in spec["program"]), name)

    def test_every_listed_tool_counts_as_reading(self):
        for name, spec in connect.presets().items():
            for tool in spec["read"] or ():
                self.assertEqual(connect.kind_of(dict(preset=name), dict(name=tool)), "read", f"{name} {tool}")

    def test_read_lists_fit_the_recorded_tools(self):
        self.assertGreaterEqual(len(LISTS), 12)
        for name, recorded in LISTS.items():
            tools, spec = {t["name"]: t for t in recorded["tools"]}, connect.presets()[name]
            self.assertLessEqual(set(spec["read"]), set(tools), name)
            marked = {t for t in spec["read"] if not tools[t]["annotations"].get("readOnlyHint")}
            self.assertLessEqual(marked, {"browser_navigate", "browser_navigate_back", "browser_close", "browser_resize"}, name)

    def test_servers_that_change_things_stay_closed(self):
        closed = dict(browser="browser_click browser_type browser_evaluate browser_run_code_unsafe browser_file_upload", filesystem="write_file edit_file move_file delete_file",
                      obsidian="write_note delete_note move_note", github="merge_pull_request push_files create_issue issue_write", gmail="start_google_auth")
        for name, tools in closed.items():
            for tool in tools.split():
                self.assertIn(tool, {t["name"] for t in LISTS[name]["tools"]})
                self.assertEqual(connect.kind_of(dict(preset=name), dict(name=tool, annotations=dict(readOnlyHint=True))), "write", tool)
        self.assertEqual(connect.kind_of(dict(preset="stripe"), dict(name="send_money")), "never")

    def test_without_a_read_list_the_mark_counts(self):
        for name, notes, kind in (("list_issues", dict(readOnlyHint=True), "read"), ("list_issues", {}, "write"), ("createIssue", dict(readOnlyHint=True), "write"),
                                  ("list_issues", dict(readOnlyHint=True, destructiveHint=True), "write")):
            self.assertEqual(connect.kind_of(dict(preset="linear"), dict(name=name, annotations=notes)), kind)


if __name__ == "__main__":
    signal.alarm(120) if hasattr(signal, "alarm") else None
    unittest.main()
