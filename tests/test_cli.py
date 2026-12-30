import json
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
        self.assertIn('new "My idea"', self.vt("today"))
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
