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


class MarketTests(FinanceCase):
    case = dict(accounts=200, reach_pct=12, annual_price=240)

    def test_range(self):
        result = calculate("market_range", dict(currency="USD", low=dict(self.case, reach_pct=5), base=self.case,
                                                high=dict(self.case, reach_pct=20)))
        self.assertEqual(result["base"], dict(reachable_accounts=24, annual_revenue=5760))
        self.assertEqual([result[k]["annual_revenue"] for k in ("low", "high")], [2400, 9600])
        self.assertIn("No basis was given for the price.", result["notes"])

    def test_cases_must_be_ordered_and_bounded(self):
        self.bad("base gives less", "market_range", currency="USD", low=self.case, base=dict(self.case, reach_pct=1),
                 high=self.case)
        self.bad("cannot be above 100", "market_range", currency="USD", low=self.case, base=self.case,
                 high=dict(self.case, reach_pct=101))


class RunwayTests(FinanceCase):
    def run_it(self, **changes):
        inputs = dict(currency="USD", cash=18000, start="2026-01", receipts=[1000]*12, payments=[3000]*12)
        return calculate("runway", dict(inputs, **changes))

    def test_published_case(self):
        result = self.run_it(downside_pct=50)
        self.assertEqual(result["base"]["simple_runway_months"], 9)
        self.assertEqual(result["downside"]["simple_runway_months"], 7.2)
        self.assertEqual(result["base"]["first_negative_month"], "2026-10")
        self.assertEqual(result["downside"]["first_negative_month"], "2026-08")

    def test_seasonal_receipts_can_run_out_before_the_average_says(self):
        result = self.run_it(cash=6000, receipts=[0, 0, 0, 0, 0, 36000]+[0]*6)
        self.assertIsNone(result["base"]["simple_runway_months"])
        self.assertEqual(result["base"]["first_negative_month"], "2026-03")
        self.assertTrue(any("uneven" in n for n in result["notes"]))

    def test_one_time_money_does_not_stretch_simple_runway(self):
        result = self.run_it(one_time=[5000]+[0]*11)
        self.assertEqual(result["base"]["simple_runway_months"], 9)
        self.assertEqual(result["base"]["months"][0]["closing_cash"], 21000)

    def test_covered_costs_give_no_number_and_no_promise(self):
        result = self.run_it(receipts=[3000]*12)
        self.assertIsNone(result["base"]["simple_runway_months"])
        self.assertTrue(any("Nothing is known beyond" in n for n in result["notes"]))

    def test_year_boundary(self):
        months = self.run_it(start="2026-11")["base"]["months"]
        self.assertEqual([m["month"] for m in months[:3]], ["2026-11", "2026-12", "2027-01"])

    def test_periods_must_match(self):
        self.bad("same months", "runway", currency="USD", cash=1, start="2026-01", receipts=[1], payments=[1, 2])
        self.bad("calendar date", "runway", currency="USD", cash=1, start="2026-13", receipts=[1], payments=[1])
