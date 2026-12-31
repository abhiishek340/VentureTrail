"""Company cash from bank exports: month ends that agree to the cent, categories, usual mistakes, and a forecast.

The method, the categories, the list of mistakes and the forecast layout come from makerskills:
  Repository: https://github.com/coreyhaines31/makerskills  Commit: d1ca17e61d017b2c68570e7b5261546efcda88d2
  Files: skills/company-cfo/references/eom-cash-methodology.md, traps.md, categorization.md, scenario-projector.md
  MIT License. Copyright (c) 2026 Corey Haines. The full text is in licenses/makerskills/LICENSE.
Changed for VentureTrail: written as code over CSV files. It never connects to a bank.
"""
import collections
import csv
import datetime as dt
from decimal import Decimal, InvalidOperation
import io
import re

from ..finance import number, out
from ..values import require

FIELDS = ("date", "amount", "description", "account", "category", "kind", "currency", "status", "id")
GUESS = {"date": ("date", "posted date", "posted_date", "posting date", "transaction date"), "amount": ("amount", "source_amount", "source amount"), "description": ("description", "name", "memo", "details", "payee", "counterparty"),
         "account": ("account", "account name", "account_name"), "category": ("category",), "kind": ("kind", "type", "transaction type"), "currency": ("currency", "source_currency"), "status": ("status", "state"), "id": ("id", "transaction id", "transaction_id", "reference")}
RULES = {
    "distributions": ["owner draw", "distribution", "member draw"],
    "team": ["payroll", "gusto", "deel", "rippling", "justworks", "salary"],
    "software": ["github", "google workspace", "gsuite", "amazon web services", "aws", "slack", "notion", "figma", "vercel", "openai", "anthropic", "atlassian", "linear"],
    "reimbursements": ["reimbursement", "expensify"],
    "benefits": ["401k", "guideline", "vestwell", "human interest", "health insurance", "dental", "vision plan"],
    "advertising": ["google ads", "facebook ads", "facebk", "meta ads", "linkedin ads"],
}
PAYOUTS = {"monthly": 1, "weekly": 4, "daily": 30}  # The part of a month's income still missing at the lowest point.


def amount(text):
    """A signed amount. Commas may only group thousands; anything else is refused, never guessed."""
    raw, t = text, str(text).strip().replace("\u2212", "-")
    minus = t.startswith("(") and t.endswith(")") or t.lstrip("$\u20ac\u00a3 ").startswith("-") or t.startswith("-")
    t = re.sub(r"[()$\u20ac\u00a3\s+-]", "", t)
    require(re.fullmatch(r"\d+(?:\.\d+)?|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\.\d+", t), f"{raw!r} is not an amount like -1,234.50")
    try:
        value = Decimal(t.replace(",", ""))
    except InvalidOperation:
        raise ValueError(f"{raw!r} is not an amount") from None
    return -value if minus else value


def when(text, order):
    text = str(text).strip()
    try:
        if re.match(r"\d{4}-\d{2}-\d{2}", text):
            return dt.date.fromisoformat(text[:10])
        a, b, y = (int(x) for x in re.split(r"[/.-]", text))
        require(order in ("mdy", "dmy"), f"{text!r} can be read two ways. Say --dates mdy or --dates dmy")
        return dt.date(y+2000 if y < 100 else y, *((a, b) if order == "mdy" else (b, a)))
    except (TypeError, ValueError) as error:
        raise ValueError(str(error) if "--dates" in str(error) else f"{text!r} is not a date") from None


def read(text, columns=None, order=None):
    """Transactions from a CSV export, and notes on what was left out."""
    table = csv.DictReader(io.StringIO(text))
    heads = {h.strip().lower(): h for h in table.fieldnames or () if h}
    chosen = {}
    for field in FIELDS:
        want = (columns or {}).get(field)
        require(not want or want.strip().lower() in heads, f"There is no column {want!r}. The file has: {', '.join(heads.values())}")
        name = want.strip().lower() if want else next((g for g in GUESS[field] if g in heads), None)
        if name:
            chosen[field] = heads[name]
    for field in ("date", "amount"):
        require(field in chosen, f"Which column is the {field}? Say --column {field}=NAME. The file has: {', '.join(heads.values())}")
    rows, waiting, notes = [], 0, []
    for n, line in enumerate(table, 2):
        if not any((v or "").strip() for v in line.values() if isinstance(v, str)):
            continue
        row = {f: (line.get(c) or "").strip() for f, c in chosen.items()}
        if row.get("status", "").lower() in ("pending", "failed", "cancelled", "canceled"):
            waiting += 1
            continue
        try:
            row.update(line=n, date=when(row["date"], order), amount=amount(row["amount"]), account=row.get("account") or "account", description=" ".join(row.get("description", "").split()))
        except ValueError as error:
            raise ValueError(f"Line {n}: {error}") from None
        rows.append(row)
    require(rows, "There are no booked transactions in this file")
    money = sorted({r["currency"].upper() for r in rows if r.get("currency")})
    require(len(money) < 2, f"The amounts are in {', '.join(money)} and cannot be added. Export the amount in your own currency, or split the file")
    if waiting:
        notes.append(f"{waiting} transactions that are not booked were left out")
    return rows, notes, money[0] if money else None


def transfers(rows, days=3):
    """Lines that only move money between your own accounts: named so, or an equal pair within a few days."""
    own = {r["line"] for r in rows if re.search(r"internal[ _-]?transfer", (r.get("kind", "")+" "+r["description"]).lower().replace("internaltransfer", "internal transfer"))}
    paired, back = [], collections.defaultdict(list)
    for r in rows:
        if r["amount"] > 0 and r["line"] not in own:
            back[r["amount"]].append(r)
    for r in rows:
        if r["amount"] < 0 and r["line"] not in own:
            hit = next((p for p in back[-r["amount"]] if p["account"] != r["account"] and abs((p["date"]-r["date"]).days) <= days), None)
            if hit:
                back[-r["amount"]].remove(hit)
                paired.append((r["line"], hit["line"]))
    return own, paired


def sort_out(row, rules):
    """The category of a line and whether a person should look at it."""
    if row.get("category"):
        return row["category"].lower(), None
    name = " "+re.sub(r"[^a-z0-9]+", " ", row["description"].lower())+" "
    hits = [c for c, words in rules.items() if any(" "+re.sub(r"[^a-z0-9]+", " ", w.lower()).strip()+" " in name for w in words)]
    return (hits[0], None) if len(hits) == 1 else ("other", "fits "+" and ".join(hits) if hits else "no rule fits")


def close(rows, balances, opening=None, cards=(), rules=None, month=None, partners=None):
    """Month ends by adding up every transaction. Refuses when they do not agree with the bank's balance of today."""
    names, opening, rules = sorted({r["account"] for r in rows}), opening or {}, rules or RULES
    for given, what in ((balances, "--balance"), (opening, "--opening"), (cards, "--card")):
        odd = [n for n in given if n not in names]
        require(not odd, f"{what}: there is no account {', '.join(odd)}. The file has: {', '.join(names)}")
    held = [n for n in names if n not in cards]
    require(held, "Every account is a card, so there is no cash to count")
    lacking = [n for n in held if n not in balances]
    require(not lacking, "Give the bank's balance after the last transaction for: "+", ".join(lacking))
    kept = sorted((r for r in rows if r["account"] in held), key=lambda r: (r["date"], r["line"]))
    accounts, wrong = [], []
    for n in held:
        total = opening.get(n, Decimal(0))+sum(r["amount"] for r in kept if r["account"] == n)
        accounts.append(dict(account=n, added_up=out(total), bank=out(balances[n]), difference=out(balances[n]-total)))
        if total != balances[n]:
            wrong.append(f"{n} adds up to {total:,.2f}, the bank says {balances[n]:,.2f}, difference {balances[n]-total:,.2f}")
    require(not wrong, "Stopped, because no month end can be trusted: "+"; ".join(wrong)+". Look for a cut-off export, a missing account, or a balance from before the first line (--opening). Do not work backwards from today's balance")
    own, paired = transfers(kept)
    moved, months = own | {x for pair in paired for x in pair}, {}
    cash, review, traps = sum(opening.values(), Decimal(0)), [], []
    for r in kept:
        key = r["date"].strftime("%Y-%m")
        m = months.setdefault(key, dict(month=key, start=cash, money_in=Decimal(0), money_out=Decimal(0), end=cash, categories=collections.defaultdict(Decimal), draws=0))
        cash += r["amount"]
        m["end"] = cash
        if r["line"] in moved:
            continue
        if r["amount"] > 0:
            m["money_in"] += r["amount"]
            continue
        category, why = sort_out(r, rules)
        m["money_out"] -= r["amount"]
        m["categories"][category] -= r["amount"]
        m["draws"] += category == "distributions"
        if why:
            review.append(dict(line=r["line"], date=r["date"].isoformat(), amount=out(r["amount"]), description=r["description"], why=why))
    order = sorted(months)
    month = month or order[-1]
    require(month in months, f"There are no transactions in {month}. The file covers {order[0]} to {order[-1]}")
    at = order.index(month)
    # Mistakes that come back every month.
    if cards:
        traps.append(f"Card accounts were left out ({', '.join(cards)}). Only the payment to the card leaves your cash")
    elif any(re.search(r"credit card|card autopay|card payment", r["description"].lower()) for r in kept):
        traps.append("There are payments to a card. If an account in this file is that card, name it with --card, or its purchases count twice")
    if paired:
        traps.append(f"{len(paired)} pairs look like moves between your own accounts and are not counted as income or cost: lines "+", ".join(f"{a}+{b}" for a, b in paired[:8]))
    if own:
        traps.append(f"{len(own)} lines marked as internal transfers are not counted as income or cost")
    same = collections.defaultdict(list)
    for r in kept:
        same[(r["date"], r["amount"], r["description"], r["account"])].append(r)
    for (day, value, text, _), many in same.items():
        ids = [r.get("id") for r in many]
        if len(many) > 1 and not (all(ids) and len(set(ids)) == len(ids)):
            traps.append(f"Lines {', '.join(str(r['line']) for r in many)} are the same: {day} {value:,.2f} {text}. One payment or several?")
    if partners is not None and months[month]["draws"] != partners:
        traps.append(f"{months[month]['draws']} distributions in {month}, {partners} expected. Ask who is missing, do not guess")
    drift, before = [], [months[k] for k in order[max(0, at-3):at]]
    if len(before) == 3:
        for c in sorted({c for m in [*before, months[month]] for c in m["categories"]}):
            usual, now = sum(m["categories"].get(c, Decimal(0)) for m in before)/3, months[month]["categories"].get(c, Decimal(0))
            if abs(now-usual) > max(usual/4, Decimal(100)):
                drift.append(dict(category=c, usual=out(usual), now=out(now), change=out(now-usual)))
    return dict(month=month, accounts=accounts, review=[r for r in review if r["date"].startswith(month)], traps=traps, drift=drift, drift_checked=len(before) == 3,
                months=[dict(m, start=out(m["start"]), money_in=out(m["money_in"]), money_out=out(m["money_out"]), end=out(m["end"]), change=out(m["end"]-m["start"]), categories={c: out(v) for c, v in sorted(m["categories"].items())})
                        for m in (months[k] for k in order)])


# Forecast ---------------------------------------------------------------------

PLAN = {"cash", "rest_in", "rest_out", "revenue", "fee_pct", "growth_pct", "expenses", "payouts", "floor", "months", "scenarios"}
CHANGE = {"from", "to", "revenue", "revenue_pct", "growth_pct", "expenses", "expenses_pct", "once_in", "once_out"}


def _run(plan, changes):
    cash, fee = number(plan["cash"], "cash", None), 1-number(plan.get("fee_pct", 0), "fee_pct", 0, 100)/100
    first_in, first_out = number(plan.get("rest_in", 0), "rest_in"), number(plan.get("rest_out", 0), "rest_out")
    floor, part = number(plan.get("floor", 0), "floor"), PAYOUTS[plan.get("payouts", "monthly")]
    level, rows = number(plan["revenue"], "revenue"), [dict(month=1, start=cash, revenue=first_in, expenses=first_out, end=cash+first_in-first_out, low=cash-first_out)]
    for n in range(2, plan.get("months", 7)+1):
        active = [c for c in changes if c.get("from", 2) <= n <= c.get("to", 999)]
        growth = number(plan.get("growth_pct", 0), "growth_pct", -100)+sum(number(c.get("growth_pct", 0), "growth_pct", None) for c in active)
        if n > 2 or any("growth_pct" in c for c in active):
            level = max(level*(1+growth/100), Decimal(0))
        gain, cost = level, {k: number(v, k) for k, v in plan["expenses"].items()}
        once_in = once_out = Decimal(0)
        for c in active:
            gain = gain*(1+number(c.get("revenue_pct", 0), "revenue_pct", -100)/100)+number(c.get("revenue", 0), "revenue", None)
            for k, v in (c.get("expenses_pct") or {}).items():
                require(k in cost, f"There is no expense {k!r} to change")
                cost[k] *= 1+number(v, k, -100)/100
            for k, v in (c.get("expenses") or {}).items():
                cost[k] = cost.get(k, Decimal(0))+number(v, k, None)
            if n == c.get("from", 2):
                once_in, once_out = once_in+number(c.get("once_in", 0), "once_in"), once_out+number(c.get("once_out", 0), "once_out")
        start, regular = rows[-1]["end"], max(gain, Decimal(0))*fee
        paid = sum(cost.values())+once_out
        end = start+regular+once_in-paid
        rows.append(dict(month=n, start=start, revenue=regular+once_in, expenses=paid, end=end, low=min(start, end, end-regular/part)))
    for r in rows:
        r["state"] = "BREACH" if r["low"] < floor or r["low"] < 0 else "WATCH" if r["low"] < floor*Decimal("1.2") else "OK"
    return rows


def forecast(plan):
    """Cash month by month for the plan as it is and for each scenario. The floor is held against the lowest point, not the month end."""
    require(isinstance(plan, dict) and set(plan) <= PLAN, f"Use only: {', '.join(sorted(PLAN))}")
    require({"cash", "revenue", "expenses"} <= set(plan) and isinstance(plan["expenses"], dict) and plan["expenses"], "The plan needs cash, revenue (a month) and expenses (a month, by category)")
    require(plan.get("payouts", "monthly") in PAYOUTS, "payouts is monthly, weekly or daily")
    require(type(plan.get("months", 7)) is int and 2 <= plan.get("months", 7) <= 36, "months is a whole number from 2 to 36")
    scenarios, result = plan.get("scenarios") or {}, []
    require(isinstance(scenarios, dict), "scenarios is an object: a name, then a list of changes")
    for name, changes in [("as planned", []), *scenarios.items()]:
        changes = changes if isinstance(changes, list) else [changes]
        for c in changes:
            require(isinstance(c, dict) and set(c) <= CHANGE and all(type(c[k]) is int and c[k] >= 2 for k in ("from", "to") if k in c), f"{name}: a change uses {', '.join(sorted(CHANGE))}. Months count from 2; month 1 is the rest of this month")
        rows = _run(plan, changes)
        worst = min(rows, key=lambda r: r["low"])
        result.append(dict(scenario=name, lowest=out(worst["low"]), lowest_month=worst["month"], end=out(rows[-1]["end"]), first_breach=next((r["month"] for r in rows if r["state"] == "BREACH"), None),
                           months=[{k: out(v) if isinstance(v, Decimal) else v for k, v in r.items()} for r in rows]))
    notes = ["Month 1 is the rest of this month"] if plan.get("rest_in") is not None and plan.get("rest_out") is not None else ["Month 1 is the rest of this month. rest_in or rest_out was not given and counts as 0"]
    return dict(floor=plan.get("floor", 0), scenarios=result, notes=notes+(["No floor was given, so only a balance below zero counts as a breach"] if not plan.get("floor") else []))
