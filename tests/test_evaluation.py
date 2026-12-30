"""The published comparison must match what the code does. Timings are not checked."""
import unittest

from support import ROOT
import sys
sys.path.insert(0, str(ROOT/"evaluation"))
import memory as memory_cases  # noqa: E402  pylint: disable=wrong-import-position
import replay  # noqa: E402  pylint: disable=wrong-import-position


class ReplayTests(unittest.TestCase):
    def test_totals(self):
        results = replay.compare()
        starter, current = (replay.totals(results, k) for k in ("starter", "current"))
        self.assertEqual((starter["missed"], starter["unneeded"]), (0, 60))
        self.assertEqual((current["missed"], current["unneeded"]), (0, 30))
        page = (ROOT/"docs/Evaluation.md").read_text(encoding="utf-8")
        for t in (starter, current):
            self.assertIn(f"| {t['missed']} of {t['needed']} | {t['unneeded']} |", page)

    def test_scenarios_never_report_an_untested_case_as_passed(self):
        found = {s["name"]: s for s in replay.scenarios()}
        self.assertEqual(len(found), 10)
        for name in ("Segment mismatch", "Time-limited founder"):
            self.assertIsNone(found[name]["current"])
        self.assertEqual({k for k, s in found.items() if s["current"] is False}, set())


class RetrievalTests(unittest.TestCase):
    def test_published_figures(self):
        found = memory_cases.measure()
        page = (ROOT/"docs/Evaluation.md").read_text(encoding="utf-8")
        for name in memory_cases.WAYS:
            first, five, _ = found[name]["all"]
            self.assertIn(f"| {name} | {first:.0%} | {five:.0%} |", page)
        self.assertEqual({arm for arm, n in found["Current"]["arms"].items() if n}, {"words", "some words", "name", "spelling"})
