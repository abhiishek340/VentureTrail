"""Named, reproducible formulas.

Money is added with decimals and rounded half up to cents. Percentages are
given as 5 for 5%. When a result cannot be computed it is null and a note says
why. No default is ever substituted for a missing input.
"""
import math
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from statistics import NormalDist

from .values import date, is_number, is_text, require

FORMULAS = {}


def formula(purpose, text, required, optional=""):
    def register(run):
        FORMULAS[run.__name__] = dict(run=run, purpose=purpose, text=text, required=required.split(),
                                      optional=optional.split())
        return run
    return register


def calculate(name, inputs):
    require(name in FORMULAS, f"Unknown formula {name!r}. Use one of: {', '.join(FORMULAS)}")
    spec = FORMULAS[name]
    require(isinstance(inputs, dict), "Formula inputs must be an object")
    missing = [n for n in spec["required"] if inputs.get(n) is None]
    require(not missing, f"{name} needs: {', '.join(missing)}")
    extra = sorted(set(inputs)-set(spec["required"])-set(spec["optional"]))
    require(not extra, f"{name} does not use: {', '.join(extra)}")
    notes = []
    result = spec["run"](notes, **{k: v for k, v in inputs.items() if v is not None})
    return dict(result, formula=spec["text"], notes=notes)


def number(v, name, low=0, high=None):
    require(is_number(v), f"{name} must be a number")
    require(low is None or v >= low, f"{name} cannot be below {low}")
    require(high is None or v <= high, f"{name} cannot be above {high}")
    return Decimal(str(v))


def count(v, name):
    require(type(v) is int and v >= 0, f"{name} must be a whole number, zero or more")
    return Decimal(v)


def unit(v, name):
    require(is_text(v), f"Name the {name}")
    return v


def out(value, places=2):
    if value is None:
        return None
    rounded = value.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)
    return int(rounded) if rounded == rounded.to_integral_value() else float(rounded)


# Rows -------------------------------------------------------------------------

def _kept(rows, where, notes):
    require(isinstance(rows, list) and all(isinstance(r, dict) and isinstance(r.get("values"), dict) and "excluded" in r for r in rows),
            "rows must come from a dataset, each with values and excluded")
    require(where is None or isinstance(where, dict), "where must name columns and the value wanted in each")
    kept = [r["values"] for r in rows if r["excluded"] is None]
    if len(kept) < len(rows):
        notes.append(f"{len(rows)-len(kept)} of {len(rows)} rows are excluded, each with a reason in the dataset.")
    for column, wanted in (where or {}).items():
        require(all(column in r for r in kept), f"No column {column!r} in every row")
        kept = [r for r in kept if str(r[column]).strip().casefold() == str(wanted).strip().casefold()]
    return kept


@formula("Count rows that are not excluded", "number of rows where excluded is empty and every filter matches",
         "rows", "where")
def count_rows(notes, rows, where=None):
    return dict(value=len(_kept(rows, where, notes)))


@formula("Add up a column", "sum of a column over rows that are not excluded", "rows column unit", "where")
def sum_rows(notes, rows, column, unit, where=None):  # pylint: disable=redefined-outer-name
    total = Decimal(0)
    for r in _kept(rows, where, notes):
        text = str(r.get(column, "")).strip()
        try:
            amount = Decimal(text)
        except ArithmeticError:
            raise ValueError(f"{column} holds {text!r}, which is not a plain number") from None
        require(amount.is_finite(), f"{column} holds {text!r}, which is not a plain number")
        total += amount
    return dict(value=out(total), unit=unit)


# Market -----------------------------------------------------------------------

@formula("Annual revenue range for one segment", "accounts × reachable share × annual price, for each case",
         "currency low base high", "price_basis")
def market_range(notes, currency, low, base, high, price_basis=None):
    result = dict(currency=unit(currency, "currency"), period="year")
    previous = None
    for name, case in (("low", low), ("base", base), ("high", high)):
        require(isinstance(case, dict) and set(case) == {"accounts", "reach_pct", "annual_price"},
                f"{name} needs accounts, reach_pct and annual_price")
        reached = count(case["accounts"], f"{name} accounts")*number(case["reach_pct"], f"{name} reach_pct", 0, 100)/100
        revenue = reached*number(case["annual_price"], f"{name} annual_price")
        require(previous is None or revenue >= previous, f"{name} gives less revenue than the case below it")
        previous = revenue
        result[name] = dict(reachable_accounts=out(reached), annual_revenue=out(revenue))
    notes.append("Revenue before costs, refunds and churn. Reachable share is an assumption, not a forecast.")
    if not price_basis:
        notes.append("No basis was given for the price.")
    return result


# Cash -------------------------------------------------------------------------

@formula("Month-by-month cash", "opening cash + receipts − payments, month by month; simple runway = opening cash ÷ "
         "average monthly net burn without one-time items",
         "currency cash start receipts payments", "one_time downside_pct")
def runway(notes, currency, cash, start, receipts, payments, one_time=None, downside_pct=0):
    unit(currency, "currency")
    opening, first = number(cash, "cash"), date(start+"-01", "start (as YYYY-MM)")
    require(isinstance(receipts, list) and isinstance(payments, list) and receipts
            and len(receipts) == len(payments), "Give receipts and payments for the same months, at least one")
    months = len(receipts)
    one_time = one_time or [0]*months
    require(isinstance(one_time, list) and len(one_time) == months, "one_time needs one amount per month")
    got = [number(v, "receipts") for v in receipts]
    paid = [number(v, "payments") for v in payments]
    extra = [number(v, "one_time", None) for v in one_time]
    cut = number(downside_pct, "downside_pct", 0, 100)/100

    def scenario(share):
        balance, series, empty = opening, [], None
        for n in range(months):
            balance += got[n]*share-paid[n]+extra[n]
            label = month_name(first, n)
            series.append(dict(month=label, closing_cash=out(balance)))
            if balance < 0 and empty is None:
                empty = label
        burn = (sum(paid)-sum(got)*share)/months
        return dict(first_negative_month=empty, average_net_burn=out(burn),
                    simple_runway_months=out(opening/burn) if burn > 0 else None, months=series)
    result = dict(currency=currency, base=scenario(Decimal(1)))
    if cut:
        result["downside"] = scenario(1-cut)
    if any(extra):
        notes.append("One-time items move the monthly balance but are left out of simple runway.")
    if len(set(got)) > 1 and max(got) > 2*(sum(got)/months):
        notes.append("Receipts are uneven. Trust the month-by-month balance over simple runway.")
    if result["base"]["simple_runway_months"] is None:
        notes.append("Average receipts cover payments in this window, so simple runway is not defined.")
    if result["base"]["first_negative_month"] is None:
        notes.append(f"Cash stays at or above zero for the {months} months given. Nothing is known beyond them.")
    return result


def month_name(first, offset):
    year, month = divmod(first.year*12+first.month-1+offset, 12)
    return f"{year:04d}-{month+1:02d}"


# Customers --------------------------------------------------------------------

@formula("Customers still active by age of cohort", "active in month n ÷ customers in month 0; the overall figure "
         "weights cohorts by size and uses only cohorts old enough to have reached month n", "cohorts")
def retention(notes, cohorts):
    require(isinstance(cohorts, dict) and cohorts, "Give cohorts as start month → [active in month 0, 1, …]")
    table, longest = {}, 0
    for name in sorted(cohorts):
        date(name+"-01", "cohort (as YYYY-MM)")
        active = [count(v, f"{name} active") for v in cohorts[name]]
        require(active, f"{name} has no counts")
        if active[0] == 0:
            notes.append(f"{name} started with no customers, so it has no retention.")
            table[name] = dict(size=0, retained_pct=None)
            continue
        if max(active) > active[0]:
            notes.append(f"{name} grows after month 0. Check that returning customers are not counted as new.")
        table[name] = dict(size=int(active[0]), retained_pct=[out(v/active[0]*100, 1) for v in active])
        longest = max(longest, len(active))
    overall = []
    for age in range(longest):
        old = [c for c in cohorts.values() if len(c) > age and c[0]]
        overall.append(dict(month=age, cohorts=len(old), retained_pct=out(
            Decimal(sum(c[age] for c in old))/Decimal(sum(c[0] for c in old))*100, 1)))
    if overall and overall[-1]["cohorts"] < len(cohorts):
        notes.append("Later months rest on fewer cohorts. Compare them with care.")
    return dict(cohorts=table, overall=overall)


@formula("Contribution, acquisition cost, payback and lifetime value",
         "contribution = price − variable cost; acquisition cost = spend ÷ new customers; payback = acquisition cost ÷ "
         "contribution; lifetime value = contribution ÷ churn",
         "currency period price variable_cost churn_pct acquisition_spend new_customers", "horizon_periods")
def unit_economics(notes, currency, period, price, variable_cost, churn_pct, acquisition_spend, new_customers,
                   horizon_periods=None):
    contribution = number(price, "price")-number(variable_cost, "variable_cost")
    churn = number(churn_pct, "churn_pct", 0, 100)/100
    new, spend = count(new_customers, "new_customers"), number(acquisition_spend, "acquisition_spend")
    cac = spend/new if new else None
    if cac is None:
        notes.append("No new customers, so acquisition cost is not defined.")
    payback = life = capped = None
    if contribution <= 0:
        notes.append("Each customer loses money before acquisition cost, so there is no payback.")
    elif cac is not None:
        payback = cac/contribution
    if churn:
        life = contribution/churn
        notes.append("Lifetime value assumes churn stays constant forever.")
        if payback is not None and payback > 1/churn:
            notes.append("The average customer leaves before paying back their acquisition cost.")
    else:
        notes.append("No churn was recorded, so lifetime value is unknown, not unlimited. Set horizon_periods to "
                     "value a fixed span.")
    if horizon_periods is not None:
        span = count(horizon_periods, "horizon_periods")
        kept = sum((1-churn)**n for n in range(int(min(span, 600))))
        require(span <= 600, "horizon_periods is limited to 600")
        capped = contribution*kept
    ratio = life/cac if life is not None and cac else None
    return dict(currency=unit(currency, "currency"), period=unit(period, "period"), contribution=out(contribution),
                acquisition_cost=out(cac), payback_periods=out(payback), lifetime_value=out(life),
                lifetime_to_acquisition=out(ratio), horizon_value=out(capped))


# Price and revenue ------------------------------------------------------------

@formula("Purchases at each tested price", "conversion = bought ÷ offered; revenue per 100 offers = price × conversion × 100",
         "currency points", "variable_cost")
def price_sensitivity(notes, currency, points, variable_cost=0):
    cost = number(variable_cost, "variable_cost")
    require(isinstance(points, list) and points, "Give at least one tested price")
    table = []
    for p in points:
        require(isinstance(p, dict) and set(p) == {"price", "offered", "bought"},
                "Each point needs price, offered and bought")
        price, offered, bought = number(p["price"], "price"), count(p["offered"], "offered"), count(p["bought"], "bought")
        require(bought <= offered, "More purchases than offers. Count one offer per buyer.")
        rate = bought/offered if offered else None
        table.append(dict(price=out(price), offered=int(offered), conversion_pct=out(rate*100, 1) if offered else None,
                          revenue_per_100=out(price*rate*100) if offered else None,
                          contribution_per_100=out((price-cost)*rate*100) if offered else None))
    table.sort(key=lambda r: r["price"])
    require(len({r["price"] for r in table}) == len(table), "Combine results that share a price")
    known = [r for r in table if r["offered"]]
    if len(known) < len(table):
        notes.append("A price that nobody was offered has no result.")
    if any(r["offered"] < 30 for r in known):
        notes.append("Fewer than 30 offers at some price. Differences between prices may be chance.")
    if any(b["conversion_pct"] > a["conversion_pct"] for a, b in zip(known, known[1:])):
        notes.append("Conversion rises with price somewhere. Check that the groups were comparable.")
    best = max(known, key=lambda r: r["contribution_per_100"]) if len(known) > 1 else None
    return dict(currency=unit(currency, "currency"), points=table, highest_contribution_price=best and best["price"])


@formula("Recurring and one-time revenue after refunds",
         "net = gross − refunds for each kind; annualised = net recurring × periods per year",
         "currency period periods_per_year recurring one_time", "recurring_refunds one_time_refunds")
def net_revenue(notes, currency, period, periods_per_year, recurring, one_time, recurring_refunds=0, one_time_refunds=0):
    steady = number(recurring, "recurring")-number(recurring_refunds, "recurring_refunds")
    single = number(one_time, "one_time")-number(one_time_refunds, "one_time_refunds")
    periods = count(periods_per_year, "periods_per_year")
    require(periods > 0, "periods_per_year must be at least 1")
    total = steady+single
    if single > 0:
        notes.append("One-time revenue is not annualised.")
    if steady < 0 or single < 0:
        notes.append("Refunds exceed sales in this period. They may belong to an earlier one.")
    if periods > 1:
        notes.append("The annualised figure repeats one period and assumes no growth, churn or season.")
    return dict(currency=unit(currency, "currency"), period=unit(period, "period"), net_recurring=out(steady),
                net_one_time=out(single), net_total=out(total),
                recurring_share_pct=out(steady/total*100, 1) if total > 0 and steady >= 0 and single >= 0 else None,
                annualised_recurring=out(steady*periods))


# Growth, sales and tests ---------------------------------------------------------

def ratio(top, bottom, notes, why, times=100):
    """top/bottom, or None with a reason when the bottom is zero."""
    if bottom == 0:
        notes.append(why)
        return None
    return out(top/bottom*times, 1 if times == 100 else 2)


@formula("Monthly recurring revenue from start to end, with retention", "end = start + new + expansion − contraction − churned", "currency start new expansion contraction churned")
def mrr_bridge(notes, currency, start, new, expansion, contraction, churned):
    unit(currency, "currency")
    s, n, e, c, x = (number(v, k) for v, k in ((start, "start"), (new, "new"), (expansion, "expansion"), (contraction, "contraction"), (churned, "churned")))
    require(c+x <= s, "Contraction and churn cannot be larger than the revenue at the start")
    why = "There was no revenue at the start, so retention and growth cannot be calculated"
    return dict(currency=currency, end=out(s+n+e-c-x), gross_retention_pct=ratio(s-c-x, s, notes, why), net_retention_pct=ratio(s+e-c-x, s, notes, why) if s else None,
                growth_pct=ratio(n+e-c-x, s, notes, why) if s else None)


@formula("Units and revenue at which costs are covered", "units = fixed cost ÷ (price − variable cost), rounded up", "currency fixed_cost price variable_cost")
def break_even(notes, currency, fixed_cost, price, variable_cost):
    unit(currency, "currency")
    f, p, v = number(fixed_cost, "fixed_cost"), number(price, "price"), number(variable_cost, "variable_cost")
    margin = p-v
    if margin <= 0:
        notes.append("Each sale loses money or earns nothing, so no volume covers the fixed cost")
        return dict(currency=currency, margin=out(margin), units=None, revenue=None)
    units = (f/margin).to_integral_value(ROUND_CEILING)
    return dict(currency=currency, margin=out(margin), units=int(units), revenue=out(units*p))


@formula("Money burned for each unit of new recurring revenue", "net burn ÷ net new annual recurring revenue", "currency net_burn net_new_arr")
def burn_multiple(notes, currency, net_burn, net_new_arr):
    unit(currency, "currency")
    burn, arr = number(net_burn, "net_burn", None), number(net_new_arr, "net_new_arr", None)
    if burn <= 0:
        notes.append("Cash did not fall, so there is no burn to compare")
        return dict(value=None)
    if arr <= 0:
        notes.append("Recurring revenue did not grow, so the money bought no growth")
        return dict(value=None)
    return dict(value=out(burn/arr))


@formula("Plan against actual, line by line", "difference = actual − plan; percent of plan", "currency lines")
def budget_variance(notes, currency, lines):
    """Each line: {"name", "plan", "actual", "kind": "income" or "cost"}."""
    unit(currency, "currency")
    require(isinstance(lines, list) and lines, "Give at least one line")
    found, total = [], {"income": Decimal(0), "cost": Decimal(0)}
    for line in lines:
        require(isinstance(line, dict) and set(line) == {"name", "plan", "actual", "kind"} and line["kind"] in total, "Each line needs name, plan, actual and kind (income or cost)")
        plan, actual = number(line["plan"], "plan"), number(line["actual"], "actual")
        better = actual >= plan if line["kind"] == "income" else actual <= plan
        found.append(dict(name=unit(line["name"], "line"), difference=out(actual-plan), pct=ratio(actual-plan, plan, notes, f"{line['name']} had no plan, so there is no percentage"),
                          effect="as planned" if actual == plan else "better" if better else "worse"))
        total[line["kind"]] += actual-plan
    return dict(currency=currency, lines=found, result_difference=out(total["income"]-total["cost"]))


@formula("How many people reach each step", "step ÷ step before, and step ÷ first step", "steps")
def funnel(notes, steps):
    """Steps in order: {"name", "people"}. Everyone in a step has to have been in the one before."""
    require(isinstance(steps, list) and len(steps) > 1, "Give at least two steps")
    require(all(isinstance(s, dict) and set(s) == {"name", "people"} for s in steps), "Each step needs name and people")
    people = [count(s["people"], "people") for s in steps]
    require(all(b <= a for a, b in zip(people, people[1:])), "A step cannot have more people than the one before it")
    found = [dict(name=s["name"], people=int(n), of_previous_pct=ratio(n, people[i-1], notes, f"Nobody reached the step before {s['name']}") if i else None,
                  of_first_pct=ratio(n, people[0], notes, "Nobody entered") if people[0] else None) for i, (s, n) in enumerate(zip(steps, people))]
    lost = [(people[i-1]-people[i], steps[i]["name"]) for i in range(1, len(steps))]
    return dict(steps=found, largest_loss=max(lost, key=lambda x: x[0])[1] if max(lost)[0] else None)


@formula("People needed per variant for a test of two rates", "two-sided z test of proportions, normal approximation", "baseline_pct smallest_change_points", "confidence_pct power_pct")
def ab_sample_size(notes, baseline_pct, smallest_change_points, confidence_pct=95, power_pct=80):
    """`smallest_change_points` is in points: 2 means from 10% to 12%, not to 10.2%."""
    base, lift = float(number(baseline_pct, "baseline_pct", 0, 100))/100, float(number(smallest_change_points, "smallest_change_points", None))/100
    conf, power = float(number(confidence_pct, "confidence_pct", 50, 99.99))/100, float(number(power_pct, "power_pct", 50, 99.99))/100
    new = base+lift
    require(0 < base < 1 and 0 < new < 1 and lift, "The rate before and after has to be above 0% and below 100%, and they must differ")
    z = NormalDist().inv_cdf
    mean = (base+new)/2
    top = z(1-(1-conf)/2)*(2*mean*(1-mean))**.5+z(power)*(base*(1-base)+new*(1-new))**.5
    notes.append("Fix this number before the test starts and look at the result once, when it is reached")
    return dict(per_variant=math.ceil(top**2/(new-base)**2), from_pct=round(base*100, 3), to_pct=round(new*100, 3))


@formula("Did two variants really differ?", "difference of two proportions with a confidence interval, normal approximation", "a_people a_conversions b_people b_conversions", "confidence_pct planned_per_variant")
def ab_result(notes, a_people, a_conversions, b_people, b_conversions, confidence_pct=95, planned_per_variant=None):
    na, xa, nb, xb = (float(count(v, k)) for v, k in ((a_people, "a_people"), (a_conversions, "a_conversions"), (b_people, "b_people"), (b_conversions, "b_conversions")))
    require(na and nb and xa <= na and xb <= nb, "Both variants need people, and conversions cannot exceed them")
    conf = float(number(confidence_pct, "confidence_pct", 50, 99.99))/100
    pa, pb = xa/na, xb/nb
    pooled = (xa+xb)/(na+nb)
    spread, around = (pa*(1-pa)/na+pb*(1-pb)/nb)**.5, (pooled*(1-pooled)*(1/na+1/nb))**.5
    p = 2*(1-NormalDist().cdf(abs(pb-pa)/around)) if around else 1.0
    half = NormalDist().inv_cdf(1-(1-conf)/2)*spread
    small = min(xa, na-xa, xb, nb-xb) < 5
    early = planned_per_variant is not None and min(na, nb) < float(count(planned_per_variant, "planned_per_variant"))
    skew = 2*(1-NormalDist().cdf(abs(na-nb)/(na+nb)**.5)) < .001
    notes += ["Too few conversions for this method"] if small else []
    notes += ["The planned number of people is not reached. Do not decide yet"] if early else []
    notes += ["The groups differ in size more than chance explains. Check how people were assigned before believing any result"] if skew else []
    clear = p < 1-conf and not (small or early or skew)
    return dict(a_pct=round(pa*100, 3), b_pct=round(pb*100, 3), difference_points=round((pb-pa)*100, 3), low_points=round((pb-pa-half)*100, 3), high_points=round((pb-pa+half)*100, 3), p_value=round(p, 5),
                verdict="B is better" if clear and pb > pa else "A is better" if clear else "no clear difference")


@formula("Ownership after a funding round", "new share = raise ÷ (pre-money + raise); a pool added before the round dilutes only the earlier holders", "currency pre_money raise holders", "pool_pct")
def dilution(notes, currency, pre_money, holders, pool_pct=0, **more):
    unit(currency, "currency")
    amount, pre, pool = number(more.pop("raise"), "raise"), number(pre_money, "pre_money"), number(pool_pct, "pool_pct", 0, 99)
    require(pre > 0, "The pre-money value must be above zero")
    require(isinstance(holders, list) and holders and all(isinstance(h, dict) and set(h) == {"name", "pct"} for h in holders), "Each holder needs name and pct")
    shares = [number(h["pct"], "pct", 0, 100) for h in holders]
    require(sum(shares) == 100, f"The holders add up to {out(sum(shares))}%, not 100%")
    post = pre+amount
    new = amount/post*100
    require(new+pool < 100, "The new investors and the pool leave nothing for the others")
    keep = (100-new-pool)/100
    notes.append("Notes, SAFEs, preferences and later rounds are not included. Have a lawyer check the real terms")
    return dict(currency=currency, post_money=out(post), holders=[dict(name=h["name"], before_pct=out(s), after_pct=out(s*keep)) for h, s in zip(holders, shares)]
                + ([dict(name="New option pool", before_pct=0, after_pct=out(pool))] if pool else [])+[dict(name="New investors", before_pct=0, after_pct=out(new))])


@formula("What open deals are worth and whether they cover the target", "weighted = Σ amount × chance; coverage = open ÷ target", "currency deals target")
def pipeline(notes, currency, deals, target):
    unit(currency, "currency")
    require(isinstance(deals, list) and all(isinstance(d, dict) and set(d) == {"name", "amount", "chance_pct"} for d in deals), "Each deal needs name, amount and chance_pct")
    open_, weighted, goal = Decimal(0), Decimal(0), number(target, "target")
    for d in deals:
        amount = number(d["amount"], "amount")
        open_ += amount
        weighted += amount*number(d["chance_pct"], "chance_pct", 0, 100)/100
    notes.append("Chances are judgements unless they come from your own past deals")
    return dict(currency=currency, open=out(open_), weighted=out(weighted), coverage=ratio(open_, goal, notes, "The target is zero, so coverage has no meaning", 1), gap=out(max(Decimal(0), goal-weighted)))


@formula("Is an investment worth it?", "present value = Σ flow ÷ (1 + rate) ^ year; payback from undiscounted flows", "currency cost yearly_flows rate_pct")
def investment(notes, currency, cost, yearly_flows, rate_pct):
    unit(currency, "currency")
    price, rate = number(cost, "cost"), number(rate_pct, "rate_pct", 0, 1000)/100
    require(isinstance(yearly_flows, list) and yearly_flows, "Give at least one yearly flow")
    flows = [number(f, "yearly flow", None) for f in yearly_flows]
    value, left, payback = -price, price, None
    for year, flow in enumerate(flows, 1):
        value += flow/(1+rate)**year
        if payback is None and flow > 0 and left-flow <= 0:
            payback = year-1+left/flow
        left -= flow
    if payback is None:
        notes.append("The flows never add up to the cost")
    return dict(currency=currency, net_present_value=out(value), payback_years=out(payback, 1) if payback is not None else None)


# One complete set of inputs per formula, with invented round numbers. The browser builds its forms from their shape. ----

EXAMPLES = dict(
    runway=dict(currency="USD", cash=18000, start="2026-01", receipts=[1000, 1500, 2000], payments=[3000, 3000, 3200], one_time=[0, -500, 0], downside_pct=50),
    break_even=dict(currency="USD", fixed_cost=5000, price=50, variable_cost=10),
    unit_economics=dict(currency="USD", period="month", price=50, variable_cost=10, churn_pct=5, acquisition_spend=2000, new_customers=20),
    mrr_bridge=dict(currency="USD", start=10000, new=1500, expansion=400, contraction=200, churned=500),
    net_revenue=dict(currency="USD", period="month", periods_per_year=12, recurring=4000, one_time=600, recurring_refunds=100, one_time_refunds=0),
    burn_multiple=dict(currency="USD", net_burn=60000, net_new_arr=40000),
    budget_variance=dict(currency="USD", lines=[dict(name="Subscriptions", plan=5000, actual=4600, kind="income"), dict(name="Hosting", plan=400, actual=450, kind="cost")]),
    price_sensitivity=dict(currency="USD", points=[dict(price=20, offered=40, bought=12), dict(price=30, offered=40, bought=9)], variable_cost=5),
    market_range=dict(currency="USD", low=dict(accounts=200, reach_pct=5, annual_price=240), base=dict(accounts=200, reach_pct=12, annual_price=240), high=dict(accounts=200, reach_pct=20, annual_price=300)),
    retention=dict(cohorts={"2026-01": [40, 30, 26], "2026-02": [50, 41]}),
    funnel=dict(steps=[dict(name="Visited", people=1000), dict(name="Signed up", people=120), dict(name="Paid", people=18)]),
    ab_sample_size=dict(baseline_pct=10, smallest_change_points=2, confidence_pct=95, power_pct=80),
    ab_result=dict(a_people=1000, a_conversions=100, b_people=1000, b_conversions=125, confidence_pct=95),
    pipeline=dict(currency="USD", deals=[dict(name="Alder Falls", amount=2400, chance_pct=60), dict(name="Birch Bay", amount=1200, chance_pct=25)], target=5000),
    dilution={"currency": "USD", "pre_money": 4000000, "raise": 1000000, "holders": [dict(name="Founders", pct=90), dict(name="Early team", pct=10)], "pool_pct": 10},
    investment=dict(currency="USD", cost=10000, yearly_flows=[4000, 5000, 5000], rate_pct=10),
)
