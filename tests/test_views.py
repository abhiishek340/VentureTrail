import datetime as dt

from story import build
from test_engine_records import CLAIM, SOURCE, RecordCase
from vtlib import views


class StandingTests(RecordCase):
    def verdict(self, *links):
        self.p.add("claim", CLAIM, [{"from": s, "role": r} for s, r in links])
        rows = self.p.rows()
        key = [k for k in rows if k.startswith("CLM")][-1]
        return views.standing(rows, self.p.states(), key)

    def setUp(self):
        super().setUp()
        self.p.add("source", SOURCE)
        self.p.add("source", dict(SOURCE, title="Hearsay", quality="reported"))
        self.p.add("source", dict(SOURCE, title="Persona", kind="ai_generated", quality="synthetic"))

    def test_verdicts(self):
        self.assertEqual(self.verdict()["verdict"], "unsupported")
        self.assertEqual(self.verdict(("SRC-1", "supports"))["verdict"], "supported")
        self.assertEqual(self.verdict(("SRC-2", "supports"))["verdict"], "reported")
        self.assertEqual(self.verdict(("SRC-1", "supports"), ("SRC-2", "contradicts"))["verdict"], "contested")
        self.assertEqual(self.verdict(("SRC-2", "contradicts"))["verdict"], "contradicted")

    def test_a_persona_is_not_a_customer(self):
        result = self.verdict(("SRC-3", "supports"))
        self.assertEqual(result["verdict"], "unsupported")
        self.assertEqual(result["ignored"], [dict(record="SRC-3", why=views.NOT_CUSTOMERS)])

    def test_expired_support_stops_counting(self):
        self.p.update("SRC-1", {"expires": "2026-03-10"}, "Expiry")
        self.assertEqual(self.verdict(("SRC-1", "supports"))["verdict"], "supported")
        self.ledger.clock.set("2026-03-11")
        rows = self.p.rows()
        result = views.standing(rows, self.p.states(), "CLM-1")
        self.assertEqual(result["verdict"], "unsupported")
        self.assertIn("Expired on 2026-03-10", result["ignored"][0]["why"])


class SearchTests(RecordCase):
    def setUp(self):
        super().setUp()
        self.p.add("source", dict(SOURCE, text="The coordinator chases overdue projectors every Friday."))
        self.ledger.clock.set("2026-03-10")
        self.p.add("source", dict(SOURCE, title="Later call", text="They cancelled the projector subscription."))

    def find(self, query, as_of=None):
        rows = self.p.rows(as_of)
        return [h["record"] for h in views.search(rows, self.p.states(rows), query)]

    def test_word_forms_and_all_terms(self):
        self.assertEqual(set(self.find("projector")), {"SRC-1", "SRC-2"})
        self.assertEqual(self.find("projector cancelled"), ["SRC-2"])
        self.assertEqual(self.find("invoice"), [])

    def test_a_past_date_cannot_see_later_evidence(self):
        self.assertEqual(self.find("projector", dt.date(2026, 3, 5)), ["SRC-1"])

    def test_query_syntax_is_plain_text(self):
        self.assertEqual(self.find('projector" OR title:*'), [])
        with self.assertRaisesRegex(ValueError, "at least one word"):
            self.find('"*')

    def test_withdrawn_records_are_not_found(self):
        self.p.retract("SRC-2", "Wrong call")
        self.assertEqual(self.find("projector"), ["SRC-1"])

    def test_plain_fallback_gives_the_same_records(self):
        docs = [(k, r["data"]["title"], views.words_of(r)) for k, r in self.p.rows().items()]
        self.assertEqual([h[0] for h in views._plain(docs, ["cancelled"], 5)], ["SRC-2"])


class TraceTests(RecordCase):
    def test_from_launch_to_the_order_rows(self):
        p = build()
        self.addCleanup(p.ledger.close)
        lines = views.trace(p.rows(), p.states(), "launch")
        path = [l["record"] for l in lines]
        self.assertEqual(path[:7], ["launch", "verify", "spec", "decide", "result", "experiment", "research"])
        self.assertIn("DAT-1", path)
        self.assertEqual([l["cites"][0]["ref"] for l in lines if l["record"] == "DAT-1"], ["orders.csv"])

    def test_contrary_evidence_is_marked(self):
        self.p.add("source", SOURCE)
        self.p.add("claim", CLAIM, [{"from": "SRC-1", "role": "contradicts"}])
        self.assertEqual(views.trace(self.p.rows(), self.p.states(), "CLM-1")[1]["role"], "against")
