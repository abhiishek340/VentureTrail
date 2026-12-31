import json
import signal
import subprocess
import sys

from support import ROOT, TempCase


class CliCase(TempCase):
    def vt(self, *args, stdin=None, fails=False):
        run = subprocess.run([sys.executable, str(ROOT/"vt.py"), *map(str, args)], cwd=self.dir, input=stdin,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, check=False)
        self.assertEqual(run.returncode, 1 if fails else 0, run.stderr or run.stdout)
        if fails:
            self.assertNotIn("Traceback", run.stderr)
            return run.stderr
        return run.stdout


class StageCommandTests(CliCase):
    def test_reading_creates_nothing(self):
        for args in (["status"], ["next", "launch"], ["template", "brief"], ["prompt", "brief"], ["report"], ["history"],
                     ["guide", "market"], ["list"], ["plan", "launch"], ["check"]):
            self.assertTrue(self.vt(*args), args)
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_save_and_retry(self):
        item = json.loads(self.vt("template", "brief"))
        item["data"].update({k: "Something" for k in item["data"] if k != "sources"},
                            sources=[dict(ref="Memo", date="2026-01-02", supports="All of it")])
        text = json.dumps(item)
        self.assertIn("Recorded revision 1", self.vt("--request", "a", "save", "-", stdin=text))
        self.assertIn("Recorded revision 1", self.vt("--request", "a", "save", "-", stdin=text))
        self.assertIn("Outdated template", self.vt("save", "-", stdin=text, fails=True))
        self.assertIn("research (ready)", self.vt("next", "launch"))

    def test_errors_are_one_line(self):
        self.assertIn("not valid JSON", self.vt("save", "-", stdin="{", fails=True))
        self.assertIn("No such file", self.vt("save", "missing.json", fails=True))
        self.assertIn("Unknown step", self.vt("save", "-", stdin="[]", fails=True))
        (self.dir/"x.db").write_text("not a database at all, but long enough to be read")
        self.assertIn("VentureTrail:", self.vt("--db", "x.db", "status", fails=True))


class ProjectCommandTests(CliCase):
    def test_first_run_points_somewhere(self):
        self.assertIn('init "My idea"', self.vt("today"))
        self.assertIn("No projects yet", self.vt("projects"))
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_two_projects_stay_apart(self):
        self.vt("new", "Library pilots")
        self.assertIn("--project school-pilots", self.vt("new", "School pilots", "--path", "existing"))
        self.assertIn("Choose one with --project", self.vt("today", fails=True))
        self.assertIn("Library pilots", self.vt("--project", "library-pilots", "today"))
        self.assertIn("Did you mean", self.vt("--project", "library-pilot", "today", fails=True))
        data = json.loads(self.vt("--json", "projects"))
        self.assertEqual([p["path"] for p in data], ["new-idea", "existing"])

    def test_today_names_the_next_step(self):
        self.vt("new", "One question", "--path", "question")
        self.assertIn("Next step: claim. Write the claim", self.vt("today"))


class RecordCommandTests(CliCase):
    def setUp(self):
        super().setUp()
        self.vt("new", "Pilots")
        self.vt("add", "source", "title=Call with P1", "kind=interview", "ref=notes/p1", "observed=2026-02-01",
                "quality=firsthand", "text=We dread Fridays")
        self.vt("add", "claim", "statement=They chase gear by hand", "kind=fact", "--link", "supports:SRC-1")

    def test_show_and_trace(self):
        text = self.vt("show", "CLM-1")
        self.assertIn("Evidence: supported", text)
        self.assertIn("  for SRC-1 · Call with P1 — 2026-02-01 notes/p1", text)
        self.assertEqual(json.loads(self.vt("--json", "show", "CLM-1"))["standing"]["verdict"], "supported")
        self.assertIn("No record 'CLM-9'", self.vt("show", "CLM-9", fails=True))

    def test_search(self):
        self.assertIn("SRC-1", self.vt("search", "fridays"))
        self.assertIn("Nothing found", self.vt("search", "fridays", "--as-of", "2026-01-01"))

    def test_field_kinds_are_read(self):
        self.vt("add", "assumption", "statement=They pay", "impact=5", "uncertainty=4", "status=open")
        self.assertIn("Computed priority: 20", self.vt("show", "ASM-1"))
        self.assertIn("must be a number", self.vt("add", "assumption", "impact=high", fails=True))
        self.assertIn("name=value", self.vt("add", "claim", "kind=fact", "oops", fails=True))
        self.assertIn("Write a link as", self.vt("add", "claim", "statement=a b", "kind=fact", "--link", "SRC-1", fails=True))

    def test_json_input(self):
        self.vt("add", "claim", "-", stdin=json.dumps(dict(statement="A = B", kind="belief")))
        self.assertIn("A = B", self.vt("show", "CLM-2"))

    def test_fields_help(self):
        self.assertIn("observed           required   past", self.vt("fields", "source"))
        self.assertIn("claim", self.vt("fields"))


class CorrectionCommandTests(CliCase):
    def setUp(self):
        super().setUp()
        from story import build
        build(self.dir/"p.db").ledger.close()

    def vt(self, *args, **options):
        return super().vt("--db", "p.db", *args, **options)

    def code(self, text):
        return text.split("--confirm ")[1].strip()

    def test_duplicate_order_from_preview_to_undo(self):
        ask = ["exclude", "DAT-1", 3, "--reason", "Duplicate of 1002"]
        preview = self.vt(*ask)
        self.assertIn("result · Result · recomputed\n    value: 3 → 2", preview)
        self.assertIn("decide · Decision · current → stale\n    because result · value changed from 3 to 2", preview)
        self.assertIn("Not affected: brief, research, market, experiment, pricing, finance", preview)
        self.assertIn("result       current", self.vt("status"))
        self.assertNotIn("Decide again", self.vt("today"))
        self.assertIn("Needs review now: decide, spec, verify, launch", self.vt(*ask, "--confirm", self.code(preview)))
        self.assertIn("Decide again", self.vt("today"))
        change = [c for c in json.loads(self.vt("--json", "timeline")) if c["kind"] == "correct"][0]["id"]
        back = ["undo", change, "--reason", "It was a real order"]
        self.vt(*back, "--confirm", self.code(self.vt(*back)))
        self.assertIn("(undone)", self.vt("timeline"))
        self.assertNotIn("Decide again", self.vt("today"))

    def test_old_confirmation_code(self):
        ask = ["correct", "finance", "cash=12000", "--reason", "Bank statement"]
        code = self.code(self.vt(*ask))
        self.vt(*ask, "--confirm", code)
        self.assertIn("changed after this preview", self.vt("correct", "finance", "cash=9", "--reason", "x", "--confirm", code,
                                                            fails=True))

    def test_wording(self):
        out = self.vt("correct", "brief", "pain=Chasing gaer", "--reason", "x", "--wording")
        self.assertNotIn("stale", out)
        self.assertIn("Record this as a correction", self.vt("correct", "brief", "pain=Losing gear", "--reason", "x",
                                                            "--wording", fails=True))


class FileCommandTests(CliCase):
    def test_import_change_and_refresh(self):
        (self.dir/"orders.csv").write_text("order,site\n1,A\n2,B\n2,B\n")
        out = self.vt("import", "orders.csv", "--observed", "2026-01-05", "--key", "order", "--quality", "firsthand")
        self.assertIn("DAT-1", out)
        self.vt("add", "calculation", "title=Orders", "formula=count_rows", "inputs={}", "--link", "uses:DAT-1.rows>inputs.rows")
        self.assertIn("Computed value: 2", self.vt("show", "CAL-1"))
        (self.dir/"orders.csv").write_text("order,site\n1,A\n2,B\n3,C\n")
        self.assertIn("changed on disk", self.vt("today"))
        ask = ["refresh", "DAT-1", "--reason", "New export"]
        preview = self.vt(*ask)
        self.vt(*ask, "--confirm", preview.split("--confirm ")[1].strip())
        self.assertIn("Computed value: 3", self.vt("show", "CAL-1"))
        self.assertIn("Nothing is waiting", self.vt("today"))

    def test_wrong_options_and_files(self):
        (self.dir/"a.md").write_text("hello there")
        (self.dir/"a.pdf").write_text("x")
        self.assertIn("--key applies to CSV", self.vt("import", "a.md", "--observed", "2026-01-05", "--key", "x", fails=True))
        self.assertIn(".txt or .md", self.vt("import", "a.pdf", "--observed", "2026-01-05", fails=True))
        self.assertIn("in the future", self.vt("import", "a.md", "--observed", "2999-01-05", fails=True))

    def test_calculate_without_saving(self):
        self.assertIn("runway", self.vt("calc"))
        out = json.loads(self.vt("calc", "net_revenue", "-", stdin=json.dumps(dict(
            currency="USD", period="month", periods_per_year=12, recurring=10, one_time=0))))
        self.assertEqual(out["annualised_recurring"], 120)
        self.assertEqual(list(self.dir.iterdir()), [])


class ReleaseCommandTests(CliCase):
    def setUp(self):
        super().setUp()
        from story import build
        build(self.dir/"p.db").ledger.close()

    def vt(self, *args, **options):
        return super().vt("--db", "p.db", *args, **options)

    def test_review_quotes_what_was_read(self):
        code = json.loads(self.vt("--json", "review", "launch"))["code"]
        self.assertIn("not the version", self.vt("review", "launch", "--code", "guess", "--by", "Kim", "--note", "ok", fails=True))
        self.assertIn("names the person", self.vt("review", "launch", "--code", code, fails=True))
        self.vt("review", "launch", "--code", code, "--by", "Kim", "--note", "Read the draft")
        self.assertIn("Approved by Kim", self.vt_any("ready"))

    def vt_any(self, *args):
        run = subprocess.run([sys.executable, str(ROOT/"vt.py"), "--db", "p.db", *args], cwd=self.dir, stdout=subprocess.PIPE,
                             universal_newlines=True, check=False)
        self.assertEqual(run.returncode, 3)
        return run.stdout

    def test_documents_export_and_check(self):
        for name in ("record", "plan", "weekly", "board"):
            self.assertTrue(self.vt("document", name).startswith("# "))
        self.vt("export", "out.json")
        self.assertIn("Export is consistent: 13 records", self.vt("check-export", "out.json"))
        self.assertIn("exists", self.vt("export", "out.json", fails=True))

    def test_backup_restore_and_verify(self):
        self.vt("backup", "copy.db")
        self.vt("add", "claim", "statement=Later", "kind=belief")
        self.assertIn("previous database is at", self.vt("restore", "copy.db"))
        self.assertIn("No record", self.vt("show", "CLM-1", fails=True))
        self.assertIn("13 revisions in 1 project(s) are intact", self.vt("verify-data"))


class BrowserCommandTests(CliCase):
    def start(self, *args):
        # A background shell ignores Control-C and children inherit that, so set it back for the child.
        earlier = signal.signal(signal.SIGINT, signal.default_int_handler)
        try:
            process = subprocess.Popen([sys.executable, str(ROOT/"vt.py"), *args, "--no-open"], cwd=self.dir,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        finally:
            signal.signal(signal.SIGINT, earlier)
        self.addCleanup(process.stderr.close)
        self.addCleanup(process.stdout.close)
        lines = [process.stdout.readline() for _ in range(3)]
        return process, lines[2].strip()

    def test_demo_cleans_up_when_its_terminal_closes(self):
        import os
        from unittest import mock
        for number in (signal.SIGTERM, signal.SIGHUP):
            with mock.patch.dict(os.environ, TMPDIR=str(self.dir)):
                process, _ = self.start("demo")
            self.assertEqual(len(list(self.dir.iterdir())), 1)
            process.send_signal(number)
            self.assertEqual(process.wait(30), 0, process.stderr.read())
            self.assertEqual(list(self.dir.iterdir()), [])

    def test_stop_signals_are_handled_before_the_demo_writes_or_says_anything(self):
        from unittest import mock
        from vtlib import cli
        numbers = [signal.SIGTERM, signal.SIGHUP]
        for number in numbers:
            self.addCleanup(signal.signal, number, signal.getsignal(number))
            signal.signal(number, signal.SIG_DFL)
        with mock.patch.object(cli.tempfile, "TemporaryDirectory", side_effect=KeyboardInterrupt), mock.patch("sys.stderr"):
            self.assertEqual(cli.main(["demo", "--no-open"]), 130)
        self.assertEqual([signal.getsignal(n) for n in numbers], [signal.default_int_handler]*2)

    def test_demo_answers_and_cleans_up(self):
        import urllib.request
        process, address = self.start("demo")
        base, key = address.split("/#key=")
        ask = urllib.request.Request(base+"/api/state", headers={"X-VentureTrail-Key": key})
        with urllib.request.urlopen(ask, timeout=60) as reply:
            state = json.load(reply)
        self.assertTrue(state["demo"])
        self.assertIn("fictional", state["project"]["name"])
        process.send_signal(signal.SIGINT)
        self.assertEqual(process.wait(30), 0, process.stderr.read())
        self.assertEqual(list(self.dir.iterdir()), [])
