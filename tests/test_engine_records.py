from support import Clock, TempCase
from vtlib import engine
from vtlib.engine import Project
from vtlib.store import Ledger

SOURCE = dict(title="Call notes", kind="interview", ref="notes/a.md", observed="2026-02-20", quality="firsthand",
              limitation="Two sites were referrals")
CLAIM = dict(statement="Coordinators chase equipment by hand", kind="fact")
PLAN = dict(hypothesis="Three of ten pay", rival="They like free tools", method="Offer a pilot", metric="Paid pilots",
            direction=">=", threshold=3, min_sample=10, deadline="2026-03-30")


class RecordCase(TempCase):
    def setUp(self):
        super().setUp()
        self.ledger = Ledger(self.dir/"p.db", clock=Clock())
        self.addCleanup(self.ledger.close)
        self.p = Project(self.ledger)

    def state(self, record):
        return self.p.states()[record]["state"]


class AddTests(RecordCase):
    def test_identifiers_are_readable_and_sequential(self):
        self.assertEqual(self.p.add("source", SOURCE).record, "SRC-1")
        self.assertEqual(self.p.add("source", dict(SOURCE, title="Second")).record, "SRC-2")
        self.assertEqual(self.p.add("claim", CLAIM).record, "CLM-1")

    def test_withdrawn_identifiers_are_not_reused(self):
        self.p.add("source", SOURCE)
        self.p.retract("SRC-1", "Wrong file")
        self.assertEqual(self.p.add("source", SOURCE).record, "SRC-2")

    def test_ai_text_cannot_be_firsthand(self):
        with self.assertRaisesRegex(ValueError, "not firsthand"):
            self.p.add("source", dict(SOURCE, kind="ai_generated"))
        self.p.add("source", dict(SOURCE, kind="ai_generated", quality="synthetic"))

    def test_decision_needs_a_rejected_option(self):
        decision = dict(question="Build it?", options=["Build"], verdict="go", choice="Build", rationale="x",
                        opportunity_cost="Delays reports", downside="Two weeks", owner="Kim", revisit="2026-04-01")
        with self.assertRaisesRegex(ValueError, "at least two options"):
            self.p.add("decision", decision)
        with self.assertRaisesRegex(ValueError, "one of the options"):
            self.p.add("decision", dict(decision, options=["Wait", "Stop"]))

    def test_measurement_uses_the_registered_rule(self):
        self.p.add("experiment", PLAN)
        self.ledger.clock.set("2026-03-10")
        data = dict(experiment="EXP-1", value=3, sample=10, observed="2026-03-09", limitation="Referrals")
        self.p.add("measurement", data)
        self.assertEqual(self.p.get("MEA-1")["computed"], dict(verdict="met", timing="pre-registered", protocol=1))
        self.p.add("measurement", dict(data, observed="2026-02-09"))
        self.assertEqual(self.p.get("MEA-2")["computed"]["timing"], "retrospective")
        with self.assertRaisesRegex(ValueError, "No record 'EXP-9'"):
            self.p.add("measurement", dict(data, experiment="EXP-9"))


class LinkTests(RecordCase):
    def setUp(self):
        super().setUp()
        self.p.add("source", SOURCE)
        self.p.add("claim", CLAIM, [{"from": "SRC-1", "role": "supports"}])

    def test_correcting_evidence_reopens_the_claim(self):
        self.p.update("SRC-1", {"limitation": "All were referrals"}, "Checked the list")
        self.assertEqual(self.state("CLM-1"), "stale")

    def test_title_and_owner_do_not_matter(self):
        self.p.update("SRC-1", {"title": "Call notes, March", "owner": "Kim"}, "Tidy")
        self.assertEqual(self.state("CLM-1"), "current")

    def test_circular_links_are_refused(self):
        with self.assertRaisesRegex(ValueError, "circular"):
            self.p.update("SRC-1", {}, "loop", links=[{"from": "CLM-1"}])
        with self.assertRaisesRegex(ValueError, "circular"):
            self.p.update("CLM-1", {}, "self", links=[{"from": "CLM-1"}])

    def test_withdrawn_source(self):
        self.p.retract("SRC-1", "Not a real interview")
        self.assertEqual(self.p.states()["CLM-1"]["reasons"][0]["text"], "SRC-1 was withdrawn")
        with self.assertRaisesRegex(ValueError, "withdrawn and cannot be used"):
            self.p.add("claim", CLAIM, [{"from": "SRC-1"}])

    def test_expired_source_reopens_what_used_it(self):
        self.p.update("SRC-1", {"expires": "2026-03-20"}, "Add expiry")
        self.p.update("CLM-1", {}, "Reviewed", links=[{"from": "SRC-1", "role": "supports"}])
        self.assertEqual(self.state("CLM-1"), "current")
        self.ledger.clock.set("2026-03-21")
        self.assertEqual(self.state("SRC-1"), "stale")
        self.assertEqual(self.state("CLM-1"), "stale")

    def test_judgements_cannot_be_filled_in_automatically(self):
        with self.assertRaisesRegex(ValueError, "is a judgement"):
            self.p.add("claim", CLAIM, [{"from": "SRC-1", "field": "limitation", "to": "scope"}])


class WordingTests(RecordCase):
    def setUp(self):
        super().setUp()
        self.p.add("source", dict(SOURCE, limitation="Two sites were refferals, not buyers"))
        self.p.add("claim", CLAIM, [{"from": "SRC-1"}])

    def edit(self, text):
        return self.p.update("SRC-1", {"limitation": text}, "Spelling", wording=True)

    def test_spelling_fix_keeps_dependents_current(self):
        self.edit("Two sites were referrals, not buyers")
        self.assertEqual(self.state("CLM-1"), "current")
        self.assertEqual(self.p.get("SRC-1")["data"]["limitation"], "Two sites were referrals, not buyers")

    def test_a_later_real_correction_still_reopens(self):
        self.edit("Two sites were referrals, not buyers")
        self.p.update("SRC-1", {"limitation": "All sites were strangers"}, "Fact")
        self.assertEqual(self.state("CLM-1"), "stale")

    def test_meaningful_edits_cannot_pass_as_spelling(self):
        for text, why in (("Two sites were refferals, buyers", "negation"),
                          ("2 sites were refferals, not buyers", "number"),
                          ("Two sites were customers, not buyers", "became 'customers'"),
                          ("Two sites were refferals, not real buyers", "added or removed")):
            with self.assertRaisesRegex(ValueError, why):
                self.edit(text)
        self.assertEqual(self.p.get("SRC-1")["rev"], 1)

    def test_numbers_cannot_be_wording(self):
        self.p.add("experiment", PLAN)
        with self.assertRaisesRegex(ValueError, "only text"):
            self.p.update("EXP-1", {"threshold": 2}, "typo", wording=True)

    def test_look_alike_words_are_not_typos(self):
        for was, now in (("Buyers are likely to switch", "Buyers are unlikely to switch"), ("It is legal", "It is illegal"),
                         ("Costs increase", "Costs decrease"), ("We can sell", "We can't sell"), ("Они купят", "Они уйдут"),
                         ("Margin > cost", "Margin < cost"), ("Change of -5", "Change of 5"), ("They hire", "They fire")):
            self.assertIsNotNone(engine.meaning_changed(was, now), (was, now))

    def test_common_typos_are(self):
        for was, now in (("They chase gaer", "They chase gear"), ("Recieved, twice", "Received twice."),
                         ("Мы куплим", "Мы купим"), ("ten pilotts", "Ten pilots"), ("accomodation", "accommodation")):
            self.assertIsNone(engine.meaning_changed(was, now), (was, now))
