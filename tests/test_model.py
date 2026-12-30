import datetime as dt
import unittest

import support  # noqa: F401
from vtlib import model

TODAY = dt.date(2026, 3, 1)
SOURCE = dict(title="Call notes", kind="interview", ref="notes/a.md", observed="2026-02-20", quality="firsthand")


class ModelTests(unittest.TestCase):
    def bad(self, type_, data, message):
        with self.assertRaisesRegex(ValueError, message):
            model.check(type_, data, TODAY)

    def test_minimal_source(self):
        model.check("source", SOURCE, TODAY)

    def test_problems_name_the_field(self):
        self.bad("source", dict(SOURCE, ref=" "), "Missing ref")
        self.bad("source", dict(SOURCE, kind="rumour"), "kind must be one of: interview")
        self.bad("source", dict(SOURCE, observed="2026-03-02"), "observed is in the future")
        self.bad("source", dict(SOURCE, colour="red"), "Unknown field for a source: colour")
        self.bad("gossip", {}, "Unknown record type")

    def test_score_and_percent_bounds(self):
        risk = dict(title="Late mail", likelihood=6, severity=2, mitigation="Preview", rollback="Turn off",
                    owner="Sam", status="open")
        self.bad("risk", risk, "score from 1 to 5")
        with self.assertRaisesRegex(ValueError, "0 to 100"):
            model.check_field("downside", "percent", 101, TODAY)

    def test_whole_numbers_are_not_rounded(self):
        with self.assertRaisesRegex(ValueError, "whole number"):
            model.check_field("sample", "count", 10.0, TODAY)
        with self.assertRaisesRegex(ValueError, "whole number"):
            model.check_field("sample", "count", True, TODAY)

    def test_prefixes_are_distinct(self):
        prefixes = [t["prefix"] for t in model.TYPES.values()]
        self.assertEqual(len(prefixes), len(set(prefixes)))
