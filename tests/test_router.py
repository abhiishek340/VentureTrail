"""Choosing skills from plain words, without a model."""
import json
import subprocess
import sys
import unittest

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
