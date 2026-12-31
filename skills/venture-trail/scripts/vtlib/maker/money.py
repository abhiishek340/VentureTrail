"""Household arithmetic: loans, buying a home, a large purchase, savings. Works on the figures it is given and advises nothing.

The formulas and the list of stress cases come from makerskills:
  Repository: https://github.com/coreyhaines31/makerskills  Commit: d1ca17e61d017b2c68570e7b5261546efcda88d2
  File: skills/personal-cfo/references/calculators.md
  MIT License. Copyright (c) 2026 Corey Haines. The full text is in licenses/makerskills/LICENSE.
Changed for VentureTrail: written as code in exact decimals. The price, not the loan, gains value; interest follows the
real schedule; tax rules are left out because they change, so a rate counts only when you give it.
"""
from decimal import ROUND_CEILING, Decimal

from ..finance import number, out
from ..values import require

HOME = dict(price="purchase price", down="down payment", rate_pct="yearly loan rate in percent", years="length of the loan in years")
MAYBE = dict(tax_year="property tax a year", insurance_year="insurance a year", maintenance_year="upkeep a year", hoa_month="HOA fee a month", pmi_month="mortgage insurance a month",
             utilities_month="utilities a month", closing="closing costs", renovation="renovation", reserve="cash kept aside")
CHOICE = dict(horizon_years="years you compare over", growth_pct="yearly change of the home's value in percent", other_return_pct="yearly return of the money elsewhere in percent",
              housing_now_month="what you pay for housing now, a month", tax_rate_pct="tax rate for the interest deduction, if you may deduct it", land_value="value of the land", rented_share_pct="part of the building that is rented, in percent")


def whole(v, name, low=1, high=100):
    require(type(v) is int and low <= v <= high, f"{name} must be a whole number from {low} to {high}")
    return v


def payment(loan, rate_pct, months):
    """The equal monthly payment that ends a loan after so many months."""
    loan, rate = Decimal(loan), Decimal(str(rate_pct))/1200
    if not rate:
        return loan/months
    grown = (1+rate)**months
    return loan*rate*grown/(grown-1)


def schedule(loan, rate_pct, months, extra=0):
    """Yearly interest, repayment and what is still owed."""
    due, rate, pay = Decimal(loan), Decimal(str(rate_pct))/1200, payment(loan, rate_pct, months)+Decimal(str(extra))
    years = []
    for month in range(1, months+1):
        if month % 12 == 1:
            years.append(dict(year=len(years)+1, interest=Decimal(0), repaid=Decimal(0), owed=due))
        interest = due*rate
        back = min(pay-interest, due)
        due -= back
        years[-1].update(interest=years[-1]["interest"]+interest, repaid=years[-1]["repaid"]+back, owed=due, months=month)
        if due < Decimal("0.005"):
            break
    return years


def loan(amount, rate_pct, years, extra=0):
    amount, rate, extra = number(amount, "amount"), number(rate_pct, "rate", 0, 100), number(extra, "extra")
    months = whole(years, "years", 1, 50)*12
    rows = schedule(amount, rate, months, extra)
    plain = sum(r["interest"] for r in schedule(amount, rate, months))
    interest = sum(r["interest"] for r in rows)
    return dict(payment=out(payment(amount, rate, months)), extra=out(extra), months=rows[-1]["months"], interest=out(interest), total=out(amount+interest), saved_by_extra=out(plain-interest),
                years=[dict(year=r["year"], interest=out(r["interest"]), repaid=out(r["repaid"]), owed=out(r["owed"])) for r in rows])


def refinance(owed, rate_pct, months_left, new_rate_pct, new_years, costs):
    """A new loan against the old one: the month the costs are earned back, and what is paid in all."""
    owed, costs = number(owed, "owed"), number(costs, "costs")
    left, months = whole(months_left, "months_left", 1, 600), whole(new_years, "new_years", 1, 50)*12
    old, new = payment(owed, number(rate_pct, "rate", 0, 100), left), payment(owed, number(new_rate_pct, "new rate", 0, 100), months)
    saved = old-new
    notes = [] if months <= left else [f"The new loan runs {months-left} months longer. A lower payment can still cost more in all"]
    return dict(payment_now=out(old), payment_new=out(new), saved_each_month=out(saved), costs=out(costs), earned_back_after_months=int((costs/saved).to_integral_value(ROUND_CEILING)) if saved > 0 else None,
                paid_in_all_now=out(old*left), paid_in_all_new=out(new*months+costs), difference=out(old*left-new*months-costs), notes=notes)


def saving(start, monthly, rate_pct, years, goal=None):
    """What regular saving grows to, and when it reaches a goal."""
    have, monthly, rate = number(start, "start"), number(monthly, "monthly"), number(rate_pct, "rate", -99, 100)/1200
    rows, reached, put, months = [], 0 if goal is not None and have >= number(goal, "goal") else None, have, whole(years, "years", 1, 80)*12
    for month in range(1, months+1):
        have, put = have*(1+rate)+monthly, put+monthly
        if goal is not None and reached is None and have >= number(goal, "goal"):
            reached = month
        if month % 12 == 0:
            rows.append(dict(year=month//12, paid_in=out(put), value=out(have)))
    return dict(value=out(have), paid_in=out(put), growth=out(have-put), goal_reached_after_months=reached, years=rows)


def purchase(price, years, resale=0, other_return_pct=0, loan_down=None, loan_rate_pct=None, lease_month=None, lease_upfront=0):
    """Pay at once, borrow or lease: what each has cost at the end, counting what the money could have earned meanwhile."""
    price, months, back = number(price, "price"), whole(years, "years", 1, 30)*12, number(resale, "resale")
    r = number(other_return_pct, "other_return_pct", 0, 100)/1200

    def later(first, monthly):
        return first*(1+r)**months+sum(monthly*(1+r)**(months-m) for m in range(1, months+1))
    ways = [dict(way="pay at once", first=out(price), monthly=0, cost=later(price, Decimal(0))-back)]
    if loan_rate_pct is not None:
        first = number(loan_down or 0, "loan_down", 0, price)
        monthly = payment(price-first, number(loan_rate_pct, "loan rate", 0, 100), months)
        ways.append(dict(way="borrow", first=out(first), monthly=out(monthly), cost=later(first, monthly)-back))
    if lease_month is not None:
        first, monthly = number(lease_upfront, "lease_upfront"), number(lease_month, "lease_month")
        ways.append(dict(way="lease", first=out(first), monthly=out(monthly), cost=later(first, monthly)))
    return dict(years=years, ways=[dict(w, cost=out(w["cost"])) for w in sorted(ways, key=lambda w: w["cost"])],
                notes=["Cost at the end of the period, after resale. A lease leaves you with nothing to sell", "Insurance, repairs and mileage limits are not counted"])


def _home(d):
    """The unrounded figures of one plan."""
    g = {k: Decimal(str(v)) for k, v in d.items() if k != "rent" and v is not None}
    get = lambda k: g.get(k, Decimal(0))  # noqa: E731
    borrowed, months = g["price"]-g["down"], int(g["years"])*12
    pay = payment(borrowed, g["rate_pct"], months)
    rent = manager = first_year = Decimal(0)
    for unit in d.get("rent") or ():
        kept = Decimal(str(unit["month"]))*(1-Decimal(str(unit.get("empty_pct", 0)))/100)
        fee = kept*Decimal(str(unit.get("manager_pct", 0)))/100
        rent, manager = rent+kept, manager+fee
        first_year += (kept-fee)*max(0, 13-int(unit.get("ready_month", 1)))
    running = get("tax_year")/12+get("insurance_year")/12+get("maintenance_year")/12+get("hoa_month")+get("utilities_month")
    net = pay+get("pmi_month")+running-rent+manager
    f = dict(loan=borrowed, payment=pay, running=running, rent=rent-manager, net_month=net, first_year_net=(pay+get("pmi_month")+running)*12-first_year,
             cash_in=g["down"]+get("closing")+get("renovation")+get("reserve"))
    f["cap_rate_pct"] = (rent-manager-running)*1200/(g["price"]+get("closing")+get("renovation")) if rent else None
    f["cash_on_cash_pct"] = -net*1200/f["cash_in"] if rent and f["cash_in"] else None
    f["interest_first_year"] = schedule(borrowed, g["rate_pct"], months)[0]["interest"] if borrowed else Decimal(0)
    f["interest_deduction"] = f["interest_first_year"]*g["tax_rate_pct"]/100 if "tax_rate_pct" in g else None
    f["depreciation_year"] = (g["price"]-g["land_value"])*g["rented_share_pct"]/100/Decimal("27.5") if {"land_value", "rented_share_pct"} <= set(g) else None
    if "horizon_years" in g:
        n = int(g["horizon_years"])
        paid = min(n*12, months)
        f["renovation_month"] = get("renovation")/(n*12)
        rate = g["rate_pct"]/1200
        owed = borrowed*(1+rate)**paid-pay*((1+rate)**paid-1)/rate if rate else borrowed-pay*paid
        f["owed_then"] = max(owed, Decimal(0))
        if "growth_pct" in g:
            f["value_then"] = g["price"]*(1+g["growth_pct"]/100)**n
            f["equity_then"] = f["value_then"]-f["owed_then"]
            if {"other_return_pct", "housing_now_month"} <= set(g):
                spent = f["first_year_net"]+sum((net if m <= months else net-pay)*1 for m in range(13, n*12+1))
                f["buying_then"] = f["equity_then"]+get("reserve")+g["housing_now_month"]*n*12-spent
                f["elsewhere_then"] = f["cash_in"]*(1+g["other_return_pct"]/100)**n
                f["difference_then"] = f["buying_then"]-f["elsewhere_then"]
    return f


def stresses(d):
    """The same plan with one thing worse."""
    cases = [("Loan rate 1 point higher", dict(rate_pct=d["rate_pct"]+1)), ("Loan rate 2 points higher", dict(rate_pct=d["rate_pct"]+2))]
    if d.get("rent"):
        for cut in (10, 20):
            cases.append((f"Rent {cut}% lower", dict(rent=[dict(u, month=float(Decimal(str(u["month"]))*(100-cut)/100)) for u in d["rent"]])))
        if any(u.get("empty_pct") for u in d["rent"]):
            cases.append(("Empty twice as long", dict(rent=[dict(u, empty_pct=min(100, 2*u.get("empty_pct", 0))) for u in d["rent"]])))
    if d.get("renovation"):
        cases.append(("Renovation costs 30% more", dict(renovation=float(Decimal(str(d["renovation"]))*Decimal("1.3")))))
    if d.get("growth_pct") is not None:
        cases += [(name, dict(growth_pct=v)) for name, v in (("The home gains no value", 0), ("The home loses 2% a year", -2)) if d["growth_pct"] > v]
    if d["price"]*0.02 > (d.get("maintenance_year") or 0):
        cases.append(("Upkeep is 2% of the price a year", dict(maintenance_year=d["price"]*0.02)))
    return cases


def home(d):
    """Costs, returns and stress cases of buying a home. What is not given is listed and counted as nothing."""
    require(isinstance(d, dict), "Give the plan as a JSON object")
    unknown = sorted(set(d)-set(HOME)-set(MAYBE)-set(CHOICE)-{"rent", "name"})
    require(not unknown, f"Not known: {', '.join(unknown)}. Use: {', '.join([*HOME, *MAYBE, *CHOICE, 'rent'])}")
    lacking = [f"{k} ({v})" for k, v in HOME.items() if d.get(k) is None]
    require(not lacking, "Still needed: "+", ".join(lacking))
    for k in [*HOME, *MAYBE, *CHOICE]:
        if d.get(k) is not None:
            number(d[k], k, -50 if k == "growth_pct" else 0, 100 if k.endswith("_pct") else None)
    whole(d["years"], "years", 1, 50)
    require(d["price"] > 0 and d["down"] <= d["price"], "The down payment cannot be above the price")
    if d.get("horizon_years") is not None:
        whole(d["horizon_years"], "horizon_years", 1, 60)
    for u in d.get("rent") or ():
        require(isinstance(u, dict) and set(u) <= {"name", "month", "empty_pct", "manager_pct", "ready_month"} and "month" in u, "Each rent needs `month`, and may have name, empty_pct, manager_pct and ready_month")
        number(u["month"], "rent"), number(u.get("empty_pct", 0), "empty_pct", 0, 100), number(u.get("manager_pct", 0), "manager_pct", 0, 100), whole(u.get("ready_month", 1), "ready_month", 1, 13)
    d = {k: v for k, v in d.items() if k != "name"}
    base = _home(d)
    key = "difference_then" if "difference_then" in base else "net_month"
    cases = []
    for name, change in stresses(d):
        f = _home(dict(d, **change))
        moved = f[key]-base[key] if key == "difference_then" else base[key]-f[key]
        if moved:
            cases.append(dict(case=name, net_month=out(f["net_month"]), **({"difference_then": out(f[key])} if key == "difference_then" else {}), worse_by=out(-moved), flips=(f[key] > 0) != (base[key] > 0)))
    notes = [f"Not given, counted as 0: {', '.join(MAYBE[k] for k in MAYBE if d.get(k) is None)}"] if any(d.get(k) is None for k in MAYBE) else []
    if "difference_then" not in base:
        notes.append("To compare with leaving the money elsewhere, give "+", ".join(f"{k} ({CHOICE[k]})" for k in ("horizon_years", "growth_pct", "other_return_pct", "housing_now_month") if d.get(k) is None))
    else:
        notes.append("Monthly differences are added up without interest. Selling costs and taxes on a sale are not counted")
    if base["depreciation_year"] is not None or base["interest_deduction"] is not None:
        notes.append("Tax figures only multiply what you gave. Whether you may deduct them is a question for a tax adviser")
    return dict(figures={k: out(v) for k, v in base.items() if v is not None}, stress=sorted(cases, key=lambda c: -c["worse_by"]), notes=notes)
