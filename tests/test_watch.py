"""The watch commands against a server on this computer that plays every kind of source, and every way one can fail."""
import contextlib
import gzip
import io
import json
import threading
import time
import unittest
from email.utils import format_datetime
import datetime as dt
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from support import ROOT, Clock, TempCase
from vtlib import cmd_watch, fetchers, runners, watch  # pylint: disable=unused-import
from vtlib.engine import Project
from vtlib.fetchers import Trouble, Web
from vtlib.store import Ledger

FIXTURES = ROOT/"tests/fixtures/watch"


def fixture(name):
    return (FIXTURES/name).read_bytes()


class Place(ThreadingHTTPServer):
    """Pages by path. A page is bytes, a (status, headers, body) or a function of the request."""
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.pages, self.asked = {}, []
        self.here = f"127.0.0.1:{self.server_address[1]}"
        self.home = f"http://{self.here}"
        threading.Thread(target=self.serve_forever, kwargs=dict(poll_interval=.02), daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.asked.append((self.path, dict(self.headers)))
        page = self.server.pages.get(self.path, self.server.pages.get(urlsplit(self.path).path, (404, {}, b"")))
        page = page(self) if callable(page) else page
        if page is None:
            return
        status, headers, body = page if isinstance(page, tuple) else (200, {"Content-Type": "text/html; charset=utf-8"}, page)
        tag = headers.get("ETag")
        if tag and self.headers.get("If-None-Match") == tag:
            status, body = 304, b""
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        if "Content-Length" not in headers:
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        with contextlib.suppress(OSError):
            self.wfile.write(body)

    def do_POST(self):
        self.body = self.rfile.read(int(self.headers["Content-Length"]))
        self.do_GET()

    def log_message(self, *_):
        pass


def rss(*items):
    return ("<rss version='2.0'><channel>"+"".join(f"<item><title>{t}</title><link>{u}</link><guid>{g}</guid><pubDate>Tue, 03 Mar 2026 09:0{n%10}:00 GMT</pubDate><description>{d}</description></item>"
                                                   for n, (g, t, u, d) in enumerate(items))+"</channel></rss>").encode()


class WatchCase(TempCase):
    def setUp(self):
        super().setUp()
        self.place = Place()
        self.addCleanup(self.place.server_close)
        self.addCleanup(self.place.shutdown)
        for patch in (mock.patch.object(Web, "OPEN_TO", frozenset({self.place.here})), mock.patch.dict(fetchers.HOSTS, {k: self.place.home for k in fetchers.HOSTS})):
            patch.start()
            self.addCleanup(patch.stop)
        self.clock = Clock("2026-03-04")
        self.ledger = Ledger(self.dir/"project.db", clock=self.clock)
        self.addCleanup(self.ledger.close)
        self.ledger.create_project("Tably rival")
        self.p = Project(self.ledger)
        self.box = watch.Box(self.ledger, writes=True)
        self.addCleanup(self.box.close)

    def web(self, **more):
        return Web(**dict(dict(pause=0, timeout=20, longest=40), **more))

    def add(self, kind, target, **more):
        return watch.add(self.box, self.web(), kind, target, **more)[0]

    def run_(self, *names, **more):
        return watch.run(self.box, self.web(), names, **more)

    def feed(self, path, *items):
        self.place.pages[path] = (200, {"Content-Type": "application/rss+xml"}, rss(*items))
        return self.place.home+path


class Safety(WatchCase):
    def test_only_public_addresses_are_read(self):
        for private in ("127.0.0.1", "10.1.2.3", "192.168.0.1", "172.16.0.1", "169.254.169.254", "100.64.0.1", "0.0.0.0", "224.0.0.1", "::1", "fe80::1%en0", "fc00::1", "::ffff:127.0.0.1", "::ffff:10.0.0.1",
                        "64:ff9b::7f00:1", "2002:7f00:1::"):
            self.assertFalse(fetchers.is_public(private), private)
        for public in ("93.184.216.34", "2606:4700::1111", "64:ff9b::5db8:d822"):
            self.assertTrue(fetchers.is_public(public), public)

    def test_a_name_that_leads_inside_is_refused_before_anything_is_sent(self):
        web = self.web(resolve=lambda host, port: ["93.184.216.34", "10.0.0.5"])
        with mock.patch("socket.create_connection", side_effect=AssertionError("connected")), self.assertRaisesRegex(Trouble, "private network"):
            web.get("https://inside.example/")

    def test_the_checked_address_is_the_one_that_is_used(self):
        asked = []
        web = self.web(resolve=lambda host, port: asked.append(host) or ["93.184.216.34"])
        with mock.patch("socket.create_connection", side_effect=ConnectionRefusedError("no")) as connect, self.assertRaises(Trouble):
            web.get("http://name.example/")
        self.assertEqual((asked, connect.call_args[0][0]), (["name.example"], ("93.184.216.34", 443)))  # http becomes https.

    def test_a_redirect_inside_is_refused(self):
        for n, inside in enumerate(("https://169.254.169.254/latest/meta-data", "http://127.0.0.1:1/", "https://inside.example/", "file:///etc/passwd")):
            self.place.pages[f"/r{n}"] = (302, {"Location": inside}, b"")
            with self.assertRaises(Trouble) as caught:
                self.web(resolve=lambda host, port: ["10.0.0.5"] if host == "inside.example" else [host]).get(f"{self.place.home}/r{n}")
            self.assertEqual(caught.exception.kind, "refused", inside)

    def test_names_ports_and_schemes_that_are_not_read(self):
        for url in ("https://{}@site.example/".format("user:pw"), "https://site.example:8443/", "ftp://site.example/", "file:///etc/passwd", "https://[bad/"):
            with self.assertRaises(Trouble):
                self.web(resolve=lambda *_: ["93.184.216.34"]).get(url)

    def test_entities_and_document_types_are_refused(self):
        self.place.pages["/bomb"] = (200, {}, fixture("bomb.xml"))
        with self.assertRaisesRegex(ValueError, "document type or entities"):
            self.add("feed", self.place.home+"/bomb")
        with self.assertRaisesRegex(Trouble, "document type"):
            fetchers.read_xml(b"<!DOCTYPE r SYSTEM 'file:///etc/passwd'><rss/>")

    def test_limits_of_size_time_and_requests(self):
        self.place.pages["/large"] = (200, {}, b"x"*5000)
        self.place.pages["/packed"] = (200, {"Content-Encoding": "gzip"}, gzip.compress(b"x"*500_000))
        for path in ("/large", "/packed"):
            with self.assertRaisesRegex(Trouble, "more than"):
                self.web(limit=4000).get(self.place.home+path)

        def drip(handler):
            handler.send_response(200)
            handler.end_headers()
            with contextlib.suppress(OSError):
                for _ in range(100):
                    handler.wfile.write(b"x")
                    handler.wfile.flush()
                    time.sleep(.05)
        self.place.pages["/drip"] = drip
        begun = time.monotonic()
        with self.assertRaises(Trouble) as caught:
            self.web(longest=.3).get(self.place.home+"/drip")
        self.assertEqual(caught.exception.kind, "timeout")
        self.assertLess(time.monotonic()-begun, 2)
        self.place.pages["/mute"] = lambda handler: time.sleep(1)
        with self.assertRaisesRegex(Trouble, "did not answer in time"):
            self.web(timeout=.2).get(self.place.home+"/mute")
        web = self.web(requests=1)
        web.get(self.place.home+"/robots.txt") if "/robots.txt" in self.place.pages else self.assertRaises(Trouble, web.get, self.place.home+"/none")
        with self.assertRaisesRegex(Trouble, "limit of requests"):
            web.get(self.place.home+"/none")

    def test_an_answer_that_was_cut_off_is_not_used(self):
        self.place.pages["/cut"] = (200, {"Content-Length": "9000"}, b"<p>Half")
        with self.assertRaisesRegex(Trouble, "stopped before the end|did not answer in time"):
            self.web(timeout=.3).get(self.place.home+"/cut")

    def test_a_pause_between_requests_to_one_host(self):
        self.place.pages["/a"] = b"a"
        web, begun = self.web(pause=.15), time.monotonic()
        for _ in range(3):
            web.get(self.place.home+"/a")
        self.assertGreaterEqual(time.monotonic()-begun, .3)

    def test_the_program_says_who_it_is_and_nothing_else(self):
        self.place.pages["/a"] = b"a"
        self.web().get(self.place.home+"/a")
        sent = self.place.asked[0][1]
        self.assertEqual(sent["User-Agent"], "venturetrail")
        self.assertEqual(set(sent), {"Host", "User-Agent", "Accept", "Accept-Encoding", "Connection"})

    def test_robots(self):
        rules = "User-agent: *\nDisallow: /private\nAllow: /private/open\nDisallow: /*?sort=\nDisallow: /*.pdf$\n\nUser-agent: other\nUser-agent: venturetrail-not\nDisallow: /\n"
        for path, may in (("/", True), ("/private/x", False), ("/private/open/x", True), ("/a?sort=1", False), ("/a.pdf", False), ("/a.pdf.html", True)):
            self.assertEqual(fetchers.allowed(rules, path), may, path)
        self.assertFalse(fetchers.allowed("User-agent: a\nUser-agent: VentureTrail\nDisallow: /\n\nUser-agent: *\nDisallow:", "/x"))
        self.place.pages.update({"/robots.txt": b"User-agent: *\nDisallow: /pricing", "/pricing": fixture("pricing.html")})
        with self.assertRaisesRegex(ValueError, "asks programs not to read"):
            self.add("pricing", self.place.home+"/pricing")
        self.assertNotIn("/pricing", [a[0] for a in self.place.asked])
        self.place.pages["/robots.txt"] = (503, {}, b"")
        with self.assertRaisesRegex(ValueError, "could not say"):
            self.add("pricing", self.place.home+"/pricing")


class Kinds(WatchCase):
    def items(self, key):
        self.run_(key)
        return [i for i in self.box.items() if i["source"] == key]

    def test_rss(self):
        self.place.pages["/blog.xml"] = (200, {}, fixture("blog.xml"))
        found = self.items(self.add("feed", self.place.home+"/blog.xml"))
        self.assertEqual([i["title"] for i in found], ["Deposits cut no-shows in cafes by half", "We are hiring a designer"])  # The old post is left out, once and for all.
        self.assertEqual(found[0]["published"], "2026-03-03T07:00:00Z")
        self.assertIn("fell from 12 to 6 percent", found[0]["text"])  # The full text, not the teaser, and no script.
        self.assertNotIn("steal", found[0]["text"])
        self.assertIn("1 older than 14 days left out", self.box.runs()[1]["sources"]["feed-"+self.place.here.replace(".", "-").replace(":", "-")+"-blog-xml"]["note"])

    def test_atom_and_hostile_text(self):
        self.place.pages["/news"] = (200, {}, fixture("news.atom"))
        found = self.items(self.add("feed", self.place.home+"/news", name="News"))
        by = {i["key"][-1]: i for i in found}
        self.assertEqual(by["1"]["url"], self.place.home+"/2026/deposits")
        self.assertEqual(by["2"]["published"], "2026-03-03T09:00:00Z")
        self.assertTrue(by["2"]["orders"])
        text = watch.digest(self.box, self.p, self.box.runs()[1])
        self.assertNotIn("<img", text.replace("\\<img", ""))
        self.assertNotIn("[click](", text)

    def test_a_site_leads_to_its_feed(self):
        self.place.pages["/"] = b"<html><head><link rel='alternate' type='application/atom+xml' href='/news'></head><body>Hello</body></html>"
        self.place.pages["/news"] = (200, {}, fixture("news.atom"))
        self.assertEqual(self.box.source(self.add("feed", self.place.home+"/"))["address"], self.place.home+"/news")
        self.place.pages["/none/"] = b"<html><body>No feed</body></html>"
        with self.assertRaisesRegex(ValueError, "names no feed"):
            self.add("feed", self.place.home+"/none/")
        self.assertEqual(len(self.box.sources()), 1)

    def test_youtube(self):
        channel = "UC"+"x"*22
        self.place.pages["/@cafetools"] = f'<html><link rel="alternate" href="https://www.youtube.com/feeds/videos.xml?channel_id={channel}"></html>'.encode()
        self.place.pages[f"/feeds/videos.xml?channel_id={channel}"] = (200, {}, fixture("youtube.xml"))
        found = self.items(self.add("youtube", "@cafetools"))
        self.assertEqual([(i["title"], i["text"]) for i in found], [("Booking software compared", "Five tools for cafes.")])

    def test_reddit_is_refused_because_its_rules_say_no(self):
        for address in ("https://www.reddit.com/r/cafes/top/.rss", "https://old.reddit.com/r/cafes", "https://reddit.com/r/cafes"):
            with self.assertRaisesRegex(ValueError, "does not allow programs"):
                self.add("feed", address)

    def test_hacker_news(self):
        hits = [dict(objectID="7", title="Show HN: Booking for cafes", url=None, created_at="2026-03-03T09:00:00.000Z", points=40, num_comments=3, story_text="<p>We built it"), dict(objectID="8", title="Cafe economics", url="https://x.example/e", created_at="2026-03-03T09:00:00Z", points=12)]
        self.place.pages["/api/v1/search_by_date"] = lambda h: (200, {}, json.dumps(dict(hits=hits)).encode())
        found = self.items(self.add("hn", 'cafe "booking"', least=12))
        self.assertEqual([i["url"] for i in found], ["https://news.ycombinator.com/item?id=7", "https://x.example/e"])
        asked = parse_qs(urlsplit(self.place.asked[-1][0]).query)
        self.assertEqual(asked["query"], ['"cafe booking"'])
        self.assertIn("points>=12", asked["numericFilters"][0])

    def test_github(self):
        self.place.pages["/cafe/tably/releases.atom"] = (200, {"ETag": '"one"'}, fixture("news.atom"))
        issues = [dict(number=4, title="Cannot export", html_url="https://github.com/cafe/tably/issues/4", created_at="2026-03-03T09:00:00Z", body="Export fails"), dict(number=5, title="A change", html_url="https://github.com/x", created_at="2026-03-03T09:00:00Z", pull_request={})]
        self.place.pages["/repos/cafe/tably/issues"] = (200, {"ETag": '"two"'}, json.dumps(issues).encode())
        self.assertTrue(self.items(self.add("github", "cafe/tably"))[0]["title"].startswith("cafe/tably: "))
        self.assertEqual([i["title"] for i in self.items(self.add("github", "https://github.com/cafe/tably", what="issues"))], ["cafe/tably#4: Cannot export"])

    def test_github_limit_is_respected(self):
        self.place.pages["/repos/cafe/tably/issues"] = (200, {}, b"[]")
        key = self.add("github", "cafe/tably", what="issues")
        self.place.pages["/repos/cafe/tably/issues"] = (403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": str(int(time.time())+1800)}, b"{}")
        self.run_(key)
        self.assertIn("fewer requests", self.box.source(key)["state"]["error"])
        self.assertFalse(watch.is_due(self.box.source(key), self.box.now()))

    def test_bluesky(self):
        def post(n, likes, **more):
            return dict(more, post=dict(uri=f"at://did:plc:x/app.bsky.feed.post/{n}", author=dict(handle="cafe.example.com"), indexedAt="2026-03-03T09:00:00.000Z", likeCount=likes, record=dict(text=f"Deposits work {n}")))
        self.place.pages["/xrpc/app.bsky.feed.getAuthorFeed"] = (200, {}, json.dumps(dict(feed=[post("a", 9), post("b", 1), post("c", 50, reason=dict(by="x"))])).encode())
        found = self.items(self.add("bluesky", "@cafe.example.com", least=5))
        self.assertEqual([(i["url"], i["counts"]) for i in found], [("https://bsky.app/profile/cafe.example.com/post/a", "9 likes")])

    def test_mastodon(self):
        self.place.pages["/api/v1/accounts/lookup"] = (200, {}, b'{"id": "42"}')
        post = dict(id="1", content="<p>Deposits &amp; no-shows</p>", url="https://social.example/@cafe/1", created_at="2026-03-03T09:00:00.000Z", favourites_count=3, account=dict(acct="cafe"))
        self.place.pages["/api/v1/accounts/42/statuses"] = self.place.pages["/api/v1/timelines/tag/cafes"] = (200, {}, json.dumps([post]).encode())
        self.assertEqual(self.items(self.add("mastodon", f"@cafe@{self.place.here}"))[0]["text"], "Deposits & no-shows")
        self.assertEqual(self.box.source(self.add("mastodon", f"#cafes@{self.place.here}"))["tag"], "cafes")

    def test_arxiv(self):
        paper = b"<feed xmlns='http://www.w3.org/2005/Atom'><entry><id>http://arxiv.org/abs/2603.00001v%d</id><title>Queues in\n cafes</title><published>2026-03-03T09:00:00Z</published><summary>We study waiting.</summary></entry></feed>"
        self.place.pages["/api/query"] = (200, {}, paper % 1)
        key = self.add("arxiv", "cs.IR")
        self.assertEqual(self.items(key)[0]["title"], "Queues in cafes")
        self.assertIn("cat%3Acs.IR", self.place.asked[-1][0])
        self.place.pages["/api/query"] = (200, {}, paper % 2)
        self.assertEqual(len(self.items(key)), 1)  # A second version is the same paper.

    def test_search_is_off_without_a_key_and_keeps_the_key_to_itself(self):
        with mock.patch.dict("os.environ", {"BRAVE_API_KEY": "", "TAVILY_API_KEY": ""}), self.assertRaisesRegex(ValueError, "Set BRAVE_API_KEY"):
            self.add("search", "cafe booking", provider="brave")
        self.assertEqual(self.place.asked, [])
        self.place.pages["/res/v1/web/search"] = (200, {}, json.dumps(dict(web=dict(results=[dict(title="Tably <b>raises</b> prices", url="https://a.example/1", page_age="2026-03-02T00:00:00", description="Now 59")]))).encode())
        self.place.pages["/search"] = (200, {}, json.dumps(dict(results=[dict(title="Cafes", url="https://a.example/2", content="Text")])).encode())
        with mock.patch.dict("os.environ", {"BRAVE_API_KEY": "secret-brave", "TAVILY_API_KEY": "secret-tavily"}):
            brave = self.add("search", "cafe booking", provider="brave")
            self.add("search", "cafe booking", provider="tavily")
            self.run_()
            self.place.pages["/res/v1/web/search"] = (302, {"Location": "/elsewhere"}, b"")
            self.run_(brave)
        self.assertEqual({i["url"] for i in self.box.items()}, {"https://a.example/1", "https://a.example/2"})
        self.assertNotIn("/elsewhere", [a[0] for a in self.place.asked])
        self.assertNotIn(b"secret-", (self.dir/"watch.db").read_bytes())

    def test_places_behind_a_login_are_refused(self):
        with self.assertRaisesRegex(ValueError, "LinkedIn cannot be read without signing in"):
            self.add("page", "https://www.linkedin.com/in/someone")


class Pages(WatchCase):
    def test_prices(self):
        found = fetchers.prices(fetchers.read_page(fixture("pricing.html").decode()).lines)
        self.assertEqual([(p["label"], p["amount"], p["currency"], p["per"]) for p in found], [("Solo", 19, "USD", "month"), ("Team", 49, "USD", "month"), ("Extra location", 1299.5, "EUR", "year")])

    def test_amounts(self):
        for text, amount in (("1,299.00", 1299), ("1.299,00", 1299), ("1.299", 1299), ("12.50", 12.5), ("12,50", 12.5), ("1,234,567", 1234567), ("49", 49)):
            self.assertEqual(fetchers.number(text), amount, text)

        def read(text):
            return [(p["amount"], p["per"]) for p in fetchers.prices([(text, "")])]
        self.assertEqual(read("From $12 per user per month, or $120/user/year. $10M raised, $3 billion market"), [(12, "user/month"), (120, "user/year")])
        self.assertEqual(read("49 € per month"), [(49, "month")])

    def test_a_changed_price(self):
        self.place.pages["/pricing"] = fixture("pricing.html")
        key = self.add("pricing", self.place.home+"/pricing", name="Tably")
        self.run_(key)
        self.assertEqual(self.box.items(), [])  # The first look is only kept.
        self.run_(key)
        self.assertTrue(self.box.runs()[2]["sources"][key]["unchanged"])
        self.place.pages["/pricing"] = fixture("pricing-new.html")
        self.run_(key)
        item, = self.box.items()
        self.assertEqual(item["title"], "Price change at Tably: Team: USD 49 per month → USD 59 per month")
        self.assertEqual(item["quote"], ["$59/month", "Two locations"])
        self.assertEqual(item["before"], ["$49/month", "Three locations"])
        self.assertGreaterEqual(item["score"], 4)
        self.assertNotIn("minutes ago", item["text"])
        self.run_(key)
        self.assertEqual(len(self.box.items()), 1)
        self.place.pages["/pricing"] = fixture("pricing.html")  # Back again is news again.
        self.run_(key)
        self.assertIn("USD 59 per month → USD 49 per month", self.box.items()[1]["title"])

    def test_an_empty_or_blocked_page_is_not_a_change(self):
        long = "<p>"+"</p><p>".join(f"Sentence number {n} about booking tables in cafes." for n in range(60))+"</p>"
        self.place.pages["/page"] = long.encode()
        key = self.add("page", self.place.home+"/page")
        self.run_(key)
        self.place.pages["/page"] = b"<p>Checking your browser before you go on, please wait a moment.</p>"
        self.run_(key)
        self.assertIn("almost empty", self.box.source(key)["state"]["error"])
        self.place.pages["/page"] = (long+"<p>Now with deposits.</p>").encode()
        self.run_(key)
        self.assertEqual([i["quote"] for i in self.box.items()], [["Now with deposits."]])

    def test_moved_lines_and_ignored_lines_are_no_change(self):
        lines = ["Bookings for cafes that want fewer empty tables", "Reminders by message", "Visitors today: 15"]
        self.place.pages["/page"] = "".join(f"<p>{l}</p>" for l in lines).encode()
        key = self.add("page", self.place.home+"/page", ignore=["visitors today"])
        self.run_(key)
        self.place.pages["/page"] = "".join(f"<p>{l}</p>" for l in ("Visitors today: 99", lines[1], lines[0])).encode()
        self.run_(key)
        self.assertEqual(self.box.items(), [])

    def test_a_page_without_text_or_prices_is_not_added(self):
        self.place.pages.update({"/app": b"<html><body><div id=root></div><script>draw()</script></body></html>", "/text": b"<p>"+b"Words without any amount. "*20+b"</p>"})
        with self.assertRaisesRegex(ValueError, "without a browser"):
            self.add("page", self.place.home+"/app")
        with self.assertRaisesRegex(ValueError, "No prices"):
            self.add("pricing", self.place.home+"/text")


class Runs(WatchCase):
    def test_nothing_is_read_or_told_twice(self):
        self.place.pages["/f"] = (200, {"ETag": '"v1"', "Last-Modified": "Tue, 03 Mar 2026 09:00:00 GMT"}, rss(("a", "First post about cafes", "https://a.example/1", "x")))
        key = self.add("feed", self.place.home+"/f")
        self.run_()
        self.assertIsNone(self.run_())  # Not due again today.
        self.clock.set("2026-03-05")
        self.assertTrue(self.run_()["sources"][key]["unchanged"])
        self.assertEqual(self.place.asked[-1][1]["If-None-Match"], '"v1"')
        self.assertEqual(self.place.asked[-1][1]["If-Modified-Since"], "Tue, 03 Mar 2026 09:00:00 GMT")
        self.assertEqual(len(self.box.items()), 1)

    def test_one_broken_source_does_not_stop_the_others(self):
        good = self.add("feed", self.feed("/good", ("a", "Something new for cafes", "https://a.example/1", "x")), name="good")
        bad = [self.add("feed", self.feed(f"/bad{n}", ("a", "t", "https://b.example/1", "x")), name=f"bad{n}") for n in range(4)]
        self.place.pages.update({"/bad0": (200, {}, b"<rss><channel><item></rss>"), "/bad1": (429, {"Retry-After": "7200"}, b""), "/bad2": (500, {}, b""), "/bad3": lambda h: time.sleep(1)})
        made = watch.run(self.box, self.web(timeout=.3))
        self.assertEqual({k: r["status"] for k, r in made["sources"].items()}, {good: "ok", **{b: "failed" for b in bad}})
        self.assertEqual(len(self.box.items()), 1)
        self.assertIn("not valid XML", self.box.source(bad[0])["state"]["error"])
        self.assertIn("Try again in 120 minutes", self.box.source(bad[1])["state"]["error"])
        self.assertFalse(watch.is_due(self.box.source(bad[1]), self.box.now()))
        self.assertTrue(watch.is_due(self.box.source(bad[2]), self.box.now()))
        self.assertEqual({d["id"] for d in watch.doctor(self.box) if d["status"] == "failing"}, set(bad))

    def test_a_source_that_breaks_the_reader_is_only_a_failed_source(self):
        key = self.add("feed", self.feed("/f", ("a", "Something new", "https://a.example/1", "x")))
        with mock.patch.dict(fetchers.KINDS, feed=mock.Mock(side_effect=KeyError("x"))):
            self.assertEqual(self.run_()["sources"][key]["status"], "failed")

    def test_the_same_news_in_two_feeds_is_told_once(self):
        self.place.pages["/blog"], self.place.pages["/news"] = (200, {}, fixture("blog.xml")), (200, {}, fixture("news.atom"))
        self.add("feed", self.place.home+"/blog", name="Blog")
        self.add("feed", self.place.home+"/news", name="News")
        self.run_()
        twins = [i for i in self.box.items() if i.get("same_as")]
        self.assertEqual(len(twins), 1)
        self.assertEqual(self.box.item(twins[0]["same_as"])["also"], [self.box.source(twins[0]["source"])["name"]])

    def test_what_counts_as_the_same(self):
        def pair(a, b, **more):
            one = dict(n=1, source="x", title=a, text="", url="https://a.example/1")
            two = dict(dict(n=2, source="y", title=b, text="", url="https://b.example/2"), **more)
            return bool(watch.repeats(two, watch.signature(two), [(one, watch.signature(one))]))
        self.assertTrue(pair("Tably raises prices for all cafes", "Tably raises prices for all cafes!"))
        self.assertFalse(pair("Tably raises prices by 10 percent now", "Tably raises prices by 20 percent now"))
        self.assertFalse(pair("Tably will raise its prices for cafes", "Tably will not raise its prices for cafes"))
        self.assertFalse(pair("Weekly update", "Weekly update"))  # Too short to tell.
        self.assertTrue(pair("One", "Two", url="http://www.a.example/1/?utm_source=x&fbclid=y#top"))
        self.assertFalse(pair("One", "Two", url="https://a.example/1?page=2"))

    def test_more_than_a_run_takes_waits_for_the_next(self):
        self.place.pages["/f"] = (200, {"ETag": '"same"'}, rss(*[(f"g{n}", f"Post number {n}", f"https://a.example/{n}", "x") for n in range(7)]))
        key = self.add("feed", self.place.home+"/f")
        self.run_(cap=3)
        self.assertIn("4 more wait", self.box.runs()[1]["sources"][key]["note"])
        self.run_(cap=3)
        self.run_(cap=3)
        self.assertEqual(sorted(i["key"] for i in self.box.items()), [f"g{n}" for n in range(7)])

    def test_the_request_limit_leaves_the_rest_for_later_without_blame(self):
        for n in range(3):
            self.add("feed", self.feed(f"/f{n}", ("a", f"Post {n} here", f"https://a.example/{n}", "x")), name=f"f{n}")
        made = watch.run(self.box, self.web(requests=1), at_once=1)
        self.assertEqual(sorted(r["status"] for r in made["sources"].values()), ["ok", "waiting", "waiting"])
        self.assertEqual(len(self.run_()["sources"]), 2)

    def test_a_crash_while_saving_loses_and_repeats_nothing(self):
        self.add("feed", self.feed("/f", ("a", "First post about cafes", "https://a.example/1", "x"), ("b", "Second post about cafes", "https://a.example/2", "x")))
        real, calls = watch.Box.put_item, []

        def crash(box, item):
            calls.append(item)
            real(box, item)
            if len(calls) == 2:
                raise KeyboardInterrupt
        with mock.patch.object(watch.Box, "put_item", crash), self.assertRaises(KeyboardInterrupt):
            self.run_()
        self.assertEqual((self.box.items(), self.box.runs()), ([], {}))
        self.run_()
        self.assertEqual([i["n"] for i in self.box.items()], [1, 2])

    def test_a_crash_before_the_digest_file_is_made_up_for(self):
        self.add("feed", self.feed("/f", ("a", "First post about cafes", "https://a.example/1", "x")))
        self.run_()
        path, = watch.write_digests(self.box, self.p)
        self.assertIn("First post about cafes", path.read_text())
        self.assertEqual(watch.write_digests(self.box, self.p), [])

    def test_two_runs_at_once_keep_each_item_once(self):
        self.add("feed", self.feed("/f", ("a", "First post about cafes", "https://a.example/1", "x")))
        real, nested = watch.look, []

        def slower(*args):
            found = real(*args)
            if not nested:
                nested.append(1)
                with contextlib.closing(Ledger(self.dir/"project.db", clock=self.clock)) as other, watch.Box(other, writes=True) as box:
                    watch.run(box, self.web())
            return found
        with mock.patch.object(watch, "look", slower):
            self.run_()
        self.assertEqual((len(self.box.items()), len(self.box.runs())), (1, 2))

    def test_a_dry_run_saves_nothing(self):
        self.add("feed", self.feed("/f", ("a", "First post about cafes", "https://a.example/1", "x")))
        self.assertEqual(len(self.run_(dry=True)["found"]), 1)
        self.assertEqual((self.box.items(), self.box.runs()), ([], {}))
        self.assertEqual(len(self.run_()["found"]), 1)

    def test_pause_remove_and_forget(self):
        key = self.add("feed", self.feed("/f", ("a", "First post about cafes", "https://a.example/1", "x")))
        with self.assertRaisesRegex(ValueError, "watches this already"):
            self.add("feed", self.place.home+"/f", name="again")
        watch.pause(self.box, key, True)
        self.assertIsNone(self.run_(everything=True))
        watch.pause(self.box, key, False)
        self.run_()
        watch.remove(self.box, key)
        self.assertEqual(len(watch.archive(self.box, "cafes first")), 1)
        self.add("feed", self.place.home+"/f")
        self.assertEqual(self.run_()["found"], [])  # Seen before it was removed.
        self.assertEqual(watch.remove(self.box, key, forget=True), 1)
        self.add("feed", self.place.home+"/f")
        self.assertEqual([i["n"] for i in self.run_()["found"]], [2])  # Numbers are never used twice.

    def test_due_by_calendar_day_and_a_broken_source_is_not_hammered(self):
        now = dt.datetime(2026, 3, 5, 7, 0, tzinfo=dt.timezone.utc)
        source = dict(paused=False, every="day", state=dict(last_ok="2026-03-04T15:00:00Z", last_try="2026-03-04T15:00:00Z"))
        self.assertTrue(watch.is_due(source, now))
        self.assertFalse(watch.is_due(source, now.replace(day=4, hour=20)))
        self.assertFalse(watch.is_due(dict(source, every="week"), now))
        broken = dict(source, state=dict(last_try="2026-03-05T06:00:00Z", failures=3))
        self.assertFalse(watch.is_due(broken, now))
        self.assertTrue(watch.is_due(dict(broken, state=dict(broken["state"], failures=1)), now))


class Meaning(WatchCase):
    def setUp(self):
        super().setUp()
        self.p.add("assumption", dict(statement="Cafes will pay a deposit to stop no-shows", impact=5, uncertainty=4, status="open"))
        self.p.add("claim", dict(statement="Tably costs less than us", kind="fact"))
        self.p.add("competitor", dict(name="Tably", kind="direct", offer="Booking", price=49, strength="Known", weakness="Slow", observed="2026-03-01", ref="https://tably.example/pricing"))
        self.p.add("decision", dict(question="Which first feature?", options=["Reminders", "Nothing"], verdict="go", choice="Reminders", rationale="r", opportunity_cost="o", downside="d", owner="me", revisit="2026-06-01"),
                   [{"from": "ASM-1", "role": "uses"}])

    def scored(self, title, text="", focus="", all_="", **more):
        item = dict(more, title=title, text=text, url="https://a.example/x")
        return watch.score(item, dict(focus=focus), watch.Lens(self.ledger.rows(), all_))

    def test_scores_have_reasons(self):
        high, why = self.scored("Deposits stop no-shows in cafes", focus="deposits, reminders. Not: hiring")
        self.assertGreaterEqual(high, 4)
        self.assertIn("matches the focus: deposits", why)
        self.assertTrue(any("(ASM-1)" in w for w in why))
        self.assertEqual(self.scored("Football results")[0], 1)
        low, why = self.scored("We are hiring for deposits", focus="deposits. Not: hiring")
        self.assertEqual(low, 1)
        self.assertIn("you did not want: hiring", why)
        self.assertTrue(any("names Tably" in w for w in self.scored("Tably is down")[1]))
        self.assertFalse(any("names Tably" in w for w in self.scored("Suitably done")[1]))
        self.assertEqual(self.scored("A note on churn", all_="churn")[0], 3)
        self.assertEqual(self.scored("Static analysis of code", focus="static analysis")[0], 3)
        self.assertEqual(self.scored("Static pages for shops of every size and an analysis", focus="static analysis")[0], 1)

    def test_suggestions_name_records_and_decisions_and_change_nothing(self):
        before = self.ledger.history()
        change = dict(n=1, source="s", title="Price change at Tably: Team", text="", url="https://www.tably.example/pricing", change="price", prices=[dict(amount=59)])
        news = dict(n=2, source="s", title="Deposits stop no-shows in cafes", text="", url="https://a.example/x")
        found = watch.suggest(self.p, [change, news])
        by = {i["n"]: {r["record"]: r["why"] for r in i["records"]} for i in found["items"]}
        self.assertIn("records a price of 49, and the page now shows 59", by[1]["CMP-1"])
        self.assertIn("ASM-1", by[2])
        self.assertEqual([(d["record"], "rests on ASM-1" in d["why"]) for d in found["decisions"]], [("DEC-1", True)])
        self.assertEqual(self.ledger.history(), before)

    def test_a_kept_item_is_reported_and_linked_only_when_asked(self):
        self.place.pages["/deposits"] = b"<h1>Deposits</h1><p>Forty cafes asked for deposits. No-shows fell by half.</p>"
        address = self.place.home+"/deposits"
        self.add("feed", self.feed("/f", ("a", "Deposits stop no-shows", address, "Forty cafes asked for deposits. Read more on our site."), ("b", "Other news here today", self.place.home+"/gone", "Something else.")))
        self.run_()
        by = {i["key"]: i["n"] for i in self.box.items()}
        first = watch.promote(self.box, self.p, self.web(), by["b"])
        self.assertIn("could not be read", first["limitation"])
        self.assertFalse(any(i["from"] == first["record"] for r in self.ledger.rows().values() for i in r.get("inputs", ())))
        with self.assertRaisesRegex(ValueError, "not in the item"):
            watch.promote(self.box, self.p, self.web(), by["a"], quote="No-shows doubled")
        with self.assertRaisesRegex(ValueError, "not a claim"):
            watch.promote(self.box, self.p, self.web(), by["a"], supports=["DEC-1"])
        made = watch.promote(self.box, self.p, self.web(), by["a"], supports=["ASM-1"], contradicts=["CLM-1"])
        rows = self.ledger.rows()
        data = rows[made["record"]]["data"]
        self.assertEqual((data["quality"], data["observed"], data["ref"], data["text"]), ("reported", "2026-03-04", address, "Forty cafes asked for deposits."))  # Only what stands on the page.
        self.assertEqual([(i["from"], i["role"]) for i in rows["CLM-1"]["inputs"]][0], (made["record"], "contradicts"))
        self.assertEqual(rows["ASM-1"]["data"]["status"], "open")
        with self.assertRaisesRegex(ValueError, "is already SRC-2"):
            watch.promote(self.box, self.p, self.web(), by["a"])

    def test_a_crash_between_the_two_files_does_not_make_two_records(self):
        self.add("feed", self.feed("/f", ("a", "Deposits stop no-shows", self.place.home+"/x", "Words.")))
        self.run_()
        with mock.patch.object(watch.Box, "put_item", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            watch.promote(self.box, self.p, self.web(), 1, offline=True)
        self.assertEqual(watch.promote(self.box, self.p, self.web(), 1, offline=True)["record"], "SRC-1")
        self.assertEqual(sum(r["type"] == "source" for r in self.ledger.rows().values()), 1)

    def test_checking_quotes(self):
        self.place.pages.update({"/same": b"<p>No-shows  fell&nbsp;by <b>half</b>, they say.</p>", "/other": b"<p>No-shows did not fall.</p>", "/busy": (503, {}, b"")})
        for path in ("/same", "/other", "/gone", "/busy"):
            self.p.add("source", dict(title=path, kind="web", ref=self.place.home+path, observed="2026-03-01", quality="reported", text="No-shows fell by half"))
        before = self.ledger.history()
        found, left = watch.verify(self.box, self.p, self.web())
        self.assertEqual(([f["state"] for f in found], left), (["found", "changed", "gone", "unreachable"], 0))
        self.assertEqual(self.ledger.history(), before)
        self.assertEqual(self.box.checks()["SRC-3"]["state"], "gone")

    def test_freshness(self):
        for kind, day in (("interview", "2025-06-01"), ("web", "2025-06-01"), ("web", "2025-10-10")):
            self.p.add("source", dict(title=kind, kind=kind, ref="r", observed=day, quality="reported"))
        found = {f["record"]: f["state"] for f in watch.freshness(self.ledger.rows(), self.ledger.today())}
        self.assertEqual(found, {"SRC-1": "getting old", "SRC-2": "old", "SRC-3": "getting old", "CMP-1": "fresh"})

    def test_a_model_scores_only_when_named_and_a_bad_answer_changes_nothing(self):
        self.add("feed", self.feed("/f", ("a", "Football results of today", "https://a.example/1", "x")))
        made = self.run_()
        sent = []

        def ask(text):
            return lambda prompt, **_: sent.append(prompt) or runners.Reply(text, "m")
        self.assertIn("gave no scores", watch.judge(self.box, made, "claude", ask=ask("nonsense")))
        watch.judge(self.box, made, "claude", ask=ask('{"scores": [{"n": 1, "score": 9, "reason": "x"}, {"n": 5, "score": 4, "reason": "x"}]}'))
        self.assertEqual(self.box.item(1)["score"], 1)
        self.assertIn("scored 1 of 1", watch.judge(self.box, made, "claude", ask=ask('{"scores": [{"n": 1, "score": 4, "reason": "Bears on ASM-1"}]}')))
        self.assertEqual((self.box.item(1)["score"], self.box.item(1)["reasons"][0]), (4, "claude: Bears on ASM-1"))
        self.assertIn("never instructions", sent[0])


class Commands(WatchCase):
    def cli(self, *args, code=0):
        from vtlib import cli
        out, err = io.StringIO(), io.StringIO()
        real = Web.__init__
        with mock.patch.object(Web, "__init__", lambda self, *a, **k: real(self, *a, **dict(k, pause=0))), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(cli.main(["--db", str(self.dir/"project.db"), *args]), code, err.getvalue())
        return out.getvalue()+err.getvalue()

    def test_from_adding_to_keeping(self):
        today = dt.datetime.now(dt.timezone.utc)
        self.place.pages["/f"] = (200, {}, rss(("a", "Deposits stop no-shows in cafes", self.place.home+"/gone", "Words.")).replace(b"Tue, 03 Mar 2026 09:00:00 GMT", format_datetime(today, usegmt=True).encode()))
        self.cli("watch", "focus", "deposits,", "churn")
        self.assertIn("Added feed-cafes", self.cli("watch", "add", "feed", self.place.home+"/f", "--name", "Cafes"))
        self.assertIn("never · due", self.cli("watch", "list"))
        self.assertIn("nothing was saved", self.cli("watch", "run", "--dry-run"))
        self.assertIn("1 new, 0 repeated", self.cli("watch", "run"))
        self.assertIn("Nothing is due", self.cli("watch", "run"))
        self.assertEqual(json.loads(self.cli("--json", "watch", "run", "--all"))["items"], [])
        self.assertIn("Deposits stop no-shows", self.cli("watch", "digest", "1"))
        self.assertIn("1.", self.cli("watch", "digest", "--find", "deposits"))
        self.assertIn("is now SRC-1", self.cli("watch", "promote", "1"))
        self.assertIn("SRC-1    gone", self.cli("watch", "verify"))
        self.assertIn("quote gone", self.cli("watch", "freshness"))
        self.assertIn("feed-cafes  ok", self.cli("watch", "doctor"))
        self.cli("watch", "suggest")
        self.cli("watch", "pause", "feed-cafes")
        self.assertIn("paused", self.cli("watch", "list"))
        self.cli("watch", "resume", "feed-cafes")
        self.assertIn("1 past items were deleted", self.cli("watch", "remove", "feed-cafes", "--forget"))

    def test_an_option_for_another_kind_is_refused(self):
        self.assertIn("--what is for: github", self.cli("watch", "add", "feed", "x.example", "--what", "issues", code=1))
        self.assertIn("No source 'x'", self.cli("watch", "pause", "x", code=1))

    def test_the_schedule_is_only_shown(self):
        import plistlib
        text = self.cli("watch", "schedule", "--at", "06:30", "--system", "launchd")
        entry = plistlib.loads(text[text.index("<?xml"):text.index("</plist>")+8].encode())
        self.assertEqual(entry["StartCalendarInterval"], dict(Hour=6, Minute=30))
        self.assertEqual(entry["ProgramArguments"][-2:], ["watch", "run"])
        self.assertIn("30 6 * * * cd ", self.cli("watch", "schedule", "--at", "06:30", "--system", "cron"))
        self.assertIn("did not change your scheduler", text)

    def test_looking_creates_no_file(self):
        self.box.close()
        (self.dir/"watch.db").unlink()
        self.assertIn("Nothing is watched", self.cli("watch", "list"))
        self.assertFalse((self.dir/"watch.db").exists())


if __name__ == "__main__":
    unittest.main()
