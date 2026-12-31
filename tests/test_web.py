"""Static checks on the interface files. The behaviour itself was tested in a browser; see docs/visual-qa.md."""
import re
import unittest

import support  # noqa: F401  Makes vtlib importable when this file runs alone.
from vtlib import engine, model, stages
from vtlib.server import FILES, WEB


class WebFileTests(unittest.TestCase):
    def setUp(self):
        self.page, self.style, *scripts = ((WEB/n).read_text(encoding="utf-8") for n in ("index.html", "style.css", "theme.js", "app.js", "work.js", "tools.js", "live.js", "trail.js"))
        self.code = "".join(scripts)

    def colors(self, theme):
        """The colour tokens of one theme. The dark theme changes some of the light one."""
        blocks = [re.search(r":root \{(.*?)\n\}", self.style, re.S).group(1)]
        if theme == "dark":
            blocks.append(re.search(r'\[data-theme="dark"\] \{(.*?)\n\}', self.style, re.S).group(1))
        return dict(pair for block in blocks for pair in re.findall(r"--([a-z0-9-]+): (#[0-9a-f]{6})", block))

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
        self.assertIn("/theme.js", asked)
        for path in asked:
            self.assertTrue((WEB/FILES[path][0]).is_file(), path)

    def test_no_file_is_left_unused(self):
        self.assertEqual({p.name for p in WEB.iterdir()}, {name for name, _ in FILES.values()})

    def test_the_theme_is_known_before_anything_is_drawn(self):
        self.assertLess(self.page.index('<script src="/theme.js"></script>'), self.page.index('rel="stylesheet"'))

    def test_every_page_has_an_icon(self):
        views = re.search(r"const VIEWS = \[(.*?)\n\];", self.code, re.S).group(1)
        pages = re.findall(r'\["(\w+)", "[^"]+"\]', views)
        self.assertEqual(len(pages), 17)
        for name in pages:
            self.assertIn(f'<symbol id="i-{name}"', self.page)

    def test_movement_stops_when_the_reader_asks_for_less(self):
        still = self.style.split("@media (prefers-reduced-motion: no-preference)")[0]
        self.assertNotRegex(still, r"\b(?:animation|transition):")
        self.assertIn("prefers-reduced-motion: reduce", self.code)

    def test_every_icon_and_token_in_use_exists(self):
        drawn = set(re.findall(r'<symbol id="i-(\w+)"', self.page))
        used = set(re.findall(r'href="#i-(\w+)"', self.page)) | set(re.findall(r'(?:icon|blank)\("(\w+)"', self.code))
        self.assertGreater(len(used), 10)
        self.assertLessEqual(used, drawn)
        named = set(re.findall(r"(--[a-z0-9-]+):", self.style)) | {"--depth", "--share", "--n"}  # The last three are set by the scripts.
        self.assertLessEqual(set(re.findall(r"var\((--[a-z0-9-]+)", self.style)), named)

    def test_words_and_controls_have_enough_contrast(self):
        def light(color):
            parts = [int(color[i:i+2], 16)/255 for i in (1, 3, 5)]
            return sum(w*(c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4) for w, c in zip((.2126, .7152, .0722), parts))
        for theme in ("light", "dark"):
            c = self.colors(theme)
            pairs = [(ink, ground, 4.5) for ink in ("text", "soft", "faint", "accent", "good", "warn", "bad", "info") for ground in ("bg", "bar", "surface", "raised")]
            pairs += [("on-accent", "accent", 4.5), ("on-accent", "accent-hover", 4.5), ("text", "tint", 4.5), ("text", "hover", 4.5), ("soft", "hover", 4.5), ("warn", "warn-wash", 4.5), ("soft", "warn-wash", 4.5), ("bad", "bad-wash", 4.5)]
            pairs += [(line, ground, 3) for line in ("edge", "focus", "ahead") for ground in ("bg", "surface")]
            for ink, ground, least in pairs:
                a, b = sorted((light(c[ink]), light(c[ground])), reverse=True)
                self.assertGreaterEqual((a+.05)/(b+.05), least, f"{ink} on {ground}, {theme}")

    def test_stage_names_match_the_terminal(self):
        listed = dict(re.findall(r'(\w+): "([^"]+)"', re.search(r"const STAGES = \{(.*?)\}", self.code).group(1)))
        self.assertEqual(listed, engine.NOUNS)
        self.assertLessEqual(set(listed), set(stages.STEPS))

    def test_every_record_type_offered_exists(self):
        offered = re.search(r'const kinds = \[(.*?)\]', self.code).group(1)
        self.assertLessEqual(set(re.findall(r'"(\w+)"', offered)), set(model.TYPES))
