"""A small synthetic project used by several tests: three paid pilots, one duplicated."""
from support import Clock
from vtlib.engine import Project
from vtlib.store import Ledger

ORDERS = [("1001", "Library A", "240"), ("1002", "Library B", "240"), ("1003", "Library B", "240")]
LINK = {"from": "CAL-1", "field": "computed.value", "to": "value"}


def orders():
    return dict(title="Pilot orders", ref="orders.csv", observed="2026-03-20", quality="firsthand", key="order",
                columns=["order", "site", "paid"],
                rows=[dict(values=dict(zip(("order", "site", "paid"), r)), excluded=None) for r in ORDERS])


def answer(project, key, data, links=None):
    item = _template(project, key)
    item["data"].update(data, sources=[dict(ref="Synthetic", date="2026-03-01", supports="Test story")])
    if links:
        item["links"] = links
    return project.record_stage(item)


def _template(project, key):
    from vtlib import stages
    return stages.template(key, project.rows(), project.states())


def build(path=":memory:"):
    """Brief to launch, with the measured result bound to counted order rows."""
    clock = Clock("2026-03-01")
    ledger = Ledger(path, clock=clock)
    p = Project(ledger)
    answer(p, "brief", dict(buyer="Library coordinators", pain="Chasing gear", alternative="Reminders",
                            objective="Three paid pilots", constraint="Two days"))
    answer(p, "research", dict(finding="Six chase by hand", contrary="Two use a free tool", uncertainty="Budget owner"))
    answer(p, "market", dict(segment="Region A", accounts=200, annual_price=240, reachable=24,
                             competitor="Reminders", limitation="Capacity"))
    answer(p, "experiment", dict(hypothesis="Three of ten pay", rival="They like free tools", method="Offer a pilot",
                                 metric="Paid pilots", direction=">=", threshold=3, min_sample=10,
                                 deadline="2026-03-30"))
    answer(p, "pricing", dict(unit="Library per year", offer="USD 240", evidence_gap="Referrals", next_test="Cold leads"))
    answer(p, "finance", dict(currency="USD", cash=18000, monthly_in=1000, monthly_out=3000, downside_pct=50,
                              caveat="Uneven receipts"))
    clock.set("2026-03-21")
    p.add("dataset", orders())
    p.add("calculation", dict(title="Paid pilots", formula="count_rows", inputs={}),
          [{"from": "DAT-1", "field": "rows", "to": "inputs.rows"}])
    answer(p, "result", dict(value=None, sample=10, observed="2026-03-20", limitation="Referrals"), [LINK])
    answer(p, "decide", dict(verdict="go", rationale="Build for pilots", rejected="Full system", downside="No fines",
                             owner="Kim", revisit="2026-04-25"))
    answer(p, "spec", dict(scope="Draft reminder", excluded="Sending", acceptance="Returned gear disappears",
                           blocker="Stale draft", mitigation="Check at preview"))
    answer(p, "verify", dict(revision="demo-42", command="unittest", passed=12, failed=0, skipped=0,
                             observation="Removed after refresh", rollback="Disable flag"))
    answer(p, "launch", dict(revision="demo-42", audience="Pilots", channel="Preview", draft="Check overdue gear",
                             stop_condition="Returned item shown", owner="Sam"))
    return p
