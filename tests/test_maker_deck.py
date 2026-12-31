import contextlib
import io
import re
import sys
import unittest
from pathlib import Path

import support
from vtlib import cmd_maker, cli  # noqa: F401  pylint: disable=unused-import
from vtlib.maker import deck

TALK = """---
title: "Pilot & more"
lang: en
---
# Shops lose an hour a day
Eyebrow: Pilot
Eight weeks in three shops.
Notes: Welcome.
## Not a slide, a note

## Counting took 61% less time
- Before: 58 minutes
- After: 23 <b>minutes</b>
Source: our timing sheets
Notes: Explain.

## Two ways
left
|||
right
```
# not a slide
Notes: not a note
```
Notes: Ask.
"""
DOT = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")


def faults(text):
    return {(f["slide"], f["kind"]) for f in deck.check(*deck.parse(text))}


class OutlineTests(unittest.TestCase):
    def test_slides_columns_notes_and_code(self):
        facts, slides = deck.parse(TALK.replace("## Not a slide, a note\n", ""))
        self.assertEqual((facts["title"], [s["title"] for s in slides]), ("Pilot & more", ["Shops lose an hour a day", "Counting took 61% less time", "Two ways"]))
        self.assertEqual((slides[0]["eyebrow"], slides[1]["source"], slides[2]["notes"]), ("Pilot", "our timing sheets", "Ask."))
        self.assertIn("# not a slide\nNotes: not a note", slides[2]["body"])
        for wrong in ("", "words\n# A", "---\ndensity: huge\n---\n# A"):
            with self.assertRaises(ValueError):
                deck.parse(wrong)

    def test_checks(self):
        ok = "# We save an hour\nNotes: a\n"
        self.assertEqual(faults(ok), set())
        self.assertEqual(faults(ok+"## B\n- 1\n- 2\n- 3\n- 4\nNotes: a"), {(2, "full")})
        self.assertEqual(faults(ok+"## Sales grew 40%\nNotes: a"), {(2, "source")})
        self.assertEqual(faults(ok+"## Sales grew 40%\nSource: books\nNotes: a"), set())
        self.assertEqual(faults(ok+"## In 2026 we met 3 people\nNotes: a"), set())
        self.assertEqual(faults(ok+"## We leverage robust tools\nNotes: a"), {(2, "words")})
        self.assertEqual(faults(ok+"## B\n![](a.png)\n"), {(2, "picture"), (2, "notes")})
        self.assertEqual(faults("---\ndensity: read\n---\n# A\n- 1\n- 2\n- 3\n- 4\n"), set())
        self.assertEqual(faults("---\nminutes: 30\n---\n"+ok), {(0, "length")})


class PageTests(support.TempCase):
    def test_one_page_without_anything_from_elsewhere(self):
        (self.dir/"a.png").write_bytes(DOT)
        facts, slides = deck.parse(TALK+"\n## Picture\n![A dot](a.png)\n[x](https://x.test) <script>alert(1)</script>\n")
        text = deck.render(facts, slides, self.dir)
        self.assertEqual(text.count('<section class="slide"'), len(slides))
        self.assertIn("<title>Pilot &amp; more</title>", text)
        self.assertIn('<img alt="A dot" src="data:image/png;base64,', text)
        self.assertEqual(text.count("<script>"), 1)
        self.assertIn("23 &lt;b&gt;minutes", text)
        self.assertEqual(re.findall(r'(?:src|href)="(?!data:)([^"]+)"', text), ["https://x.test"])
        self.assertEqual(text.count("<h1>"), 1)
        for name in ("@SLIDES@", "@TITLE@", "@LANG@"):
            self.assertNotIn(name, text)
        self.assertIn('<div class="columns"><div><p>left</p></div>', text)

    def test_pictures_stay_inside_the_folder(self):
        for file, why in (("../a.png", "outside"), ("gone.png", "no picture"), ("a.svg", "use png")):
            with self.assertRaisesRegex(ValueError, why):
                deck.render(*deck.parse(f"# A\n![x]({file})\n"), self.dir)

    def fake(self, body):
        """Stands in for Chrome: gets the same options."""
        path = self.dir/"chrome"
        path.write_text(f"#!{sys.executable}\nimport sys, time\nout = next(a for a in sys.argv if a.startswith('--print-to-pdf=')).split('=', 1)[1]\n{body}\n")
        path.chmod(0o755)
        return str(path)

    def test_a_browser_that_writes_the_file_but_never_ends_is_closed(self):
        page = self.dir/"a.html"
        page.write_text("x")
        done = self.fake("open(out, 'wb').write(b'%PDF-1.4 /Type /Page /Type /Pages /Type /Page\\n%%EOF')\ntime.sleep(60)")
        self.assertEqual(deck.pdf(page, self.dir/"a.pdf", done, wait=20), 2)
        with self.assertRaisesRegex(ValueError, "did not write a PDF"):
            deck.pdf(page, self.dir/"b.pdf", self.fake("pass"), wait=5)
        self.assertFalse((self.dir/"b.pdf").exists())

    def test_the_command_keeps_what_is_there(self):
        source = self.dir/"t.md"
        source.write_text(TALK)
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out):
            self.assertFalse(cli.main(["deck", "build", str(source)]))
            Path(self.dir/"t.html").write_text("mine")
            self.assertEqual(cli.main(["deck", "build", str(source)]), 1)
        self.assertEqual((self.dir/"t.html").read_text(), "mine")


if __name__ == "__main__":
    unittest.main()
