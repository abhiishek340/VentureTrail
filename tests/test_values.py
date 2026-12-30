import unittest

import support  # noqa: F401
from vtlib import values


class ValueTests(unittest.TestCase):
    def test_equal_numbers_share_a_fingerprint(self):
        self.assertEqual(values.fingerprint(3), values.fingerprint(3.0))
        self.assertNotEqual(values.fingerprint(3), values.fingerprint(2))

    def test_cosmetic_text_edits_are_not_changes(self):
        self.assertEqual(values.fingerprint("Two  sites paid."), values.fingerprint("two sites paid"))

    def test_meaningful_text_edits_are_changes(self):
        base = values.fingerprint("Buyers will switch")
        for other in ("Buyers will not switch", "Buyers will switch?", "3 buyers will switch"):
            self.assertNotEqual(base, values.fingerprint(other), other)

    def test_true_is_not_one(self):
        self.assertNotEqual(values.fingerprint(True), values.fingerprint(1))
        self.assertFalse(values.is_number(True))

    def test_non_finite_numbers_are_rejected(self):
        self.assertFalse(values.is_number(float("nan")))
        with self.assertRaises(ValueError):
            values.dumps({"x": float("inf")})

    def test_impossible_date_names_the_field(self):
        with self.assertRaisesRegex(ValueError, "calendar date .deadline"):
            values.date("2026-02-30", "deadline")
        with self.assertRaisesRegex(ValueError, "YYYY-MM-DD for revisit"):
            values.date("20260230", "revisit")
