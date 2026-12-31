"""Walk through VentureTrail as a new user would, using only the terminal commands.

    python3 tools/journey.py [folder with vt.py]

Two projects in one file, evidence, an experiment, a decision, finances, a plan, a test
report, release readiness, a correction, its undo, a backup and a checked export. All data
is made up and stays in a temporary folder. Any wrong answer stops the walk with an error.
"""
import datetime as dt
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

TODAY = dt.date.today()  # The local day, as VentureTrail itself uses
ORDERS = "order,shop,paid\n1,Shop A,40\n2,Shop B,40\n3,Shop B,40\n"
REPORT = '<testsuite name="kits" tests="2" failures="0" errors="0" skipped="0" timestamp="{0}T00:00:00Z">' \
         '<testcase classname="kits" name="lists parts"/><testcase classname="kits" name="refuses an empty kit"/></testsuite>'


def day(offset):
    return (TODAY+dt.timedelta(days=offset)).isoformat()


class Journey:
    def __init__(self, root, home, say=print):
        self.root, self.home, self.say, self.done = Path(root).resolve(), Path(home), say, 0

    def vt(self, *args, stdin=None, code=0):
        """Run one command. `code` is the exit code to expect, or None for any."""
        run = subprocess.run([sys.executable, str(self.root/"vt.py"), *args], cwd=self.home, input=stdin, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True, check=False)
        self.expect(code is None or run.returncode == code, f"`vt.py {' '.join(args)}` ended with {run.returncode}: {run.stderr or run.stdout}")
        return run.stdout if code != 1 else run.stderr

    @staticmethod
    def expect(condition, message):
        if not condition:
            raise SystemExit("Journey failed: "+message)

    def has(self, text, *parts):
        for part in parts:
            self.expect(part in text, f"expected {part!r} in:\n{text}")

    def step(self, title):
        self.done += 1
        self.say(f"  {self.done:2} {title}")

    def stage(self, project, name, links=None, **data):
        item = json.loads(self.vt("--project", project, "template", name))
        item["data"].update(data, sources=[dict(ref="Made-up note", date=day(-1), supports="Example")])
        if links:
            item["links"] = links
        return self.vt("--project", project, "save", "-", stdin=json.dumps(item))

    def confirmed(self, project, *args):
        preview = self.vt("--project", project, *args)
        code = re.search(r"--confirm (\w+)", preview)
        self.expect(code, "the change was not previewed")
        self.vt("--project", project, *args, "--confirm", code[1])
        return preview

    def walk(self):
        self.has(self.vt("check"), "hashes OK")
        self.step("Packaged guides match their recorded hashes")
        self.has(self.vt("today", code=0), "")
        self.expect(not list(self.home.iterdir()), "reading created a file")
        self.step("Reading creates no files")

        self.vt("new", "Repair kits", "--path", "new-idea")
        self.vt("new", "Bike school", "--path", "existing")
        a = "repair-kits"
        self.vt("--project", "bike-school", "add", "claim", "statement=Only in the school project", "kind=belief")
        self.expect("Only in the school" not in self.vt("--project", a, "search", "school"), "projects are not isolated")
        self.step("Two projects stay apart")

        (self.home/"call.txt").write_text("Last month I spent a day looking for one missing part.\n", encoding="utf-8")
        (self.home/"orders.csv").write_text(ORDERS, encoding="utf-8")
        self.vt("--project", a, "import", "call.txt", "--kind", "interview", "--observed", day(-9), "--quality", "firsthand")
        self.vt("--project", a, "add", "claim", "statement=Shops lose time on missing parts", "kind=belief", "--link", "supports:SRC-1")
        self.has(self.vt("--project", a, "show", "CLM-1"), "supported", "SRC-1")
        (self.home/"leak.txt").write_text("key AKIA"+"ABCDEFGHIJKLMNOP\n", encoding="utf-8")
        self.has(self.vt("--project", a, "import", "leak.txt", "--observed", day(-9), code=1), "leak.txt")
        self.step("Evidence is captured and linked, and a file with a key is refused")

        self.stage(a, "brief", buyer="Owners of small shops", pain="Missing parts stop repairs", alternative="Ordering one by one",
                   objective="Three paid kits", constraint="One month")
        self.stage(a, "research", finding="One shop lost a day", contrary="Large shops keep stock", uncertainty="Who orders?")
        self.stage(a, "experiment", hypothesis="Three of ten shops will pay", rival="They only like the idea", method="Offer a paid kit",
                   metric="Paid kits", direction=">=", threshold=3, min_sample=10, deadline=day(5))
        self.vt("--project", a, "import", "orders.csv", "--observed", day(0), "--quality", "firsthand", "--key", "order")
        self.vt("--project", a, "add", "calculation", "title=Paid kits", "formula=count_rows", "inputs={}", "--link", "uses:DAT-1.rows>inputs.rows")
        self.stage(a, "result", [{"from": "CAL-1", "field": "computed.value", "to": "value"}], value=None, sample=10, observed=day(0),
                   limitation="Shops we already knew")
        self.has(self.vt("--project", a, "status"), "met")
        self.step("An experiment is judged by the rule fixed before it")

        self.stage(a, "decide", verdict="go", rationale="Three paid", rejected="A subscription", downside="Stock risk", owner="Kim", revisit=day(30))
        self.stage(a, "market", segment="Small shops in one town, EUR", accounts=80, annual_price=160, reachable=20,
                   competitor="Ordering one by one", limitation="One town")
        self.stage(a, "pricing", unit="Kit", offer="EUR 40", evidence_gap="Known shops only", next_test="Ask ten strangers")
        self.stage(a, "finance", currency="EUR", cash=6000, monthly_in=500, monthly_out=1500, downside_pct=50, caveat="Slow summers")
        self.has(self.vt("--project", a, "show", "finance"), "6", "4.8")
        self.step("The decision, price and cash scenario are recorded: 6 months, 4.8 with half the income")

        self.stage(a, "spec", scope="A list of parts per kit", excluded="Delivery", acceptance="An empty kit is refused",
                   blocker="A part is missing", mitigation="Count before packing")
        (self.home/"report.xml").write_text(REPORT.format(day(0)), encoding="utf-8")
        (self.home/"empty.xml").write_text('<testsuite name="none" tests="0"/>', encoding="utf-8")
        self.has(self.vt("--project", a, "receipt", "empty.xml", "--revision", "r1", code=1), "empty.xml")
        self.vt("--project", a, "receipt", "report.xml", "--revision", "r1")
        self.stage(a, "verify", [{"from": "RCP-1", "role": "supports"}], revision="r1", command="python3 -m unittest", passed=2, failed=0,
                   skipped=0, observation="The empty kit was refused", rollback="Withdraw the list")
        self.stage(a, "launch", revision="r1", audience="The three shops", channel="In person", draft="A list of parts for each kit.",
                   stop_condition="Any kit with a missing part", owner="Kim")
        self.step("A test report without tests is refused, a real one supports the launch draft")

        self.vt("--project", a, "ready", code=3)
        shown = self.vt("--project", a, "review", "launch")
        code = re.search(r"--code (\w+)", shown)
        self.expect(code, "review did not show a code for this version")
        self.vt("--project", a, "review", "launch", "--code", code[1], "--by", "Noor", "--note", "Read it with the shops in mind")
        self.has(self.vt("--project", a, "ready"), "Noor")
        self.step("Release waits for a second person, then every check passes")

        self.vt("backup", "before.db")
        preview = self.confirmed(a, "exclude", "DAT-1", "3", "--reason", "Shop B was billed twice")
        self.has(preview, "3 → 2", "met → missed", "decide", "launch")
        states = self.vt("--project", a, "status")
        for name, state in dict(decide="stale", spec="stale", verify="stale", launch="stale", market="current", pricing="current", finance="current").items():
            self.expect(re.search(rf"^{name}\s+{state}\b", states, re.M), f"{name} should be {state}:\n{states}")
        self.vt("--project", a, "ready", code=3)
        self.step("One duplicate sale reopens the decision and launch, not the market or cash work")

        self.has(self.vt("--project", a, "trace", "launch"), "DAT-1")
        change = re.search(r"^\D*(\d+).*billed twice", self.vt("--project", a, "timeline"), re.M)
        self.expect(change, "the correction is not in the timeline")
        self.confirmed(a, "undo", change[1], "--reason", "The shop confirmed two orders")
        self.vt("--project", a, "ready")
        self.has(self.vt("--project", a, "timeline"), "billed twice", "confirmed two orders")
        self.step("Undo brings everything back, and both changes stay in the history")

        self.vt("restore", "before.db")
        self.expect("billed twice" not in self.vt("--project", a, "timeline"), "restore did not bring back the backup")
        self.has(self.vt("verify-data"), "")
        self.step("A backup is restored and the file passes its integrity check")

        self.vt("--project", a, "export", "out.json")
        self.has(self.vt("check-export", "out.json"), "")
        shared = json.loads((self.home/"out.json").read_text(encoding="utf-8"))
        self.expect("Only in the school" not in json.dumps(shared), "the export holds another project")
        forged = (self.home/"out.json").read_text(encoding="utf-8").replace('"value": 3', '"value": 9')
        (self.home/"forged.json").write_text(forged, encoding="utf-8")
        self.expect(forged != (self.home/"out.json").read_text(encoding="utf-8"), "nothing to forge in the export")
        self.vt("check-export", "forged.json", code=1)
        for name in ("record", "plan", "weekly", "board"):
            self.has(self.vt("--project", a, "document", name), "# ")
        self.step("The export can be recomputed by someone else, and a changed number is caught")
        return self.done


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    start = time.time()
    with tempfile.TemporaryDirectory(prefix="venturetrail-journey-") as home:
        done = Journey(root, home).walk()
    print(f"Journey complete: {done} steps in {time.time()-start:.0f} s")


if __name__ == "__main__":
    main()
