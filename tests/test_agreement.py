"""Random edits, then every way of asking must give the same state."""
import random
import unittest

from story import build
from vtlib import api, guides, portable, stages
from vtlib.state import assess

EDITS = [("brief", dict(objective="Ten")), ("brief", dict(pain="Lost gear")), ("experiment", dict(method="Ask friends")), ("finance", dict(cash=9)),
         ("market", dict(annual_price=99)), ("spec", dict(blocker="Other")), ("launch", dict(draft="New")), ("research", dict(contrary="All like it")),
         ("brief", dict(objective="Three paid pilots")), ("experiment", dict(method="Offer a pilot"))]


class AgreementTests(unittest.TestCase):
    def test_all_views_agree_and_undo_restores(self):
        rng = random.Random(3)
        for _ in range(12):
            p = build()
            self.addCleanup(p.ledger.close)
            changes = []
            for _ in range(rng.randint(1, 6)):
                step = rng.random()
                if step < .6:
                    key, fields = rng.choice(EDITS)
                    changes.append(p.update(key, fields, "Edit").change)
                elif step < .8:
                    key = rng.choice(["decide", "spec", "result"])
                    try:
                        changes.append(p.update(key, {}, "Confirm").change)
                    except ValueError:
                        pass  # Its rule refuses, which is an answer too.
                else:
                    p.ledger.clock.set(f"2026-04-{rng.randint(10, 28)}")
                self.agree(p)
            for change in reversed([c for c in changes if c]):
                p.undo(change)
                self.agree(p)
            self.assertEqual({k for k, s in p.states().items() if s["state"] != "current"}, set())

    def agree(self, p):
        rows, states = p.rows(), p.states()
        shown = {s["stage"]: s["state"] for s in api.state(p, {})["stages"]}
        exported = {r["record"]: r["state"] for r in portable.bundle(p)["records"]}
        self.assertEqual(exported, {k: s["state"] for k, s in states.items()})
        self.assertEqual(states, assess(rows, p.ledger.today()))
        text = guides.report(rows, states)
        for key in rows:
            if key not in stages.STEPS:
                continue
            self.assertEqual(shown[key], states[key]["state"], key)
            self.assertIn(f"## {key.title()} · revision {rows[key]['id']} · {shown[key]}", text)
            waiting = stages.next_step(key, rows, states)
            self.assertEqual(waiting.startswith(f"{key} is current"), shown[key] == "current" and all(shown[s] == "current" for s in stages.route(key)))


if __name__ == "__main__":
    unittest.main()
