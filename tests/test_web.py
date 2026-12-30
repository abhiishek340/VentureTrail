"""Static checks on the interface files. The behaviour itself was tested in a browser; see docs/Evaluation.md."""
import re
import unittest

import support  # noqa: F401  Makes vtlib importable when this file runs alone.
from vtlib import engine, model, stages
from vtlib.server import FILES, WEB


class WebFileTests(unittest.TestCase):
    def setUp(self):
        self.page, first, second, third, self.style = ((WEB/n).read_text(encoding="utf-8") for n in ("index.html", "app.js", "work.js", "trail.js", "style.css"))
        self.code = first+second+third

    def test_text_is_never_turned_into_markup_or_code(self):
        for risky in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "DOMParser"):
            self.assertNotIn(risky, self.code)

    def test_page_obeys_its_own_security_policy(self):
        self.assertNotRegex(self.page, r"<style|\sstyle=|\son\w+=")
        self.assertNotRegex(self.page, r"<script(?![^>]*\ssrc=)")

    def test_nothing_is_loaded_from_another_host(self):
        for text in (self.page, self.code, self.style):
            self.assertEqual(re.findall(r"(?:https?:)?//[a-z0-9.-]+\.[a-z]{2,}", text), [])

    def test_every_file_the_page_asks_for_is_served(self):
        asked = re.findall(r'(?:src|href)="(/[^"]+)"', self.page)+re.findall(r'url\("(/[^"]+)"\)', self.style)
        self.assertIn("/national-park.woff2", asked)
        for path in asked:
            self.assertTrue((WEB/FILES[path][0]).is_file(), path)

    def test_every_page_has_an_icon(self):
        views = re.search(r"const VIEWS = \[(.*?)\n\];", self.code, re.S).group(1)
        pages = re.findall(r'\["(\w+)", "[^"]+"\]', views)
        self.assertEqual(len(pages), 14)
        for name in pages:
            self.assertIn(f'<symbol id="i-{name}"', self.page)

    def test_movement_stops_when_the_reader_asks_for_less(self):
        still = self.style.split("@media (prefers-reduced-motion: no-preference)")[0]
        self.assertNotRegex(still, r"\b(?:animation|transition):")
        self.assertIn("prefers-reduced-motion: reduce", self.code)

    def test_the_typeface_keeps_its_license(self):
        self.assertIn("SIL OPEN FONT LICENSE", (WEB/"LICENSE-national-park").read_text(encoding="utf-8").upper())

    def test_stage_names_match_the_terminal(self):
        listed = dict(re.findall(r'(\w+): "([^"]+)"', re.search(r"const STAGES = \{(.*?)\}", self.code).group(1)))
        self.assertEqual(listed, engine.NOUNS)
        self.assertLessEqual(set(listed), set(stages.STEPS))

    def test_every_record_type_offered_exists(self):
        offered = re.search(r'const kinds = \[(.*?)\]', self.code).group(1)
        self.assertLessEqual(set(re.findall(r'"(\w+)"', offered)), set(model.TYPES))
