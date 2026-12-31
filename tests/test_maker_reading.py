"""Captions, books, posts and calls."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

import support
from vtlib import cmd_maker, cli  # noqa: F401  pylint: disable=unused-import
from vtlib.engine import Project
from vtlib.maker import books, ingest, media, openpost
from vtlib.store import Ledger

ROLLING = """WEBVTT
Kind: captions

00:00:00.000 --> 00:00:02.000 align:start
 \nwelcome<00:00:00.500><c> to</c><c> the</c> demo

00:00:02.000 --> 00:00:02.010
welcome to the demo

00:00:02.010 --> 00:00:04.000
welcome to the demo
the export &amp; import is broken

00:00:04.000 --> 00:00:04.010
the export &amp; import is broken

00:00:09.000 --> 00:00:12.000
the export &amp; import is broken
next we look at prices
""".replace(" \n", "")
SRT = "1\n00:00:01,000 --> 00:00:02,000\nNo.\n\n2\n00:00:02,000 --> 00:00:03,000\nNo.\n\n3\n01:00:05,500 --> 01:00:07,000\n<i>Late</i> words\n"


def command(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([str(a) for a in args])
    return code or 0, out.getvalue(), err.getvalue()


class CaptionTests(support.TempCase):
    def test_scrolling_captions_are_read_once_and_a_pause_starts_a_paragraph(self):
        made = media.transcript(ROLLING, "Demo")
        self.assertEqual(made["text"], "# Demo\n\n[0:00] welcome to the demo the export & import is broken\n\n[0:09] next we look at prices\n")

    def test_someone_who_says_no_twice_said_it_twice(self):
        made = media.transcript(SRT, "Call", [(0.0, "Start"), (3600.0, "End")])
        self.assertEqual(made["text"], "# Call\n\n## Start\n\n[0:01] No. No.\n\n## End\n\n[1:00:05] Late words\n")
        self.assertIn("Nothing was written down from 0:03 to 1:00:05", made["warnings"][0])

    def test_a_transcript_that_got_stuck_is_reported(self):
        text = "\n\n".join(f"00:00:{n:02}.000 --> 00:00:{n+1:02}.000\nYep." for n in range(8))
        self.assertIn("repeats 8 times", media.transcript(text)["warnings"][0])
        self.assertEqual(media.loops([(0, 1, "a")]*7), [])

    def test_moments_join_when_close_and_take_other_words(self):
        lines = [(100, 102, "this is broken"), (125, 126, "very confusing"), (300, 301, "a price of ten"), (400, 401, "the prefix is fine")]
        found = media.moments(lines)
        self.assertEqual([(m["from"], m["to"], m["words"]) for m in found], [(80, 146, ["broken", "confusing"])])
        self.assertEqual(media.moments(lines, ["price"])[0]["at"], 300)

    def test_chapters_of_a_description(self):
        self.assertEqual(media.chapters("Links\n0:00 Intro\n(4:30) - Prices\n1:02:03 | End"), [(0, "Intro"), (270, "Prices"), (3723, "End")])
        self.assertEqual(media.chapters("We start at\n12:30 sharp"), [])

    def test_a_web_address_goes_to_yt_dlp_without_cookies_or_download(self):
        fake = self.dir/"yt-dlp"
        fake.write_text(f"#!{sys.executable}\nimport sys, json, pathlib\na = sys.argv\npathlib.Path({str(self.dir/'called')!r}).write_text(json.dumps(a))\nbase = a[a.index('-o')+1].replace('.%(ext)s', '')\n"
                        f"open(base+'.en.vtt', 'w').write({ROLLING!r})\njson.dump(dict(title='A demo', chapters=[dict(start_time=0, title='Hello')]), open(base+'.info.json', 'w'))\n")
        fake.chmod(0o755)
        with mock.patch.dict(os.environ, PATH=str(self.dir)):
            code, out, _ = command("media", "transcript", "https://video.example/1")
        self.assertEqual(code, 0)
        self.assertIn("# A demo\n\n## Hello\n\n[0:00] welcome", out)
        asked = json.loads((self.dir/"called").read_text())
        self.assertLessEqual({"--skip-download", "--no-cookies", "--no-playlist", "--ignore-config"}, set(asked))
        self.assertEqual(asked[-2:], ["--", "https://video.example/1"])
        with mock.patch.dict(os.environ, PATH=str(self.dir/"none")):
            self.assertIn("yt-dlp is not installed", command("media", "transcript", "https://video.example/1")[2])

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_pictures_from_a_real_video(self):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=red:s=64x48:d=2:r=5", "-f", "lavfi", "-i", "color=blue:s=64x48:d=2:r=5", "-filter_complex", "[0][1]concat=n=2", str(self.dir/"v.mp4")], check=True, stdin=subprocess.DEVNULL)
        self.assertEqual([p.name for p in media.frames(self.dir/"v.mp4", self.dir/"a", times=[0, 3])], ["at-000000.jpg", "at-000003.jpg"])
        self.assertEqual(len(media.frames(self.dir/"v.mp4", self.dir/"b", scenes=True)), 1)
        self.assertEqual(len(media.frames(self.dir/"v.mp4", self.dir/"c", every=1, most=3)), 3)
        with self.assertRaisesRegex(ValueError, "not empty"):
            media.frames(self.dir/"v.mp4", self.dir/"a", every=1)


def epub(path, extra=None, entity=""):
    chapter = "<html><head><title>x</title><style>p{{}}</style></head><body><h1>{0}</h1><p>It was a &#8220;bright&#8221; cold day, and the clocks\n were {1}.</p></body></html>"
    files = {"META-INF/container.xml": '<container><rootfiles><rootfile full-path="OPS/book.opf"/></rootfiles></container>',
             "OPS/book.opf": entity+'<package xmlns:dc="d"><metadata><dc:title>Clocks</dc:title><dc:creator>A. Writer</dc:creator></metadata><manifest><item id="n" href="nav.xhtml" properties="nav"/><item id="b" href="b%20two.xhtml"/><item id="a" href="a.xhtml"/><item id="c" href="c.xhtml"/></manifest>'
                             '<spine><itemref idref="n"/><itemref idref="a"/><itemref idref="b"/><itemref idref="c"/></spine></package>',
             "OPS/nav.xhtml": '<nav><a href="a.xhtml">One: Morning</a><a href="b%20two.xhtml#x">Two</a></nav>', "OPS/a.xhtml": chapter.format("I", "striking"), "OPS/b two.xhtml": chapter.format("II", "silent"),
             "OPS/c.xhtml": "<html><body><p>And so on.</p></body></html>", **(extra or {})}
    with zipfile.ZipFile(path, "w") as box:
        for name, text in files.items():
            box.writestr(name, text)
    return path


class BookTests(support.TempCase):
    def test_an_epub_in_reading_order_with_names_from_its_contents(self):
        title, author, chapters = books.read(epub(self.dir/"b.epub"))
        self.assertEqual((title, author, [c[0] for c in chapters]), ("Clocks", "A. Writer", ["One: Morning", "Two"]))
        self.assertEqual(chapters[0][1], "I\n\nIt was a \u201cbright\u201d cold day, and the clocks were striking.")
        self.assertTrue(chapters[1][1].endswith("silent.\n\nAnd so on."))

    def test_protected_damaged_and_hostile_books_are_refused(self):
        lock = '<encryption><EncryptedData><CipherData><CipherReference URI="OPS/{}"/></CipherData></EncryptedData></encryption>'
        for extra, entity, why in (({"META-INF/encryption.xml": lock.format("a.xhtml")}, "", "copy protected"), ({}, '<!DOCTYPE p [<!ENTITY a "b">]>', "entities"), ({"META-INF/container.xml": "<container>"}, "", "damaged")):
            with self.assertRaisesRegex(ValueError, why):
                books.read(epub(self.dir/"b.epub", extra, entity))
        self.assertEqual(len(books.read(epub(self.dir/"b.epub", {"META-INF/encryption.xml": lock.format("f.otf")}))[2]), 2)
        (self.dir/"no.epub").write_text("x")
        with self.assertRaisesRegex(ValueError, "not a readable EPUB"):
            books.read(self.dir/"no.epub")

    def test_text_by_headings_or_by_length_loses_nothing(self):
        body = "Words here. "*30
        self.assertEqual([c[0] for c in books.split(f"Chapter 1\nChapter 2\n\nChapter 1\n{body}\nCHAPTER II: The end\n{body}")], ["Chapter 1", "CHAPTER II: The end"])
        long = "\n\n".join(f"Paragraph {i} is here." for i in range(4000))
        pieces = books.split(long)
        self.assertGreater(len(pieces), 2)
        self.assertEqual("".join("".join(p[1].split()) for p in pieces), "".join(long.split()))

    def test_quotes_are_looked_up(self):
        book = epub(self.dir/"b.epub")
        self.assertEqual(command("book", "quote", book, 'a "bright" cold day, and the CLOCKS were silent')[:2], (0, "Yes, in: Two\n"))
        code, out, _ = command("book", "quote", book, "a bright warm day and the clocks were striking")
        self.assertEqual(code, 1)
        self.assertIn("Closest, in One: Morning", out)


class Site(BaseHTTPRequestHandler):
    answers = {}

    def do_GET(self):  # noqa: N802
        body = self.answers.get(self.path.split("?")[0])
        self.send_response(200 if body is not None else 404)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def log_message(self, *args):
        pass


class PostTests(unittest.TestCase):
    def ask(self, answers):
        """The real reader over HTTP, with the site's host replaced by this computer."""
        Site.answers = answers
        server = HTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.asked = []

        def ask(url):
            self.asked.append(url)
            return openpost.get(f"http://127.0.0.1:{server.server_port}/"+url.split("/", 3)[3])
        return ask

    def test_bluesky_with_its_thread(self):
        def post(text, did="did:plc:a"):
            return dict(author=dict(did=did, handle="jo.test", displayName="Jo"), record=dict(text=text, createdAt="2026-02-01T10:00:00Z", facets=[dict(features=[dict(uri="https://x.test")])]), likeCount=0, replyCount=2)
        ask = self.ask({"/xrpc/com.atproto.identity.resolveHandle": dict(did="did:plc:a"), "/xrpc/app.bsky.feed.getPostThread": dict(thread=dict(post=post("One"), replies=[dict(post=post("Hi", "did:plc:b")), dict(post=post("Two"), replies=[])]))})
        found = openpost.read("https://bsky.app/profile/jo.test/post/3kabc", ask)
        self.assertEqual((found["text"], found["thread"], found["links"], found["likes"], found["reposts"]), ("One", ["Two"], ["https://x.test"], 0, None))
        self.assertTrue(all(u.startswith("https://public.api.bsky.app/") for u in self.asked))
        self.assertIn("0 likes, 2 replies", openpost.markdown(found))

    def test_mastodon_and_hacker_news(self):
        ask = self.ask({"/api/v1/statuses/12": dict(content="<p>Hello<br>there</p>", created_at="2026-02-01", account=dict(acct="jo", display_name="Jo"), favourites_count=3, url="https://social.test/@jo/12")})
        found = openpost.read("https://social.test/@jo/12", ask, check=lambda host: None)
        self.assertEqual((found["text"], found["likes"], found["reposts"]), ("Hello\nthere", 3, None))
        ask = self.ask({"/api/v1/items/7": dict(title="A tool", author="jo", points=5, created_at="2026-02-01", url="https://t.test", children=[dict(author="al", text="<p>Nice", children=[dict(author="jo", text="Thanks")])])})
        self.assertEqual(openpost.read("https://news.ycombinator.com/item?id=7", ask)["thread"], ["al: Nice", "  jo: Thanks"])

    def test_closed_sites_own_network_and_odd_answers(self):
        never = lambda url: self.fail("asked")  # noqa: E731
        for url, why in (("https://x.com/a/status/1", "without an account"), ("https://www.linkedin.com/posts/a", "without an account"), ("http://bsky.app/profile/a/post/b", "https"), ("https://site.test/page", "not the address of a post")):
            with self.assertRaisesRegex(ValueError, why):
                openpost.read(url, never)
        with self.assertRaisesRegex(ValueError, "public internet"):
            openpost.read("https://localhost/@a/1", never)
        with self.assertRaisesRegex(ValueError, "another shape"):
            openpost.read("https://bsky.app/profile/a.test/post/b", self.ask({"/xrpc/com.atproto.identity.resolveHandle": dict(x=1)}))
        with self.assertRaisesRegex(ValueError, "no such public post"):
            openpost.read("https://news.ycombinator.com/item?id=1", self.ask({}))


class IngestTests(unittest.TestCase):
    CALL = """[0:10] Jane Roe: We decided to bill monthly. Should we go with yearly later?
[0:20] Sam: I'll send you the contract by Friday.
Jane: I'll check with legal. The export button is broken on the reports page.
Sam: What does the board think about it?
Jane: We pay $400 a month for the old tool. Nice weather today by the way.
> We decided something in an older mail
"""

    def test_each_kind_with_its_words_line_and_speaker(self):
        found = ingest.extract(self.CALL, "Sam")
        got = {k: [(i["line"], i["who"], i["text"]) for i in v] for k, v in found.items()}
        self.assertEqual(got, dict(decisions=[(1, "Jane Roe", "We decided to bill monthly.")], mine=[(2, "Sam", "I'll send you the contract by Friday.")], theirs=[(3, "Jane", "I'll check with legal.")],
                                   requests=[(3, "Jane", "The export button is broken on the reports page.")], questions=[(1, "Jane Roe", "Should we go with yearly later?"), (4, "Sam", "What does the board think about it?")],
                                   facts=[(5, "Jane", "We pay $400 a month for the old tool.")]))
        self.assertEqual(found["mine"][0]["due"], "Friday")

    def test_a_mail_knows_its_sender_and_drops_what_it_quotes(self):
        found = ingest.extract("From: Jane <jane@example.com>\nSubject: Hi\n\nI will send the file tomorrow.\nOn Monday, 2 March 2026 Sam wrote:\n> I will pay you\n--\nI will not appear\n", "Sam")
        self.assertEqual([(i["who"], i["text"]) for i in found["theirs"]], [("Jane", "I will send the file tomorrow.")])
        self.assertEqual(found["mine"], [])


class KeepTests(support.TempCase):
    def test_transcripts_and_chapters_become_evidence(self):
        (self.dir/"a call.srt").write_text(SRT)
        book = epub(self.dir/"b.epub")
        base = ["--db", self.dir/"p.db"]
        self.assertEqual(command(*base, "media", "keep", self.dir/"a call.srt", "--observed", "2026-02-01")[0], 0)
        self.assertEqual(command(*base, "book", "keep", book, "1", "--observed", "2026-02-02")[0], 0)
        self.assertEqual(command(*base, "book", "keep", book, "1", "--observed", "2026-02-02")[0], 1)
        ledger = Ledger(self.dir/"p.db")
        self.addCleanup(ledger.close)
        rows = [r["data"] for r in Project(ledger).rows().values()]
        self.assertEqual([(r["title"], r["observed"]) for r in rows], [("a call", "2026-02-01"), ("Clocks: One: Morning", "2026-02-02")])
        self.assertIn("[1:00:05] Late words", rows[0]["text"])


if __name__ == "__main__":
    unittest.main()
