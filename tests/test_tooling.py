"""The fence around imported scripts, and every sample case they come with."""
import json
import os
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from support import ROOT, TempCase
from vtlib import catalog, tooling


class FenceTests(TempCase):
    """Scripts written here to misbehave, run as if they had been reviewed."""

    def run_code(self, code, args=(), **more):
        folder = self.dir/"skill/scripts"
        folder.mkdir(parents=True, exist_ok=True)
        (folder/"x.py").write_text(code, encoding="utf-8")
        with mock.patch.object(tooling, "_reviewed"):
            return tooling.run(dict(id="skill/x", skill="skill", path=str(folder/"x.py")), args, **more)

    def refused(self, code, args=()):
        got = self.run_code(code, args)
        self.assertNotEqual(got["code"], 0, got)
        self.assertIn("PermissionError", got["trouble"])

    def test_no_network(self):
        self.refused("import socket\nsocket.create_connection(('127.0.0.1', 9))")
        self.refused("import urllib.request\nurllib.request.urlopen('http://127.0.0.1:9')")

    def test_no_other_programs(self):
        self.refused("import subprocess, sys\nsubprocess.run([sys.executable, '-c', '1'])")
        self.refused("import os\nos.system('true')")
        self.refused("import os\nos.execv('/bin/ls', ['ls'])")

    def test_reads_only_what_was_named(self):
        secret = self.dir/"secret.txt"
        secret.write_text("private", encoding="utf-8")
        self.refused(f"print(open({str(secret)!r}).read())")
        self.refused(f"import os\nprint(os.listdir({str(self.dir)!r}))")
        self.refused(f"import os\nos.symlink({str(secret)!r}, 'link')\nprint(open('link').read())")
        got = self.run_code("import sys\nprint(open(sys.argv[1]).read())", [str(secret)])
        self.assertEqual((got["code"], got["output"].strip()), (0, "private"))
        self.assertEqual(self.run_code("import sys\nprint(open(sys.argv[1].split('=')[1]).read())", [f"--in={secret}"])["output"].strip(), "private")

    def test_the_browser_cannot_name_files(self):
        secret = self.dir/"secret.txt"
        secret.write_text("for my eyes", encoding="utf-8")
        got = self.run_code("import sys\nprint(open(sys.argv[1]).read())", [str(secret)], outside=False)
        self.assertIn("PermissionError", got["trouble"])
        self.assertNotIn("for my eyes", got["output"]+got["trouble"])

    def test_writes_only_in_its_folder(self):
        mine = self.dir/"mine.txt"
        mine.write_text("as it was", encoding="utf-8")
        for code in ("import sys\nopen(sys.argv[1], 'w').write('x')", "import os, sys\nos.remove(sys.argv[1])", "import os, sys\nos.rename(sys.argv[1], 'here')",
                     "import os, sys\nos.close(os.open(sys.argv[1], os.O_WRONLY | os.O_TRUNC))"):
            self.refused(code, [str(mine)])
        self.assertEqual(mine.read_text(encoding="utf-8"), "as it was")
        got = self.run_code("open('new.txt', 'w').write('made')", keep=self.dir/"out")
        self.assertEqual((got["made"], (self.dir/"out/new.txt").read_text(encoding="utf-8")), ({"new.txt": "made"}, "made"))

    def test_clean_environment(self):
        with mock.patch.dict(os.environ, VT_TEST_KEY="value"):
            got = self.run_code("import os, sys\nprint(os.environ.get('VT_TEST_KEY'), os.path.expanduser('~'))")
        self.assertIn("None", got["output"])
        self.assertNotIn(str(Path.home()), got["output"])

    def test_ends_when_it_hangs_or_floods(self):
        with self.assertRaisesRegex(ValueError, "did not finish"):
            self.run_code("while True: pass", timeout=1)
        with self.assertRaisesRegex(ValueError, "wrote more than"):
            self.run_code("print('x'*3_000_000)")

    def test_crash_is_reported_in_one_line(self):
        self.assertEqual(self.run_code("1/0")["trouble"], "It stopped with an error: ZeroDivisionError: division by zero")

    def test_a_changed_script_is_not_run(self):
        tool = tooling.get("statistical-significance/hypothesis_tester")
        import shutil
        shutil.copytree(Path(tool["path"]).parents[1], self.dir/"statistical-significance")
        path = self.dir/"statistical-significance/scripts/hypothesis_tester.py"
        path.write_text(path.read_text(encoding="utf-8")+"\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "not the file that was reviewed"):
            tooling.run(dict(tool, path=str(path)), ["--help"])


class CompareTests(unittest.TestCase):
    def test_paths_into_an_answer(self):
        data = dict(rows=[dict(name="a", n=1), dict(name="b", n=2.0000001)], ok=True)
        self.assertEqual([tooling.value_at(data, p) for p in ("rows[1].name", "rows.#", "rows[].name", "ok")], ["b", 2, ["a", "b"], True])

    def test_differences_are_found(self):
        result = dict(code=0, output='{"a": 1.5, "b": [1, 2], "c": true}', trouble="", made={})
        self.assertEqual(tooling.differences(dict(gives={"a": 1.5, "b": [1, 2], "c": True}, says=["1.5"]), result), [])
        self.assertEqual(len(tooling.differences(dict(gives={"a": 1.6, "b": [1, 3], "c": 1, "d": 0}, says=["9"], never=["1.5"], exit=1), result)), 7)


class SampleTests(unittest.TestCase):
    def test_every_sample_gives_its_known_result(self):
        tools = [t for t in tooling.scripts().values() if t["cases"]]
        with ThreadPoolExecutor(4) as pool:
            found = {t["id"]: [(c["why"], d) for c, d in got if d] for t, got in zip(tools, pool.map(tooling.check, tools))}
        self.assertEqual({k: v for k, v in found.items() if v}, {})

    def test_samples_describe_real_scripts(self):
        for path in (catalog.HOME/"samples").glob("*.json"):
            for name, about in json.loads(path.read_text(encoding="utf-8")).items():
                with self.subTest(path.stem, script=name):
                    self.assertTrue((catalog.HOME/"skills"/path.stem/"scripts"/name).is_file())
                    self.assertLessEqual(set(about), {"title", "about", "needs", "status", "problems", "cases", "helper"})
                    self.assertIn(about.get("status", "IMPLEMENTED"), tooling.STATUS)
                    for case in about.get("cases", ()):
                        self.assertTrue(case.get("why") and (case.get("gives") or case.get("says")), "A case needs a reason and an expected result")
                        self.assertLessEqual(set(case), {"why", "args", "files", "stdin", "exit", "gives", "says", "never", "reads"})


class CommandTests(TempCase):
    def vt(self, *args):
        return subprocess.run([sys.executable, str(ROOT/"vt.py"), *args], cwd=self.dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, check=False)

    def test_run_and_save(self):
        ask = ["statistical-significance/hypothesis_tester", "--test", "ztest", "--control-n", "5000", "--control-x", "250", "--treatment-n", "5000", "--treatment-x", "310"]
        self.assertIn("no project", self.vt("tools", "run", "--save", *ask).stderr)
        self.vt("init", "Kits")
        got = self.vt("tools", "run", "--save", *ask)
        self.assertIn("Kept as SRC-1", got.stdout, got.stderr)
        self.assertIn("tool statistical-significance/hypothesis_tester", self.vt("show", "SRC-1").stdout)


if __name__ == "__main__":
    unittest.main()
