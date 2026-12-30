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


class RetentionTests(FinanceCase):
    def test_weighted_by_cohort_size_and_age(self):
        result = calculate("retention", dict(cohorts={"2026-01": [100, 50, 40], "2026-02": [10, 10]}))
        self.assertEqual(result["cohorts"]["2026-01"]["retained_pct"], [100, 50, 40])
        self.assertEqual(result["overall"][1], dict(month=1, cohorts=2, retained_pct=54.5))
        self.assertEqual(result["overall"][2], dict(month=2, cohorts=1, retained_pct=40))
        self.assertIn("fewer cohorts", result["notes"][-1])

    def test_empty_cohort_is_unknown_not_perfect(self):
        result = calculate("retention", dict(cohorts={"2026-01": [0, 0]}))
        self.assertIsNone(result["cohorts"]["2026-01"]["retained_pct"])
        self.assertEqual(result["overall"], [])

    def test_growth_is_questioned(self):
        notes = calculate("retention", dict(cohorts={"2026-01": [5, 6]}))["notes"]
        self.assertIn("grows after month 0", notes[0])

    def test_complete_loss_is_zero(self):
        result = calculate("retention", dict(cohorts={"2026-01": [8, 0]}))
        self.assertEqual(result["overall"][1]["retained_pct"], 0)


class UnitEconomicsTests(FinanceCase):
    base = dict(currency="USD", period="month", price=20, variable_cost=5, churn_pct=5, acquisition_spend=900,
                new_customers=10)

    def run_it(self, **changes):
        return calculate("unit_economics", dict(self.base, **changes))

    def test_reference_case(self):
        r = self.run_it()
        self.assertEqual((r["contribution"], r["acquisition_cost"], r["payback_periods"], r["lifetime_value"],
                          r["lifetime_to_acquisition"]), (15, 90, 6, 300, 3.33))

    def test_zero_churn_is_unknown_not_infinite(self):
        r = self.run_it(churn_pct=0, horizon_periods=12)
        self.assertIsNone(r["lifetime_value"])
        self.assertIsNone(r["lifetime_to_acquisition"])
        self.assertEqual(r["horizon_value"], 180)

    def test_everyone_leaving_is_not_given_a_friendly_default(self):
        self.assertEqual(self.run_it(churn_pct=100)["lifetime_value"], 15)
        self.assertTrue(any("leaves before paying back" in n for n in self.run_it(churn_pct=100)["notes"]))

    def test_no_customers(self):
        r = self.run_it(new_customers=0)
        self.assertIsNone(r["acquisition_cost"])
        self.assertIsNone(r["payback_periods"])

    def test_loss_making_unit(self):
        r = self.run_it(variable_cost=25)
        self.assertIsNone(r["payback_periods"])
        self.assertIn("loses money", r["notes"][0])

    def test_free_acquisition(self):
        r = self.run_it(acquisition_spend=0)
        self.assertEqual(r["payback_periods"], 0)
        self.assertIsNone(r["lifetime_to_acquisition"])


class PriceTests(FinanceCase):
    def test_best_price_uses_contribution_not_revenue(self):
        points = [dict(price=10, offered=100, bought=50), dict(price=20, offered=100, bought=24)]
        r = calculate("price_sensitivity", dict(currency="USD", points=points, variable_cost=8))
        self.assertEqual([p["revenue_per_100"] for p in r["points"]], [500, 480])
        self.assertEqual(r["highest_contribution_price"], 20)

    def test_untested_price_and_small_sample(self):
        points = [dict(price=10, offered=0, bought=0), dict(price=20, offered=5, bought=1)]
        r = calculate("price_sensitivity", dict(currency="USD", points=points))
        self.assertIsNone(r["points"][0]["conversion_pct"])
        self.assertIsNone(r["highest_contribution_price"])
        self.assertTrue(any("30 offers" in n for n in r["notes"]))

    def test_impossible_counts(self):
        self.bad("More purchases", "price_sensitivity", currency="USD", points=[dict(price=1, offered=1, bought=2)])


class RevenueTests(FinanceCase):
    base = dict(currency="USD", period="month", periods_per_year=12, recurring=1000, one_time=5000)

    def test_one_time_revenue_is_not_annualised(self):
        r = calculate("net_revenue", dict(self.base, recurring_refunds=100))
        self.assertEqual((r["net_recurring"], r["annualised_recurring"], r["net_total"]), (900, 10800, 5900))
        self.assertEqual(r["recurring_share_pct"], 15.3)

    def test_refunds_beyond_sales(self):
        r = calculate("net_revenue", dict(self.base, recurring_refunds=1500))
        self.assertEqual(r["net_recurring"], -500)
        self.assertIsNone(r["recurring_share_pct"])
        self.assertTrue(any("exceed sales" in n for n in r["notes"]))

    def test_no_revenue(self):
        r = calculate("net_revenue", dict(self.base, recurring=0, one_time=0))
        self.assertIsNone(r["recurring_share_pct"])
