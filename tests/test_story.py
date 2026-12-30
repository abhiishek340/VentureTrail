import unittest

from vtlib import evidence, stages, story, views
from vtlib.release import readiness
from vtlib.store import Ledger


class StoryTests(unittest.TestCase):
    """The guided demo must be true: every number it shows comes from the engine."""

    def setUp(self):
        self.ledger = Ledger(":memory:")
        self.addCleanup(self.ledger.close)
        self.p = story.build(self.ledger)

    def ready(self):
        return readiness(self.p.rows(), self.p.states(), self.ledger.today())

    def test_starts_calm_and_ready(self):
        self.assertTrue(self.ready()["ready"], self.ready())
        self.assertEqual([k for k, s in self.p.states().items() if s["state"] != "current"], [])
        self.assertEqual([i["record"] for i in views.today(self.p.rows(), self.p.states(), self.ledger.today())], ["CLM-2"])

    def test_the_duplicate_is_hinted_not_decided(self):
        self.assertEqual([d["row"] for d in evidence.likely_duplicates(self.p.get("DAT-1")["data"])], [3])
        self.assertEqual(self.p.get("result")["computed"], dict(verdict="met", timing="pre-registered", protocol=1))

    def test_correction_and_recovery(self):
        change = self.p.exclude("DAT-1", 3, "Same order sent twice")
        self.assertEqual(change.impact["reopened"], ["decide", "spec", "verify", "launch", "APR-1"])
        self.assertFalse(self.ready()["ready"])
        self.assertEqual(stages.status(self.p.rows(), self.p.states())["finance"], "current")
        self.p.undo(change.change)
        self.assertTrue(self.ready()["ready"])
