"""Static checks on the interface files. The behaviour itself was tested in a browser; see docs/Evaluation.md."""
import re
import unittest

import support  # noqa: F401  Makes vtlib importable when this file runs alone.
from vtlib import engine, model, stages
from vtlib.server import WEB


class WebFileTests(unittest.TestCase):
    def setUp(self):
        self.page, first, second, self.style = ((WEB/n).read_text(encoding="utf-8") for n in ("index.html", "app.js", "work.js", "style.css"))
        self.code = first+second

    def test_text_is_never_turned_into_markup_or_code(self):
        for risky in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "DOMParser"):
            self.assertNotIn(risky, self.code)

    def test_page_obeys_its_own_security_policy(self):
        self.assertNotRegex(self.page, r"<style|\sstyle=|\son\w+=")
        self.assertNotRegex(self.page, r"<script(?![^>]*\ssrc=)")

    def test_nothing_is_loaded_from_another_host(self):
        for text in (self.page, self.code, self.style):
            self.assertEqual(re.findall(r"(?:https?:)?//[a-z0-9.-]+\.[a-z]{2,}", text), [])

    def test_stage_names_match_the_terminal(self):
        listed = dict(re.findall(r'(\w+): "([^"]+)"', re.search(r"const STAGES = \{(.*?)\}", self.code).group(1)))
        self.assertEqual(listed, engine.NOUNS)
        self.assertLessEqual(set(listed), set(stages.STEPS))

    def test_every_record_type_offered_exists(self):
        offered = re.search(r'const kinds = \[(.*?)\]', self.code).group(1)
        self.assertLessEqual(set(re.findall(r'"(\w+)"', offered)), set(model.TYPES))
