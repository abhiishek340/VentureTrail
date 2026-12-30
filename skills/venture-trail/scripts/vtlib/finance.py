"""Named, reproducible formulas.

Money is added with decimals and rounded half up to cents. Percentages are
given as 5 for 5%. When a result cannot be computed it is null and a note says
why. No default is ever substituted for a missing input.
"""
from decimal import ROUND_HALF_UP, Decimal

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
    require(isinstance(rows, list), "rows must come from a dataset")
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
