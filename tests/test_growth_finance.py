import unittest

import support  # noqa: F401  pylint: disable=unused-import
from vtlib.finance import calculate


class GrowthTests(unittest.TestCase):
    def test_mrr_bridge_and_an_empty_start(self):
        r = calculate("mrr_bridge", dict(currency="USD", start=1000, new=200, expansion=100, contraction=50, churned=100))
        self.assertEqual((r["end"], r["gross_retention_pct"], r["net_retention_pct"], r["growth_pct"]), (1150, 85, 95, 15))
        r = calculate("mrr_bridge", dict(currency="USD", start=0, new=200, expansion=0, contraction=0, churned=0))
        self.assertEqual((r["end"], r["net_retention_pct"], len(r["notes"])), (200, None, 1))
        with self.assertRaises(ValueError):
            calculate("mrr_bridge", dict(currency="USD", start=10, new=0, expansion=0, contraction=0, churned=11))

    def test_break_even_rounds_up_and_refuses_a_loss_per_sale(self):
        self.assertEqual(calculate("break_even", dict(currency="USD", fixed_cost=1000, price=30, variable_cost=0.1))["units"], 34)
        self.assertIsNone(calculate("break_even", dict(currency="USD", fixed_cost=1000, price=5, variable_cost=5))["units"])

    def test_burn_multiple_without_growth_is_not_a_number(self):
        self.assertEqual(calculate("burn_multiple", dict(currency="USD", net_burn=300, net_new_arr=200))["value"], 1.5)
        self.assertIsNone(calculate("burn_multiple", dict(currency="USD", net_burn=300, net_new_arr=0))["value"])
        self.assertIsNone(calculate("burn_multiple", dict(currency="USD", net_burn=-5, net_new_arr=100))["value"])

    def test_variance_knows_that_higher_cost_is_worse(self):
        r = calculate("budget_variance", dict(currency="USD", lines=[dict(name="Sales", plan=100, actual=90, kind="income"), dict(name="Ads", plan=0, actual=20, kind="cost")]))
        self.assertEqual([l["effect"] for l in r["lines"]], ["worse", "worse"])
        self.assertEqual((r["result_difference"], r["lines"][1]["pct"]), (-30, None))

    def test_funnel(self):
        r = calculate("funnel", dict(steps=[dict(name="Visit", people=200), dict(name="Sign up", people=50), dict(name="Pay", people=0)]))
        self.assertEqual((r["steps"][1]["of_previous_pct"], r["largest_loss"]), (25, "Sign up"))
        with self.assertRaises(ValueError):
            calculate("funnel", dict(steps=[dict(name="a", people=1), dict(name="b", people=2)]))

    def test_sample_size_matches_a_known_value(self):
        # 10% to 12% at 95% and 80%: 3,841 per group with the pooled formula (Fleiss, without continuity correction).
        self.assertEqual(calculate("ab_sample_size", dict(baseline_pct=10, smallest_change_points=2))["per_variant"], 3841)

    def test_ab_result_does_not_call_a_winner_too_early_or_from_a_broken_split(self):
        big = dict(a_people=10000, a_conversions=1000, b_people=10000, b_conversions=1150)
        self.assertEqual(calculate("ab_result", big)["verdict"], "B is better")
        self.assertEqual(calculate("ab_result", dict(big, planned_per_variant=20000))["verdict"], "no clear difference")
        self.assertEqual(calculate("ab_result", dict(big, a_people=12000))["verdict"], "no clear difference")
        self.assertEqual(calculate("ab_result", dict(a_people=10, a_conversions=0, b_people=10, b_conversions=0))["p_value"], 1)

    def test_dilution_adds_up(self):
        r = calculate("dilution", {"currency": "USD", "pre_money": 4000000, "raise": 1000000, "pool_pct": 10, "holders": [dict(name="Ana", pct=60), dict(name="Ben", pct=40)]})
        self.assertEqual([h["after_pct"] for h in r["holders"]], [42, 28, 10, 20])
        with self.assertRaisesRegex(ValueError, "add up to 90%"):
            calculate("dilution", {"currency": "USD", "pre_money": 4, "raise": 1, "holders": [dict(name="Ana", pct=90)]})

    def test_pipeline_and_investment(self):
        r = calculate("pipeline", dict(currency="USD", target=100, deals=[dict(name="a", amount=100, chance_pct=50), dict(name="b", amount=50, chance_pct=10)]))
        self.assertEqual((r["weighted"], r["coverage"], r["gap"]), (55, 1.5, 45))
        self.assertIsNone(calculate("pipeline", dict(currency="USD", target=0, deals=[]))["coverage"])
        r = calculate("investment", dict(currency="USD", cost=100, yearly_flows=[60, 80], rate_pct=10))
        self.assertEqual((r["net_present_value"], r["payback_years"]), (20.66, 1.5))
        self.assertIsNone(calculate("investment", dict(currency="USD", cost=100, yearly_flows=[10], rate_pct=0))["payback_years"])


if __name__ == "__main__":
    unittest.main()
