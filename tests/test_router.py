"""Choosing skills from plain words, without a model."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support import ROOT
from vtlib import catalog, router

SKILLS = catalog.load(base=ROOT/"catalog")


class RouterTests(unittest.TestCase):
    def test_everyday_words_are_never_a_match(self):
        """"I keep hearing" once led to a skill that "keeps" one company story."""
        found = router.route("I keep hearing we should charge more, is that right", SKILLS)
        self.assertEqual((found["verdict"], found["skills"]), ("not sure", []))
        self.assertIn("pricing-packaging", [g["id"] for g in found["guesses"]])
        self.assertEqual(router.Index(SKILLS).search("keep trying every day"), [])

    def test_unrelated_requests_get_no_skill(self):
        cases = json.loads((ROOT/"evaluation/routing_cases.json").read_text(encoding="utf-8"))["cases"]
        self.assertEqual(router.score([c for c in cases if not c["want"]], SKILLS)["refused"], 1)

    def test_several_wishes_get_a_skill_each(self):
        got = [s["id"] for s in router.route("Write a job description, then an interview kit for the role", SKILLS)["skills"]]
        self.assertLessEqual({"job-description", "interview-kit"}, set(got))

    def test_hard_cases_name_real_skills_and_can_be_scored(self):
        done = subprocess.run([sys.executable, str(ROOT/"evaluation/routing.py"), "--hard"], capture_output=True, text=True, check=True)
        self.assertIn("neighbour", json.loads(done.stdout))


class QuickCheckTests(unittest.TestCase):
    def test_a_changed_added_or_missing_file_is_noticed(self):
        for change in ("changed", "added", "missing"):
            with self.subTest(change), tempfile.TemporaryDirectory() as home:
                folder = Path(home)/"decision-brief"
                shutil.copytree(ROOT/"catalog/skills/decision-brief", folder)
                entry = catalog.read_manifest(folder/"skill.json")
                self.assertEqual(catalog.problems(entry, folder, quick=True), [])
                if change == "added":
                    (folder/"extra.md").write_text("api key AKIA"+"ABCDEFGHIJKLMNOP", encoding="utf-8")
                elif change == "missing":
                    (folder/"SKILL.md").unlink()
                else:
                    (folder/"SKILL.md").write_text((folder/"SKILL.md").read_text(encoding="utf-8")+"\nMore.", encoding="utf-8")
                self.assertTrue(catalog.problems(entry, folder, quick=True))
