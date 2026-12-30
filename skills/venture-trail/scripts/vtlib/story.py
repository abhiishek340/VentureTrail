"""A fictional project for the guided demo. Dates are set relative to today so reviews are not already overdue."""
import datetime as dt

from . import evidence, stages
from .engine import Project
from .store import utcnow

NAME = "Gear reminders (fictional demo)"
ORDERS = """order,library,plan,paid,date
1001,Alder Falls,annual pilot,240,{a}
1002,Birch Bay,annual pilot,240,{b}
1003,Birch Bay,annual pilot,240,{b}
"""
CALLS = {
    "P1": ("Small towns", "Last Friday I rang four borrowers about projectors. It took two hours.",
           ["chasing by hand", "Friday routine"], "I dread Fridays."),
    "P2": ("Small towns", "I keep a paper list and email people when I remember.", ["chasing by hand"], "Things vanish for months."),
    "P3": ("Cities", "We set reminders in the shared calendar and that is enough for us.", ["free tool works"],
           "I would not pay for this."),
}
REPORT = """<?xml version="1.0"?>
<testsuite name="reminders" tests="4" failures="0" errors="0" skipped="0" timestamp="{at}">
<testcase classname="Preview" name="shows overdue gear"/>
<testcase classname="Preview" name="removes returned gear after refresh"/>
<testcase classname="Preview" name="never sends"/>
<testcase classname="Preview" name="handles an empty list"/>
</testsuite>"""


def build(ledger):
    """Fill an empty ledger. Returns the project operations with the normal clock restored."""
    today = utcnow().date()
    moment = [today]

    def day(offset):
        return (today+dt.timedelta(days=offset)).isoformat()

    def at(offset):
        moment[0] = today+dt.timedelta(days=offset)
    ledger.clock = lambda: dt.datetime.combine(moment[0], dt.time(9), dt.timezone.utc)
    ledger.create_project(NAME)
    p = Project(ledger, actor="demo")

    def stage(key, links=None, ref="Fictional notes", **data):
        item = stages.template(key, ledger.rows(), p.states())
        item["data"].update(data, sources=[dict(ref=ref, date=ledger.today().isoformat(), supports=f"Synthetic example for {key}")])
        if links:
            item["links"] = links
        p.record_stage(item, f"Record {key}")
    at(-28)
    stage("brief", buyer="Coordinators who lend equipment at small town libraries",
          pain="Chasing overdue projectors takes about two hours a week", alternative="A paper list and calendar reminders",
          objective="Three paid pilots from ten offers", constraint="Two engineer days")
    for n, (code, (segment, did, tags, quote)) in enumerate(CALLS.items()):
        at(-26+n)
        p.add("interview", dict(participant=code, observed=ledger.today().isoformat(), segment=segment, basis="firsthand",
                                past_behavior=did, tags=tags, quote=quote), reason=f"Add interview with {code}")
    p.add("claim", dict(statement="Small libraries lose hours every week chasing gear", kind="fact", scope="Small towns"),
          [{"from": "INT-1", "role": "supports"}, {"from": "INT-2", "role": "supports"}], "Add claim about the problem")
    p.add("claim", dict(statement="Libraries will pay for reminders", kind="belief", scope="All libraries"),
          [{"from": "INT-1", "role": "supports"}, {"from": "INT-3", "role": "contradicts"}], "Add claim about paying")
    p.add("assumption", dict(statement="Coordinators can approve 240 a year without a board vote", impact=5, uncertainty=4,
                             status="open", test="Ask who signed the last software order", owner="Alex"), reason="Add assumption")
    p.add("competitor", dict(name="Shared calendar", kind="substitute", offer="Manual reminders", price=0, currency="USD",
                             period="year", strength="Already in use and free", weakness="Nothing links it to returns",
                             observed=ledger.today().isoformat(), ref="Interview P3"), reason="Add alternative")
    p.add("competitor", dict(name="Do nothing", kind="do_nothing", offer="Accept some lost gear", strength="No effort to switch",
                             weakness="Costs about two hours a week", observed=ledger.today().isoformat(), ref="Interview P2"),
          reason="Add alternative")
    at(-22)
    stage("research", finding="Two of three coordinators chase gear by hand every week",
          contrary="One city library is happy with a free shared calendar", uncertainty="Who can approve the spend?")
    stage("market", segment="Small municipal libraries in Region A, USD", accounts=200, annual_price=240, reachable=24,
          competitor="Free calendar reminders", limitation="Two onboardings a month is the current limit")
    stage("experiment", hypothesis="At least three of ten libraries will pay for a pilot",
          rival="They like free reminders but will not pay", method="Offer the same annual pilot to ten libraries",
          metric="Paid pilots", direction=">=", threshold=3, min_sample=10, deadline=day(2))
    stage("pricing", unit="Library per year", offer="USD 240 per site", evidence_gap="Every offer so far was a warm referral",
          next_test="Repeat with ten libraries that do not know us")
    stage("finance", currency="USD", cash=18000, monthly_in=1000, monthly_out=3000, downside_pct=50,
          caveat="Annual pilot fees arrive unevenly")
    at(-3)
    evidence.import_csv(p, "pilot-orders.csv", ORDERS.format(a=day(-9), b=day(-6)).encode(),
                        dict(title="Pilot orders", observed=day(-3), quality="firsthand", units="USD"), key="order")
    p.add("calculation", dict(title="Paid pilots", formula="count_rows", inputs={}),
          [{"from": "DAT-1", "field": "rows", "to": "inputs.rows"}], "Count paid pilots from the orders")
    stage("result", [{"from": "CAL-1", "field": "computed.value", "to": "value"}], value=None, sample=10, observed=day(-3),
          limitation="All ten libraries were referrals", ref="Fictional order export")
    stage("decide", verdict="go", rationale="Three pilots paid, so build the smallest version for them",
          rejected="A full inventory system", downside="No support for fines or renewals", owner="Alex", revisit=day(27))
    at(-2)
    stage("spec", scope="Show a draft reminder for one overdue loan", excluded="Sending anything automatically",
          acceptance="Returned gear disappears after a refresh", blocker="An outdated draft reaches a borrower",
          mitigation="Check the loan again when the draft is opened")
    p.add("task", dict(title="Watch one coordinator set it up", acceptance="Notes from the session are saved", priority=3,
                       status="open", owner="Sam", due=day(5)), reason="Add task")
    p.add("risk", dict(title="A borrower gets a wrong reminder", likelihood=2, severity=4, mitigation="Drafts only, a person sends",
                       rollback="Turn off the preview flag", irreversible="A message someone already sent", owner="Sam",
                       status="open"), reason="Add risk")
    at(-1)
    p.import_receipt("reminders-junit.xml", REPORT.format(at=day(-1)+"T08:00:00Z").encode(), "demo-42")
    stage("verify", [{"from": "RCP-1", "role": "supports"}], revision="demo-42", command="python3 -m unittest", passed=4, failed=0,
          skipped=0, observation="Returned gear was gone after a refresh", rollback="Turn off the preview flag",
          ref="reminders-junit.xml")
    stage("launch", revision="demo-42", audience="The three pilot libraries", channel="Private preview",
          draft="See overdue gear and a draft reminder. Nothing is sent for you.",
          stop_condition="Pause if returned gear shows as overdue", owner="Sam")
    p.review("launch", "Alex", "approved", "Read the draft and the test report", p.content("launch"))
    ledger.clock = utcnow
    return p
