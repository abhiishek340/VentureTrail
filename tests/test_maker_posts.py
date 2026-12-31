"""The post queue and the dispute packet."""
import contextlib
import datetime as dt
import io
import json
import os
import unittest

import support
from vtlib import cmd_maker, cli  # noqa: F401  pylint: disable=unused-import
from vtlib.maker import dispute, posts

DAY = dt.date(2026, 3, 1)


def post(n, kind="teach", about="App", place="x", text=None, day=None, state="draft"):
    return dict(id=n, kind=kind, about=about, place=place, text=text or ["Stock counts take an hour", "We moved the old server", "Three lessons from May", "Look at this new chart", "Who else keeps paper lists"][n-1], day=day, state=state)


def said(found, n):
    return " / ".join(f["text"] for f in found if f["post"] == n)


class QueueTests(unittest.TestCase):
    def test_single_drafts(self):
        text = said(posts.check([post(1, text="Hot take: buy https://x.test #sale \U0001F600 "+"a"*300)], DAY), 1)
        for want in ("takes 280", "link in the text", "hashtags", "emoji", "Opens with"):
            self.assertIn(want, text)
        self.assertEqual(posts.check([post(1)], DAY), [])
        self.assertEqual(posts.check([post(1, text="#sale", state="posted")], DAY), [])

    def test_x_counts_addresses_and_wide_signs_its_own_way(self):
        self.assertEqual(posts.length("a https://example.com/"+"b"*200, "x"), 25)
        self.assertEqual(posts.length("\u65e5\u672c", "x"), 4)
        self.assertEqual(posts.length("\u201ca\u201d", "x"), 3)

    def test_rhythm(self):
        row = [post(1, "ask", "A", day="2026-03-02", state="posted"), post(2, "ask", "B", day="2026-03-03"), post(3, "ask", "C", day="2026-03-06"), post(4, "build", "D", day="2026-03-19"), post(5, "ask", "D", day="2026-03-20")]
        found = posts.check(row, DAY)
        self.assertIn("right after post 1", said(found, 2))
        self.assertIn("third ask within a week", said(found, 3))
        self.assertIn("one day after post 4", said(found, 5))
        self.assertIn("4 of 5 posts ask", said(found, None))
        self.assertEqual(posts.check([dict(p, place=place) for p, place in zip(row[:2], ("x", "linkedin"))], DAY), [])

    def test_repeats_are_found_but_one_post_on_two_places_is_fine(self):
        text = "We cut the time for a stock count from an hour to twenty minutes"
        self.assertIn("Nearly the same as post 1", said(posts.check([post(1, text=text, state="posted", day="2026-02-01"), post(2, text=text+"!")], DAY), 2))
        self.assertEqual(posts.check([post(1, text=text, day="2026-03-02"), post(2, text=text, place="linkedin", day="2026-03-02")], DAY), [])

    def test_the_plan_puts_the_longest_waiting_first_and_keeps_asks_apart(self):
        row = [post(1, "ask", "Old", day="2026-01-01", state="posted"), post(2, "ask", "New", day="2026-02-25", state="posted"), post(3, "teach", "Never")]
        self.assertEqual([(s["about"], s["days"], s["overdue"]) for s in posts.standing(row, DAY)], [("Never", None, True), ("Old", 59, True), ("New", 4, False)])
        week = posts.plan(row, DAY)
        self.assertEqual([(d["day"][-2:], d["about"]) for d in week if d["kind"] == "ask"], [("01", "Never"), ("04", "Old")])
        self.assertEqual([d["kind"] for d in week if d["kind"] != "ask"], ["teach", "build", "teach", "build", "teach"])
        kept = posts.plan(row+[post(4, "ask", "Mine", day="2026-03-02")], DAY)
        self.assertEqual((kept[1]["post"], kept[0]["kind"]), (4, "teach"))


class PacketTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.case = self.dir/"case"
        self.case.mkdir()
        self.put("case.json", json.dumps(dict(id="dp_1", reason="product_not_received", amount=49, currency="USD", charged_at="2026-02-01T10:00:00+01:00", due="2026-03-10", customer="Test Person")))

    def put(self, name, text):
        (self.case/name).write_text(text)

    def test_an_empty_case_says_what_is_needed(self):
        b = dispute.build(self.case, DAY)
        self.assertFalse(b["ready"])
        self.assertEqual([m["kind"] for m in b["missing"] if m["level"] == "needed"], ["service", "activity", "shipping"])
        self.assertEqual(b["left"], 9)

    def test_a_packet_in_utc_with_kinds_apart_and_open_questions(self):
        self.put("activity-app.csv", "at,kind,detail\n2026-02-03T09:00:00+01:00,view,Lesson 1 | intro\n2026-02-02T09:00:00Z,download,book.pdf\n")
        self.put("activity2.csv", "at,kind,detail\n2026-02-04T00:00:00Z,view,Lesson 2\n")
        self.put("refund-policy.md", "Refunds within 2 days.\nWe ship in 5 days.")
        self.put("terms.txt", "You get your money back within 30 days")
        self.put("communication.txt", "card 4111 1111 1111 1111")
        self.put("video.mov", "x")
        b = dispute.build(self.case, DAY)
        self.assertTrue(b["ready"])
        self.assertEqual(dict(b["counts"]), dict(view=2, download=1))
        text = dispute.report(b)
        self.assertLess(text.index("2026-02-02 09:00:00 | download"), text.index("2026-02-03 08:00:00 | view | Lesson 1 \\| intro"))
        for want in ("2 days (refund-policy.md line 1", "30 days (terms.txt line 1", "accepted the terms", "communication.txt line 1 holds a payment card", "video.mov", "Nothing was submitted"):
            self.assertIn(want, text)
        self.assertNotIn("5 days (", text)
        target = dispute.write(b, self.dir/"out")
        self.assertEqual((target/"access_activity_log.csv").read_text().split("\n")[1], "2026-02-02T09:00:00Z,download,book.pdf")
        with self.assertRaisesRegex(ValueError, "exists already"):
            dispute.write(b, self.dir/"out")

    def test_times_without_a_zone_and_late_or_heavy_cases(self):
        self.put("activity.csv", "at,kind,detail\n2026-02-03 09:00,view,x\n")
        with self.assertRaisesRegex(ValueError, "line 2.*no time zone"):
            dispute.build(self.case, DAY)
        self.put("activity.csv", "at,kind,detail\n2026-01-03T09:00:00Z,view,x\n")
        (self.case/"receipt.pdf").write_bytes(b"0"*4_600_000)
        asks = " ".join(dispute.build(self.case, dt.date(2026, 4, 1))["asks"])
        for want in ("deadline was 2026-03-10", "4.6 MB together", "before the payment"):
            self.assertIn(want, asks)


class CommandTests(support.TempCase):
    def test_a_draft_from_start_to_posted(self):
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.dir)

        def run(*args):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = cli.main(list(args))
            return code or 0, out.getvalue()
        self.assertEqual(run("posts", "add", "teach", "App", "x", "How we count stock", "--day", "2026-03-02")[0], 0)
        self.assertIn("How we count stock", run("posts", "list")[1])
        self.assertEqual(run("posts", "add", "teach", "App", "x", "key AKIA"+"ABCDEFGHIJKLMNOP")[0], 1)
        self.assertEqual(run("posts", "posted", "1", "2026-03-02")[0], 0)
        self.assertEqual(posts.load()[0]["state"], "posted")
        self.assertIn("teach", run("posts", "plan")[1])
        self.assertEqual(run("posts", "drop", "9")[0], 1)
        self.assertEqual(run("posts", "drop", "1")[0], 0)
        self.assertEqual(posts.load(), [])


if __name__ == "__main__":
    unittest.main()
