import contextlib
import io
import json
import unittest
from decimal import Decimal

import support
from vtlib import cmd_maker, cli  # noqa: F401  pylint: disable=unused-import
from vtlib.maker import cash, money

HOME = dict(price=850000, down=170000, rate_pct=6.5, years=30, tax_year=9000, insurance_year=2400, maintenance_year=8500, renovation=108000, closing=17000,
            rent=[dict(month=2200, empty_pct=5, ready_month=7)], horizon_years=10, growth_pct=3, other_return_pct=7, housing_now_month=4200)


class LoanTests(unittest.TestCase):
    def test_the_example_of_the_source_and_a_loan_without_interest(self):
        self.assertEqual(round(money.payment(680000, 6.5, 360)), 4298)
        self.assertEqual(money.loan(12000, 0, 1)["payment"], 1000)

    def test_the_schedule_ends_at_nothing_and_adds_up(self):
        found = money.loan(200000, 5, 15)
        self.assertEqual((found["months"], found["years"][-1]["owed"]), (180, 0))
        self.assertAlmostEqual(sum(y["repaid"] for y in found["years"]), 200000, delta=0.1)
        self.assertAlmostEqual(found["payment"]*180, found["total"], delta=1)
        faster = money.loan(200000, 5, 15, extra=300)
        self.assertLess(faster["months"], 180)
        self.assertAlmostEqual(faster["saved_by_extra"], found["interest"]-faster["interest"], delta=0.02)

    def test_refinancing(self):
        found = money.refinance(300000, 7, 300, 5.5, 25, 4000)
        self.assertAlmostEqual(found["saved_each_month"], found["payment_now"]-found["payment_new"], delta=0.011)
        self.assertGreaterEqual(found["saved_each_month"]*found["earned_back_after_months"], 4000)
        self.assertLess(found["saved_each_month"]*(found["earned_back_after_months"]-1), 4000)
        longer = money.refinance(100000, 5, 60, 4.9, 30, 3000)
        self.assertGreater(longer["saved_each_month"], 0)
        self.assertLess(longer["difference"], 0)
        self.assertIn("300 months longer", longer["notes"][0])
        self.assertIsNone(money.refinance(100000, 5, 120, 6, 10, 0)["earned_back_after_months"])

    def test_saving_and_purchase(self):
        found = money.saving(1000, 100, 12, 1, goal=2000)
        have = 1000
        for _ in range(12):
            have = have*1.01+100
        self.assertAlmostEqual(found["value"], have, delta=0.01)
        self.assertEqual((found["goal_reached_after_months"], found["paid_in"]), (9, 2200))
        ways = {w["way"]: w["cost"] for w in money.purchase(24000, 2, 10000, 0, 0, 0, 700)["ways"]}
        self.assertEqual(ways, {"pay at once": 14000, "borrow": 14000, "lease": 16800})


class HomeTests(unittest.TestCase):
    def test_against_a_month_by_month_count(self):
        f = money.home(HOME)["figures"]
        rate, owed, pay, spent = 0.065/12, 680000.0, 4298.0627, 0.0
        for month in range(1, 121):
            owed -= pay-owed*rate
            spent += pay+(9000+2400+8500)/12-(2200*.95 if month >= 7 else 0)
        self.assertAlmostEqual(f["owed_then"], owed, delta=1)
        self.assertAlmostEqual(f["buying_then"], 850000*1.03**10-owed+4200*120-spent, delta=2)
        self.assertAlmostEqual(f["elsewhere_then"], 295000*1.07**10, delta=1)
        self.assertAlmostEqual(f["cap_rate_pct"], (2090*12-19900)/975000*100, delta=0.01)
        self.assertEqual(f["renovation_month"], 900)

    def test_stress_cases_are_ranked_and_say_what_flips(self):
        cases = money.home(HOME)["stress"]
        self.assertEqual(cases[0]["case"], "The home loses 2% a year")
        self.assertTrue(cases[0]["flips"])
        self.assertFalse(cases[-1]["flips"])
        self.assertEqual([c["worse_by"] for c in cases], sorted((c["worse_by"] for c in cases), reverse=True))

    def test_missing_figures_are_asked_for_or_named_never_made_up(self):
        with self.assertRaisesRegex(ValueError, "rate_pct .yearly loan rate"):
            money.home(dict(price=1, down=0, years=30))
        found = money.home(dict(price=100000, down=20000, rate_pct=5, years=30))
        self.assertIn("property tax a year", found["notes"][0])
        self.assertIn("other_return_pct", found["notes"][1])
        self.assertNotIn("equity_then", found["figures"])
        for wrong in (dict(down=200000), dict(rent=[{}]), dict(colour="red"), dict(tax_year="many")):
            with self.assertRaises(ValueError, msg=wrong):
                money.home(dict(dict(price=100000, down=20000, rate_pct=5, years=30), **wrong))


HEAD = "Date,Amount,Description,Account\n"
BANK = HEAD+"""2026-01-02,"$10,000.00",Client A,Checking
2026-01-10,(2000.00),GUSTO payroll,Checking
2026-01-20,-500.00,Transfer to savings,Checking
2026-01-21,500.00,From checking,Savings
2026-02-03,-2000.00,GUSTO payroll,Checking
2026-02-05,-75.50,Corner shop,Checking
2026-03-03,-2000.00,GUSTO payroll,Checking
2026-04-02,-6000.00,GUSTO payroll,Checking
2026-04-05,-40.00,GitHub,Checking
2026-04-05,-40.00,GitHub,Checking
2026-04-06,-30.00,GitHub,Card
"""
RIGHT = dict(Checking=Decimal("-2655.50"), Savings=Decimal(500))


def close(text=BANK, balances=None, **more):
    return cash.close(cash.read(text)[0], RIGHT if balances is None else balances, cards=more.pop("cards", ["Card"]), **more)


class CloseTests(unittest.TestCase):
    def test_month_ends_agree_and_moves_between_own_accounts_are_no_income(self):
        found = close()
        self.assertEqual([(m["month"], m["money_in"], m["money_out"], m["end"]) for m in found["months"]],
                         [("2026-01", 10000, 2000, 8000), ("2026-02", 0, 2075.5, 5924.5), ("2026-03", 0, 2000, 3924.5), ("2026-04", 0, 6080, -2155.5)])
        for a, b in zip(found["months"], found["months"][1:]):
            self.assertEqual(a["end"], b["start"])
        self.assertEqual(found["months"][3]["categories"], dict(team=6000, software=80))
        self.assertTrue(any("4+5" in t for t in found["traps"]))
        self.assertTrue(any("Lines 10, 11 are the same" in t for t in found["traps"]))
        self.assertEqual(found["drift"], [dict(category="team", usual=2000, now=6000, change=4000)])

    def test_one_cent_off_stops_everything(self):
        with self.assertRaisesRegex(ValueError, "difference 0.01"):
            close(balances=dict(RIGHT, Checking=Decimal("-2655.49")))
        with self.assertRaisesRegex(ValueError, "Give the bank's balance.*Savings"):
            close(balances=dict(Checking=Decimal(1)))
        self.assertEqual(close(balances=dict(RIGHT, Savings=Decimal(700)), opening=dict(Savings=Decimal(200)))["months"][0]["start"], 200)

    def test_unsure_lines_go_to_a_person(self):
        self.assertEqual([(r["line"], r["why"]) for r in close(month="2026-02")["review"]], [(7, "no rule fits")])
        two = close(month="2026-02", rules=dict(food=["shop"], rent=["corner"], team=["gusto"]))["review"]
        self.assertEqual(two[0]["why"], "fits food and rent")
        self.assertEqual(close(month="2026-02", rules=dict(food=["corner shop"]))["review"][0]["description"], "GUSTO payroll")

    def test_partners_and_currency_and_pending(self):
        self.assertTrue(any("0 distributions in 2026-04, 2 expected" in t for t in close(partners=2)["traps"]))
        with self.assertRaisesRegex(ValueError, "EUR, USD"):
            cash.read("date,amount,currency\n2026-01-01,1,USD\n2026-01-01,1,EUR\n")
        rows, notes, _ = cash.read("date,amount,status\n2026-01-01,1,posted\n2026-01-01,5,Pending\n")
        self.assertEqual((len(rows), len(notes)), (1, 1))

    def test_unclear_dates_and_amounts_are_refused(self):
        with self.assertRaisesRegex(ValueError, "Line 2.*two ways"):
            cash.read("date,amount\n03/04/2026,1\n")
        self.assertEqual(str(cash.read("date,amount\n03/04/2026,1\n", order="dmy")[0][0]["date"]), "2026-04-03")
        for wrong in ("1.234,56", "12,34", "", "ten"):
            with self.assertRaises(ValueError, msg=wrong):
                cash.amount(wrong)
        self.assertEqual([cash.amount(x) for x in ("-$1,234.50", "$-5", "(7)")], [Decimal("-1234.50"), -5, -7])


class ForecastTests(unittest.TestCase):
    PLAN = dict(cash=100000, rest_in=10000, rest_out=5000, revenue=40000, fee_pct=3, expenses=dict(team=30000, distributions=10000), floor=60000, months=4, payouts="monthly")

    def run_plan(self, **more):
        return cash.forecast(dict(self.PLAN, **more))["scenarios"]

    def test_the_months_chain_and_the_low_is_before_the_payout(self):
        rows = self.run_plan()[0]["months"]
        self.assertEqual([r["end"] for r in rows], [105000, 103800, 102600, 101400])
        self.assertEqual([r["low"] for r in rows], [95000, 65000, 63800, 62600])
        self.assertEqual(rows[1]["state"], "WATCH")
        self.assertEqual(self.run_plan(payouts="weekly")[0]["months"][1]["low"], 94100)

    def test_scenarios(self):
        found = {s["scenario"]: s for s in self.run_plan(scenarios=dict(hire=[{"from": 3, "expenses": dict(team=8000)}], cut=dict([("from", 2), ("to", 3), ("expenses_pct", dict(distributions=-50))]),
                                                                    win=[{"from": 3, "once_in": 20000}], loss=[{"from": 3, "revenue": -10000}], growth=[{"growth_pct": 10}]))}
        self.assertEqual({k: v["end"] for k, v in found.items()}, {"as planned": 101400, "hire": 85400, "cut": 111400, "win": 121400, "loss": 82000, "growth": round(105000-120000+38800*(1.1+1.21+1.331), 2)})
        self.assertEqual((found["hire"]["first_breach"], found["as planned"]["first_breach"]), (3, None))

    def test_mistakes_in_a_plan(self):
        for wrong in (dict(payouts="yearly"), dict(colour=1), dict(expenses={}), dict(scenarios=dict(a=[{"from": 1}])), dict(scenarios=dict(a=[dict(expenses_pct=dict(rent=5))])), dict(cash="much")):
            with self.assertRaises(ValueError, msg=wrong):
                self.run_plan(**wrong)


class CommandTests(support.TempCase):
    def run_it(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(args))
        return code, out.getvalue()+err.getvalue()

    def test_from_files(self):
        (self.dir/"b.csv").write_text(BANK)
        call = ["cash", "close", str(self.dir/"b.csv"), "--card", "Card", "--balance", "Savings=500", "--balance"]
        code, text = self.run_it(*call, "Checking=-2655.50")
        self.assertFalse(code)
        self.assertIn("agrees with the bank to the cent", text)
        code, text = self.run_it(*call, "Checking=-2655")
        self.assertEqual(code, 1)
        self.assertIn("Stopped", text)
        (self.dir/"h.json").write_text(json.dumps(HOME))
        self.assertIn("changes the answer", self.run_it("money", "home", str(self.dir/"h.json"))[1])
        (self.dir/"p.json").write_text(json.dumps(ForecastTests.PLAN))
        self.assertIn("62,600", self.run_it("cash", "forecast", str(self.dir/"p.json"))[1])
        self.assertIn("1,000", self.run_it("money", "loan", "--amount", "12000", "--rate", "0", "--years", "1")[1])


if __name__ == "__main__":
    unittest.main()
