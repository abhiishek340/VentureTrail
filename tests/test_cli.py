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
