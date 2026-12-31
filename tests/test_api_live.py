"""What the pages for watched sources, outside services and the care of memory ask for."""
import datetime as dt
from email.utils import format_datetime
from unittest import mock

from test_api import ApiTests as Base
from test_server import ServerCase
from test_watch import Place, rss
from vtlib import connect, fetchers


class LiveApiTests(ServerCase):
    good, bad = Base.good, Base.bad

    def setUp(self):
        super().setUp()
        self.place = Place()
        self.addCleanup(self.place.server_close)
        self.addCleanup(self.place.shutdown)
        self.place.pages["/news"] = (200, {"Content-Type": "application/rss+xml"}, rss(("a", "Booking software raises its price", self.place.home+"/a", "Cafes pay more from March")).replace(b"Tue, 03 Mar 2026 09:00:00 GMT", format_datetime(dt.datetime.now(dt.timezone.utc)).encode()))
        self.place.pages["/a"] = b"<html><body><p>Cafes pay more from March</p></body></html>"
        patch = mock.patch.object(fetchers.Web, "OPEN_TO", frozenset({self.place.here}))
        patch.start()
        self.addCleanup(patch.stop)

    def claim(self, statement, **more):
        return self.good("add", dict(type="claim", data=dict(statement=statement, kind="belief", **more)))["records"][0]

    def test_watch_read_keep_and_link(self):
        self.assertEqual(self.good("watching")["sources"], [])
        claim = self.claim("Cafes accept paying more for booking software")
        made = self.good("watch", dict(what="add", kind="feed", target=self.place.home+"/news", focus="booking software"))
        self.assertEqual(made["newest"], ["Booking software raises its price"])
        self.assertEqual(self.good("watch", dict(what="run", all=True))["new"], 1)
        seen = self.good("watching")
        item = seen["items"][0]
        self.assertEqual((item["title"], item["record"]), ("Booking software raises its price", None))
        self.assertIn("which record", self.bad("watch", dict(what="keep", item=item["n"], side="supports")))
        kept = self.good("watch", dict(what="keep", item=item["n"], side="contradicts", record=claim))
        self.assertEqual(kept["linked"], [claim])
        self.assertEqual(self.good("watching")["items"][0]["record"], kept["record"])

    def test_a_source_that_cannot_be_read_is_not_added(self):
        self.assertIn("Not added", self.bad("watch", dict(what="add", kind="feed", target=self.place.home+"/nothing")))
        self.assertEqual(self.good("watching")["sources"], [])

    def test_the_page_cannot_reach_into_the_own_network(self):
        with mock.patch.object(fetchers.Web, "OPEN_TO", frozenset()):
            self.assertIn("Not added", self.bad("watch", dict(what="add", kind="page", target=self.place.home+"/a")))
        self.assertEqual(self.place.asked, [])

    def test_pause_resume_and_remove(self):
        key = self.good("watch", dict(what="add", kind="feed", target=self.place.home+"/news"))["id"]
        for what, paused in (("pause", True), ("resume", False)):
            self.good("watch", dict(what=what, id=key))
            self.assertIs(self.good("watching")["sources"][0]["paused"] in (1, True), paused)
        self.assertIn("No such action", self.bad("watch", dict(what="burn", id=key)))
        self.good("watch", dict(what="remove", id=key))
        self.assertEqual(self.good("watching")["sources"], [])

    def test_services_are_listed_without_keys_and_without_contact(self):
        with mock.patch.object(connect.mcp_client, "Session", side_effect=AssertionError("contacted")):
            seen = self.good("services")
        self.assertEqual(seen["connected"], [])
        github = next(p for p in seen["presets"] if p["id"] == "github")
        self.assertEqual(github["needs"], ["GITHUB_PERSONAL_ACCESS_TOKEN"])

    def test_repeats_are_joined_only_after_a_look_and_can_be_undone(self):
        one, other = self.claim("Cafes lose 5 bookings a week"), self.claim("Cafes lose 5 bookings a week.")
        self.assertEqual(self.good("care")["repeats"][0]["records"], [one, other])
        action = dict(action="merge", id=other, other=one, reason="They say the same")
        seen = self.good("preview", action)
        self.assertTrue(seen["changes"])
        self.assertEqual(self.good("care")["repeats"][0]["records"], [one, other])
        done = self.good("apply", dict(action, token=seen["token"], request="m1"))
        self.assertEqual(self.good("care")["repeats"], [])
        undo = dict(action="undo", change=done["change"], reason="Not the same after all")
        self.good("apply", dict(undo, token=self.good("preview", undo)["token"], request="m2"))
        self.assertEqual(len(self.good("care")["repeats"]), 1)

    def test_records_that_differ_in_a_number_are_never_joined(self):
        one, other = self.claim("Cafes lose 5 bookings a week"), self.claim("Cafes lose 9 bookings a week")
        self.assertIn("do not say the same", self.bad("preview", dict(action="merge", id=other, other=one, reason="Same")))
        clash = self.good("care")["clashes"][0]
        self.good("tie", dict(accept=False, clash=True, one=clash["records"][0], other=clash["records"][1]))
        self.assertEqual(self.good("care")["clashes"], [])

    def test_a_suggested_connection_is_accepted_or_refused(self):
        person = self.good("add", dict(type="company", data=dict(name="Harbour Coffee")))["records"][0]
        first, second = self.claim("Harbour Coffee wants reminders"), self.claim("Harbour Coffee closes on Mondays")
        ties = {t["one"]: t for t in self.good("care")["ties"]}
        self.assertEqual((ties[first]["other"], ties[second]["other"]), (person, person))
        self.good("tie", dict(accept=True, one=first, other=person, how=ties[first]["how"]))
        self.good("tie", dict(accept=False, one=second, other=person))
        self.assertEqual(self.good("care")["ties"], [])
