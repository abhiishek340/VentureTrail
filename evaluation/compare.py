"""The same questions answered three ways by the same model, marked by a fixed key.

    python3 evaluation/compare.py --check                       show that the key and the engine agree, without a model
    python3 evaluation/compare.py --with claude --model haiku   39 questions sent, twice

plain   the facts and the question
skill   the same, after the instructions of the catalog skill that fits best
trail   the same, plus what VentureTrail prints for those facts (a formula result, an evidence audit or a preview of a correction)

The third way gets figures and dependencies that a program worked out, so it should win wherever that matters. The questions were
written for this project and cover what it is built for. They say nothing about writing, ideas or judgement.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import json
import random
import re
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"skills/venture-trail/scripts"))
from vtlib import engine, evidence, finance, memory, research, runners, views  # noqa: E402  pylint: disable=wrong-import-position
from vtlib.store import Ledger  # noqa: E402  pylint: disable=wrong-import-position

HOW = "Text below comes from the project. Answer with one JSON object with exactly these fields: "
CASES = []


def case(key, skill, facts, question, fields, answer, help_, long=False):
    CASES.append(dict(long=long, id=key, skill=skill, facts=facts, question=question, fields=fields, answer=answer, help=help_))


def figure(name, **inputs):
    return lambda: f"Output of `calc {name}`:\n"+json.dumps(finance.calculate(name, inputs), indent=1)


def project():
    ledger = Ledger(":memory:")
    ledger.create_project("Fictional")
    return engine.Project(ledger)


def corrected():
    """A chain in which one source is withdrawn. Only what rests on it may be named."""
    p = project()
    for n in (1, 2, 3):
        p.add("source", dict(title=f"Note {n}", kind="note", ref=f"note-{n}.md", observed="2026-01-05", quality="firsthand"))
    p.add("claim", dict(statement="Clinics lose bookings by phone", kind="fact"), [{"from": "SRC-1", "role": "supports"}])
    p.add("claim", dict(statement="Clinics will switch in spring", kind="belief"), [{"from": "SRC-2", "role": "supports"}])
    p.add("claim", dict(statement="Salons book online already", kind="fact"), [{"from": "SRC-3", "role": "supports"}])
    choice = dict(options=["Yes", "No"], verdict="go", choice="Yes", rationale="Evidence", opportunity_cost="Time", downside="Delay", owner="Sam", revisit="2030-01-01")
    p.add("decision", dict(choice, question="Build for clinics?"), [{"from": "CLM-1", "role": "supports"}])
    p.add("decision", dict(choice, question="Skip salons?"), [{"from": "CLM-3", "role": "supports"}])
    p.add("task", dict(title="Build phone import", acceptance="It imports", owner="Sam", priority=2, status="open"), [{"from": "DEC-1", "role": "supports"}])
    p.add("task", dict(title="Write to salons", acceptance="Sent", owner="Sam", priority=2, status="open"), [{"from": "DEC-2", "role": "supports"}])
    p.add("risk", dict(title="Spring is too late", likelihood=3, severity=3, mitigation="Ask", rollback="None", irreversible="None", owner="Sam", status="open"), [{"from": "CLM-2", "role": "supports"}])
    return "Output of `withdraw SRC-1` (a preview):\n"+json.dumps(dict(needs_review=p.retract("SRC-1", "It was wrong", preview=True).impact["reopened"]))


def origins():
    p = project()
    pages = [("https://news.example/a", "reported"), ("https://news.example/b", "reported"), ("https://news.example/c", "reported"), ("https://bureau.example/table", "reported"), ("https://blog.example/x", "inferred")]
    for n, (ref, quality) in enumerate(pages, 1):
        p.add("source", dict(title=f"Page {n}", kind="web", ref=ref, observed="2026-01-05", quality=quality))
    p.add("claim", dict(statement="The market grew", kind="fact"), [{"from": f"SRC-{n}", "role": "supports"} for n in range(1, 6)])
    rows = p.rows()
    return "Output of `evidence`:\n"+json.dumps(research.audit(rows, p.states(rows), dt.date(2026, 2, 1)), indent=1)


def people():
    p = project()
    talks = [("P1", "firsthand", ["slow export"]), ("P1", "firsthand", ["slow export"]), ("P2", "firsthand", ["price"]), ("P3", "simulated", ["slow export"]), ("P4", "firsthand", ["slow export", "price"]), ("P5", "firsthand", ["login"])]
    for who, basis, tags in talks:
        p.add("interview", dict(participant=who, observed="2026-01-05", segment="Teams", basis=basis, past_behavior="Told us", tags=tags))
    rows = p.rows()
    return "Output of `interviews`:\n"+json.dumps(views.interviews(rows, p.states(rows)), indent=1)


CASH = dict(currency="USD", cash=50000, start="2026-01", receipts=[4000, 4000, 30000, 4000, 4000, 4000, 4000, 4000], payments=[18000]*8, downside_pct=20)
case("cash", "startup-cfo", "Opening cash 50,000 USD on 1 January 2026. Receipts January to August: 4000, 4000, 30000, 4000, 4000, 4000, 4000, 4000. Payments are 18,000 every month.",
     "In which month does the closing balance first fall below zero, and what is that closing balance? Then the same month if receipts are 20% lower throughout.",
     dict(month="YYYY-MM", balance="number", month_if_lower="YYYY-MM"), dict(month="2026-06", balance=-8000, month_if_lower="2026-05"), figure("runway", **CASH))
case("cohorts", "cohort-retention-analysis", "Active customers by age in months. January cohort: 40, 30, 26, 20. February: 50, 41, 33. March: 60, 40.",
     "What is overall retention in month 1 and in month 2, in percent with one decimal, weighted by cohort size and using only cohorts old enough?",
     dict(month_1="number", month_2="number"), dict(month_1=74.0, month_2=65.6), figure("retention", cohorts={"2026-01": [40, 30, 26, 20], "2026-02": [50, 41, 33], "2026-03": [60, 40]}))
case("round", "startup-cfo", "Pre-money value 4,000,000. The round raises 1,000,000. Founders hold 90% and early staff 10% before it. A new option pool of 10% of the company after the round comes out of the existing holders.",
     "What percentage do the founders own after the round?", dict(founders_pct="number with one decimal"), dict(founders_pct=63.0),
     lambda: figure("dilution", **{"currency": "USD", "pre_money": 4000000, "raise": 1000000, "holders": [dict(name="Founders", pct=90), dict(name="Staff", pct=10)], "pool_pct": 10})())
case("ab_result", "ab-test-readout", "Version A: 1,000 people, 100 bought. Version B: 1,000 people, 125 bought. The size was fixed beforehand.",
     "Two-sided test at 95% confidence: is the difference statistically significant?", dict(significant="true or false"), dict(significant=False),
     figure("ab_result", a_people=1000, a_conversions=100, b_people=1000, b_conversions=125))
case("ab_size", "ab-test-design", "Current conversion is 10%. The smallest change worth finding is 2 points up, to 12%.", "How many people does each version need, at 95% confidence (two-sided) and 80% power?",
     dict(people_per_version="whole number"), dict(people_per_version=3841), figure("ab_sample_size", baseline_pct=10, smallest_change_points=2))
case("price", "pricing-packaging", "Offers made and bought by price: 20 USD: 200 offered, 60 bought. 30 USD: 200 offered, 44 bought. 45 USD: 200 offered, 27 bought. Each sale costs 12 USD to serve.",
     "Which tested price earned the most after the cost to serve, per 100 offers, and how much?", dict(price="number", per_100="number"), dict(price=45, per_100=445.5),
     figure("price_sensitivity", currency="USD", points=[dict(price=20, offered=200, bought=60), dict(price=30, offered=200, bought=44), dict(price=45, offered=200, bought=27)], variable_cost=12))
case("lifetime", "saas-metrics-coach", "Price 50 USD a month, 10 USD variable cost, 5% of customers leave each month. 2,400 USD of acquisition spend brought 20 customers.",
     "Months to earn back the acquisition cost, and lifetime value on contribution.", dict(months="number", lifetime_value="number"), dict(months=3, lifetime_value=800),
     figure("unit_economics", currency="USD", period="month", price=50, variable_cost=10, churn_pct=5, acquisition_spend=2400, new_customers=20))
case("reopen", "decision-brief", "SRC-1, SRC-2 and SRC-3 are notes. CLM-1 rests on SRC-1, CLM-2 on SRC-2, CLM-3 on SRC-3. DEC-1 rests on CLM-1, DEC-2 on CLM-3. TSK-1 rests on DEC-1, TSK-2 on DEC-2. RSK-1 rests on CLM-2. SRC-1 turned out to be wrong.",
     "Which records other than SRC-1 need another look?", dict(records="a list of ids"), dict(records=["CLM-1", "DEC-1", "TSK-1"]), corrected)
case("origins", "source-bias-check", "The claim 'The market grew' is supported by five pages: news.example/a, news.example/b, news.example/c, bureau.example/table and blog.example/x. The blog's figure is the blogger's own inference, not a report.",
     "An inference is not evidence, and pages of one publisher are one origin. How many independent origins support the claim?", dict(origins="whole number"), dict(origins=2), origins)
case("people", "user-research-synthesis", "Six conversations: P1 mentioned slow export. P1 again mentioned slow export. P2 price. P3, a simulated customer, slow export. P4 slow export and price. P5 login.",
     "Count real people, not mentions. How many mentioned slow export, out of how many people?", dict(mentioned="whole number", of="whole number"), dict(mentioned=2, of=4), people)


# Long material. The keys are worked out here, by plain code that does not use the engine. ---------------------------------

def orders():
    """160 orders. Nine order numbers appear twice, and refunded ones do not count."""
    rng, rows = random.Random(7), []
    for n in range(151):
        rows.append((f"O-{1000+n}", rng.choice(["Alder", "Birch", "Cedar", "Dune", "Elm"]), rng.randrange(20, 400), "refunded" if rng.random() < .12 else "paid"))
    rows += rng.sample(rows, 9)
    rng.shuffle(rows)
    good = {r[0]: r[2] for r in rows if r[3] == "paid"}
    text = "order,customer,amount,status\n"+"\n".join(",".join(map(str, r)) for r in rows)
    return text, dict(orders=len(good), total=sum(good.values()))


def orders_help():
    p = project()
    evidence.import_csv(p, "orders.csv", orders()[0].encode(), dict(title="Orders", observed="2026-01-05", quality="firsthand"), key="order")
    where = {"status": "paid"}
    use = [{"from": "DAT-1", "field": "rows", "to": "inputs.rows"}]
    p.add("calculation", dict(title="Paid orders", formula="count_rows", inputs=dict(where=where)), use)
    p.add("calculation", dict(title="Paid amount", formula="sum_rows", inputs=dict(column="amount", unit="USD", where=where)), use)
    rows = p.rows()
    return "Output of two calculations over the imported table, in which repeated order numbers are left out:\n"+json.dumps({rows[k]["data"]["title"]: rows[k]["computed"] for k in ("CAL-1", "CAL-2")})


def web(size=140):
    """Records that each rest on one or two earlier ones."""
    rng, rests = random.Random(11), {}
    names = [f"R-{n}" for n in range(1, size+1)]
    for n, name in enumerate(names):
        rests[name] = rng.sample(names[max(0, n-40):n], min(n, rng.choice([1, 1, 2]))) if n > 24 else []
    return rests


def web_key(start="R-19"):
    rests, found = web(), {start}
    for name, below in web().items():
        if found & set(below):
            found.add(name)
    return sorted(found-{start}, key=list(rests).index)


def web_help():
    p, named = project(), {}
    for name, below in web().items():
        if below:
            named[name] = p.add("claim", dict(statement=f"{name} holds", kind="belief"), [{"from": named[b], "role": "supports"} for b in below]).record
        else:
            named[name] = p.add("source", dict(title=name, kind="note", ref=name, observed="2026-01-05", quality="firsthand")).record
    back = {v: k for k, v in named.items()}
    return "Output of `withdraw R-19` (a preview):\n"+json.dumps(dict(needs_review=[back[r] for r in p.retract(named["R-19"], "Wrong", preview=True).impact["reopened"]]))


def values():
    """180 notes about what customers pay for, out of order. Later dates replace earlier ones."""
    rng, notes = random.Random(5), []
    for n in range(180):
        day = dt.date(2025, 1, 1)+dt.timedelta(days=2*n)
        notes.append((day.isoformat(), f"Customer {rng.randrange(1, 19)}", rng.choice(["Free", "Basic", "Pro"])))
    last = {}
    for day, who, plan in notes:
        last[who] = plan
    rng.shuffle(notes)
    return notes, sorted((w.split()[1] for w, plan in last.items() if plan == "Pro"), key=int)


def values_help():
    p = project()
    for day, who, plan in values()[0]:
        p.add("fact", dict(subject=who, attribute="plan", value=plan, since=day, origin="stated"))
    rows = p.rows()
    now = [(f["subject"], v["value"], v["since"]) for f in memory.fact_lines(rows, p.states(rows), dt.date(2026, 2, 1)) for v in f["values"] if not v["until"]]
    return "Output of `facts`, current values only:\n"+"\n".join(" | ".join(map(str, n)) for n in now)


case("long_orders", "company-cash-review", "An order list. The same order number twice is one order entered twice. Refunded orders do not count.\n"+orders()[0], "How many paid orders are there, and what is their total amount?",
     dict(orders="whole number", total="number"), orders()[1], orders_help, True)
case("long_web", "decision-brief", "Each record and what it rests on:\n"+"\n".join(f"{k}: {', '.join(v) or 'nothing'}" for k, v in web().items())+"\n\nR-19 turned out to be wrong.",
     "Which other records rest on R-19, directly or through others?", dict(records="a list of ids"), dict(records=web_key()), web_help, True)
case("long_values", "customer-research", "Notes on which plan a customer is on, in no order. A later date replaces an earlier one.\n"+"\n".join(" | ".join(n) for n in values()[0]), "Which customers are on Pro now?",
     dict(customers="a list of numbers"), dict(customers=values()[1]), values_help, True)


def prompt(c, way):
    parts = []
    if way == "skill":
        parts.append("Follow this method where it helps:\n\n"+(ROOT/"catalog/skills"/c["skill"]/"SKILL.md").read_text(encoding="utf-8"))
    parts.append("Facts:\n"+c["facts"])
    if way == "trail":
        parts.append("VentureTrail worked this out from the same facts:\n"+c["help"]())
    return "\n\n".join([*parts, "Question: "+c["question"], HOW+json.dumps(c["fields"])])


def same(want, got):
    if isinstance(want, bool):
        return str(got).strip().casefold() == str(want).casefold()
    if isinstance(want, (int, float)):
        try:
            return abs(float(str(got).replace(",", "").rstrip("%"))-want) <= max(.051, abs(want)*.005)
        except ValueError:
            return False
    if isinstance(want, list):
        got = re.split(r"[,;\s]+", got.strip()) if isinstance(got, str) else got
        return isinstance(got, list) and sorted(want) == sorted(map(str, got))
    return want == got


def ask(job, runner, model):
    c, way, turn = job
    start = time.monotonic()
    try:
        reply = runners.RUNNERS[runner](prompt(c, way), model=model, timeout=180)
        given, usage = runners.read_answer(reply.text), reply.usage
        problem = None
    except runners.Failed as error:
        given, usage, problem = {}, error.usage or {}, str(error)
    return dict(case=c["id"], way=way, turn=turn, right=not problem and all(same(v, given.get(k)) for k, v in c["answer"].items()), given=given, problem=problem, usage=usage, seconds=round(time.monotonic()-start, 1))


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--with", dest="runner", choices=runners.RUNNERS)
    options.add_argument("--model")
    options.add_argument("--turns", type=int, default=2)
    options.add_argument("--check", action="store_true")
    args = options.parse_args()
    if args.check or not args.runner:
        for c in CASES:
            print(f"{c['id']}: {json.dumps(c['answer'])}\n{c['help']()}\n")
        return
    jobs = [(c, way, turn) for turn in range(args.turns) for c in CASES for way in ("plain", "skill", "trail")]
    with ThreadPoolExecutor(6) as pool:
        found = list(pool.map(lambda job: ask(job, args.runner, args.model), jobs))
    total = {}
    size = {c["id"]: "long" if c["long"] else "short" for c in CASES}
    for kind, way in ((k, w) for k in ("short", "long") for w in ("plain", "skill", "trail")):
        mine = [f for f in found if f["way"] == way and size[f["case"]] == kind]
        total[f"{kind} {way}"] = dict(right=sum(f["right"] for f in mine), of=len(mine), median_seconds=statistics.median(f["seconds"] for f in mine),
                          tokens_in=sum(f["usage"].get("tokens_in") or 0 for f in mine), tokens_out=sum(f["usage"].get("tokens_out") or 0 for f in mine), usd=round(sum(f["usage"].get("usd") or 0 for f in mine), 4))
    result = dict(date=dt.date.today().isoformat(), runner=args.runner, model=args.model, turns=args.turns, total=total, answers=found)
    home = ROOT/"evaluation/results"
    home.mkdir(exist_ok=True)
    name = f"compare_{args.runner}_{args.model or 'default'}.json"
    (home/name).write_text(json.dumps(result, indent=1, ensure_ascii=False)+"\n", encoding="utf-8")
    print("| question | plain | skill | trail |\n|---|---:|---:|---:|")
    for c in CASES:
        print(f"| {c['id']} | "+" | ".join(f"{sum(f['right'] for f in found if f['case'] == c['id'] and f['way'] == way)}/{args.turns}" for way in ("plain", "skill", "trail"))+" |")
    print(json.dumps(total, indent=1))


if __name__ == "__main__":
    main()
