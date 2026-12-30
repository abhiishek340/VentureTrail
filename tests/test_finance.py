import unittest

import support  # noqa: F401
from vtlib.finance import calculate


class FinanceCase(unittest.TestCase):
    def bad(self, message, name, **inputs):
        with self.assertRaisesRegex(ValueError, message):
            calculate(name, inputs)


def rows(*values):
    return [dict(values=v, excluded=None) for v in values]


class RowTests(FinanceCase):
    data = rows({"id": "1", "paid": "0.1", "plan": "Pilot"}, {"id": "2", "paid": "0.2", "plan": "pilot "},
                {"id": "3", "paid": "240", "plan": "full"})

    def test_excluded_rows_do_not_count_and_are_disclosed(self):
        data = [dict(r) for r in self.data]
        data[2]["excluded"] = "Duplicate of 2"
        result = calculate("count_rows", dict(rows=data))
        self.assertEqual(result["value"], 2)
        self.assertIn("1 of 3 rows are excluded", result["notes"][0])

    def test_filter(self):
        self.assertEqual(calculate("count_rows", dict(rows=self.data, where={"plan": "pilot"}))["value"], 2)
        self.bad("No column 'region'", "count_rows", rows=self.data, where={"region": "A"})

    def test_cents_add_up_exactly(self):
        result = calculate("sum_rows", dict(rows=self.data, column="paid", unit="USD", where={"plan": "pilot"}))
        self.assertEqual(result["value"], 0.3)

    def test_unreadable_amounts_are_not_skipped(self):
        for text in ("12,50", "", "NaN", "$4"):
            self.bad("not a plain number", "sum_rows", rows=rows({"paid": text}), column="paid", unit="USD")

    def test_inputs_are_checked(self):
        self.bad("needs: rows", "count_rows")
        self.bad("does not use: colour", "count_rows", rows=self.data, colour=1)
        self.bad("Unknown formula", "guess")
