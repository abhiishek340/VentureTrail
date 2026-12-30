"""Ten jobs from start to end, through the terminal commands only. No model is called and all data is made up.

    python3 tools/journeys.py [folder with vt.py]

Answers that a model or person would write are filled in by a small script. So these show that the work is
handed out, checked, stopped and reopened correctly. They say nothing about how good the answers of a model are.
"""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time

from journey import Journey, REPORT, day

NET = dict(currency="USD", period="month", periods_per_year=12, recurring=100, one_time=0)
SUM = dict(title="Revenue", formula="net_revenue", inputs=NET, value=dict(currency="USD", period="month", net_recurring=100, net_one_time=0, net_total=100, recurring_share_pct=100,
                                                                          annualised_recurring=1200))
ORDERS = "order,library,paid\n1,Alder,240\n2,Birch,240\n3,Birch,240\n"


class Work(Journey):
    def json(self, *args, **more):
        return json.loads(self.vt("--json", *args, **more))

    def write(self, name, text):
        (self.home/name).write_text(text, encoding="utf-8")

    def board(self, run="RUN-1"):
        return {s["key"]: s for s in self.json("run", "show", run)["steps"]}

    def answer(self, role, basis="assumption", objections=()):
        """A complete, plain answer in the form the role has to give."""
        point, out = [dict(text="It holds for the libraries asked", basis=basis)], {}
        for name, kind in self.roles[role]["gives"].items():
            out[name] = dict(text="Plain text", draft="Draft", verdict="wait", judgement="unverified", points=point, list=["One"], queries=["one search"], files=[], tests={}, sums=[SUM],
                             options=[{"name": n, "for": "a", "against": "b"} for n in ("Wait", "Go")], objections=[dict(text="They may know each other", severity=4, would_change="A buyer elsewhere")],
                             answers=[dict(objection=i, response="We ask one more library", accepted=True) for i in objections],
                             tasks=[dict(title="Ask one more", acceptance="One answer", owner="Kim")], checked=[dict(claim="It holds", verdict="not found", basis=basis)])[kind]
        return out

    @property
    def roles(self):
        sys.path.insert(0, str(self.root/"skills/venture-trail/scripts"))
        from vtlib import roles
        return roles.ROLES

    def finish(self, key, run="RUN-1", basis="assumption", code=0, **change):
        self.vt("run", "next", run, key)
        step = self.board(run)[key]
        found = [o["id"] for o in self.json("run", "show", run).get("objections", [])]
        return self.vt("run", "done", run, key, "-", stdin=json.dumps(dict(self.answer(step["role"], basis, found), **change)), code=code)

    def until(self, stop, run="RUN-1", basis="assumption"):
        """Answer every ready step up to, and including, `stop`."""
        for _ in range(20):
            ready = [k for k, s in self.board(run).items() if s["state"] == "ready" and s["role"]]
            self.expect(ready, f"nothing is ready before {stop}")
            for key in ready:
                self.finish(key, run, basis)
                if key == stop:
                    return
        self.expect(False, f"{stop} was never reached")

    def approve(self, key, run="RUN-1"):
        code = re.search(r"--code (\w+)", self.vt("run", "approve", run, key))
        self.expect(code, "no code for this result")
        self.vt("run", "approve", run, key, "--code", code[1], "--by", "Noor", "--note", "Read it in full")

    def pilots(self):
        self.vt("init", "Pilots")
        self.write("orders.csv", ORDERS)
        self.vt("import", "orders.csv", "--observed", day(-1), "--quality", "firsthand", "--key", "order")
        self.vt("add", "calculation", "title=Paid library pilots", "formula=count_rows", "inputs={}", "--link", "uses:DAT-1.rows>inputs.rows")


def startup(w):
    w.pilots()
    w.has(w.vt("ask", "Is my idea for library reminders worth building?"), "validate-idea", "Nothing has started")
    w.vt("ask", "--start", "Is my idea for library pilots worth building?", "--workflow", "validate-idea")
    w.until("answer", basis="CAL-1")
    w.expect(w.board()["answer"]["state"] == "approve", "the verdict did not wait for a person")
    w.approve("answer")
    w.has(w.vt("run", "report", "RUN-1"), "They may know each other")
    w.vt("exclude", "DAT-1", "3", "--reason", "Billed twice", "--confirm", re.search(r"--confirm (\w+)", w.vt("exclude", "DAT-1", "3", "--reason", "Billed twice"))[1])
    w.expect(w.board()["answer"]["state"] != "done", "a corrected order did not reopen the verdict")
    return "an idea is taken to a verdict with objections, and one corrected order reopens it"


def engineering(w):
    w.vt("init", "Shop")
    w.write("report.xml", REPORT.format(day(0)))
    w.vt("receipt", "report.xml", "--revision", "r1")
    w.vt("ask", "--start", "Fix the crash when the cart is empty", "--workflow", "fix-bug")
    w.finish("cause")
    w.write("cart.py", "# fixed\n")
    tests = dict(command="python3 -m unittest", revision="r1", passed=2, failed=0, skipped=0, receipt="RCP-1")
    w.has(w.finish("fix", files=["cart.py"], tests=dict(tests, passed=9), code=1), "RCP-1 says 2")
    w.has(w.vt("run", "done", "RUN-1", "fix", "-", stdin=json.dumps(dict(w.answer("backend-engineer"), files=["nowhere.py"], tests=tests)), code=1), "nowhere.py")
    w.vt("run", "done", "RUN-1", "fix", "-", stdin=json.dumps(dict(w.answer("backend-engineer"), files=["cart.py"], tests=tests)))
    w.finish("check", tests=tests, judgement="pass")
    w.has(w.vt("run", "next", "RUN-1", "review"), "claims by earlier steps, not facts")
    return "a bug fix is accepted only with files that exist and test numbers that match the report"


def memory(w):
    w.vt("init", "Clinic")
    w.vt("remember", "Northline | plan | trial", "--since", day(-90))
    w.vt("remember", "Northline | plan | annual", "--since", day(-10))
    w.vt("remember", "Northline | seats | 5", "--since", day(-20))
    w.vt("remember", "Northline | seats | 9", "--since", day(-20))
    w.has(w.vt("facts"), "past", "now")
    w.has(w.vt("conflicts"), "seats")
    w.vt("remember", "Offers without a price get no answer", "--kind", "lesson", "--applies-to", "offers")
    w.has(w.vt("recall", "what did we learn about offers"), "without a price")
    code = re.search(r"--confirm (\w+)", w.vt("erase", "FCT-4"))[1]
    w.vt("erase", "FCT-4", "--confirm", code)
    w.expect(b"Northline | seats | 9" not in (w.home/".venturetrail/project.db").read_bytes() and "9" not in w.vt("recall", "how many seats has Northline"), "an erased fact is still there")
    w.has(w.vt("verify-data"), "")
    return "facts change over time, a contradiction is shown, a lesson is found, a fact is erased for good"


def operations(w):
    w.vt("init", "Repair shop")
    w.has(w.vt("onboard", "--goal", "Answer quotes in a day", "--limit", "Two people", "--unknown", "Why do customers leave?"), "GOL-1", "CON-1", "QST-1")
    w.vt("add", "task", "title=Call Northline", "acceptance=Price confirmed", "priority=3", "status=open", f"due={day(-1)}", "owner=Kim")
    w.has(w.vt("today"), "Call Northline")
    w.vt("routine", "add", "Morning page", "--do", "today", "--every", "day")
    w.has(w.vt("routine", "run"), "Morning page")
    w.has(w.vt("routine", "run"), "Nothing is due")
    w.vt("routine", "pause", "RTN-1")
    w.has(w.vt("weekly"), "Weekly review")
    w.has(w.vt("monthly"), "Answer quotes")
    return "goals, an overdue task, a daily page written once, weekly and monthly reviews"


def marketing(w):
    w.vt("init", "Launch")
    w.vt("ask", "--start", "Launch the reminder feature to libraries", "--workflow", "plan-launch")
    w.until("answer")
    board = w.board()
    w.expect(board["send"]["state"] == "waiting", "sending was possible before approval")
    w.vt("run", "next", "RUN-1", "send", code=1)
    w.approve("answer")
    w.expect(w.board()["send"]["effect"], "sending is not marked as an outside action")
    return "a launch is drafted and checked, and nothing can be sent before the plan is approved"


def isolation(w):
    w.vt("new", "One")
    w.vt("new", "Two")
    w.vt("--project", "one", "remember", "Alder | contact | Maria")
    w.vt("--project", "one", "remember", "Alder | plan | annual")
    w.expect("Maria" not in w.vt("--project", "two", "recall", "who is the contact at Alder", code=0), "a fact leaked between projects")
    w.vt("--project", "one", "share", "FCT-2", "--reason", "Both projects sell to Alder")
    found = w.vt("--project", "two", "recall", "what plan is Alder on")
    w.has(found, "annual")
    w.expect("Maria" not in found+w.vt("--project", "two", "search", "Alder", "--everywhere"), "sharing one fact showed another")
    w.vt("--project", "one", "unshare", "FCT-2", "--reason", "No longer needed")
    w.expect("annual" not in w.vt("--project", "two", "recall", "what plan is Alder on"), "a fact stayed shared")
    return "projects see nothing of each other except a record that was shared, until it is unshared"


def recovery(w):
    w.vt("init", "Crash")
    w.vt("backup", "safe.db")
    script = "import sys;sys.path.insert(0,sys.argv[1]);from vtlib import runs;from vtlib.engine import Project;from vtlib.store import Ledger\n" \
             "p=Project(Ledger(sys.argv[2]),base='.')\nwhile True:\n    p.add('claim',dict(statement='Written before the crash',kind='belief'))\n    print('x',flush=True)"
    with subprocess.Popen([sys.executable, "-c", script, str(w.root/"skills/venture-trail/scripts"), str(w.home/".venturetrail/project.db")], cwd=w.home, stdout=subprocess.PIPE) as busy:
        said = sum(bool(busy.stdout.readline()) for _ in range(5))
        busy.send_signal(getattr(signal, "SIGKILL", signal.SIGTERM))
        said += len(busy.stdout.read().split())
    w.vt("verify-data")
    kept = w.vt("search", "crash").count("CLM-")
    w.expect(kept >= min(said, 5), f"{said} were confirmed, {kept} are there")
    w.vt("ask", "--start", "Launch to libraries", "--workflow", "plan-launch")
    w.until("answer")
    w.approve("answer")
    w.vt("run", "next", "RUN-1", "send")
    w.has(w.vt("run", "next", "RUN-1", "send", code=1), "may already have happened")
    w.vt("run", "settle", "RUN-1", "send", "--happened", "no", "--note", "The outbox is empty")
    w.expect("send" in w.json("run", "show", "RUN-1")["ready"], "the step could not be tried again")
    w.vt("restore", "safe.db")
    w.expect("CLM-" not in w.vt("search", "crash"), "restore did not bring the backup back")
    return "a killed program loses nothing it had confirmed, and an interrupted send is asked about, not repeated"


def approval(w):
    w.vt("init", "Office")
    w.vt("ask", "--start", "Should we open a second office or wait?", "--workflow", "decide")
    w.until("answer")
    code = re.search(r"--code (\w+)", w.vt("run", "approve", "RUN-1", "answer"))[1]
    w.vt("run", "approve", "RUN-1", "answer", "--code", "0"*len(code), "--by", "Noor", "--note", "Wrong code", code=1)
    w.vt("run", "approve", "RUN-1", "answer", "--code", code, "--by", "Noor", "--reject", "--note", "Ask the team first")
    w.expect(w.board()["answer"]["state"] != "done", "a rejected answer counts as done")
    w.finish("answer", answer="Wait until the team was asked")
    w.vt("run", "approve", "RUN-1", "answer", "--code", code, "--by", "Noor", "--note", "Old code", code=1)
    w.approve("answer")
    w.has(w.vt("run", "show", "RUN-1"), "done")
    return "a wrong code, a rejected answer and an old code never pass; the new text needs its own approval"


def installation(w):
    w.has(w.vt("doctor"), "OK   Skills")
    w.vt("install", "--to", "assistant")
    w.has(subprocess.run([sys.executable, str(w.home/"assistant/venture-trail/scripts/vt.py"), "check"], cwd=w.home, capture_output=True, text=True, check=True).stdout, "hashes OK")
    done = subprocess.run([sys.executable, str(w.home/"assistant/venture-trail/scripts/vt.py"), "ask", "Fix the crash when the cart is empty"], cwd=w.home, capture_output=True, text=True, check=True)
    w.has(done.stdout, "fix-bug", "systematic-debugging")
    seen = [p.parent.name for p in (w.home/"assistant").rglob("SKILL.md") if not any(x.startswith(".") for x in p.relative_to(w.home).parts)]
    w.expect(seen == ["venture-trail"], f"the assistant would list {seen}")
    w.vt("skills", "add", "decision-brief", "--to", "assistant")
    w.expect((w.home/"assistant/decision-brief/SKILL.md").is_file(), "the skill was not copied")
    w.vt("skills", "drop", "decision-brief", "--from", "assistant")
    w.vt("remove", "--from", "assistant")
    left = [p.name for p in (w.home/"assistant").rglob("*") if p.is_file()]
    w.expect(not left, f"removing left {left}")
    return "the skill is installed with all its methods, works on its own, and leaves nothing behind when removed"


def extension(w):
    w.vt("init", "Own skill")
    w.vt("skills", "create", "label-printing", "--category", "productivity", "--summary", "Shelf labels printed in the right size")
    w.vt("skills", "validate", "label-printing", code=1)
    folder = next(p.parent for p in w.home.rglob("skill.json") if p.parent.name == "label-printing")
    card = json.loads((folder/"skill.json").read_text(encoding="utf-8"))
    card.update(use_when=["shelf labels are needed"], not_when=["the text of a sign is still open"], inputs=["shelf list"], outputs=["a sheet of shelf labels"], permissions=["read_files"],
                asks=["Print labels for our shelves", "The shelf stickers have the wrong size", "Make stickers for the storage shelf"])
    (folder/"skill.json").write_text(json.dumps(card), encoding="utf-8")
    (folder/"SKILL.md").write_text("---\nname: label-printing\ndescription: \"Shelf labels printed in the right size. Use when: shelf labels are needed.\"\n---\n\n# Shelf labels\n\n"
                                   "1. Read the shelf list and count the labels.\n2. Ask for the label size in millimetres.\n3. Print one label, measure it, then print the rest.\n\nDone when one printed label was measured with a ruler and matches the size that was asked for. If the printer scales the page, switch scaling off and print one label again. If a shelf has no name, ask for it. Never make one up.\n",
                                   encoding="utf-8")
    w.has(w.vt("skills", "validate", "label-printing"), "no problems")
    w.has(w.vt("ask", "Print labels for our shelves"), "label-printing")
    w.vt("skills", "disable", "label-printing")
    w.expect("with label-printing" not in w.vt("ask", "Print labels for our shelves", code=None), "a disabled skill was offered")
    return "a new skill is refused until it is complete, then found by its own words and switched off again"


JOURNEYS = dict(startup=startup, engineering=engineering, memory=memory, operations=operations, marketing=marketing, isolation=isolation, recovery=recovery,
                approval=approval, installation=installation, extension=extension)


def walk(root, name):
    with tempfile.TemporaryDirectory(prefix=f"venturetrail-{name}-") as home:
        return JOURNEYS[name](Work(root, home))


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    start, failed = time.time(), 0
    with ThreadPoolExecutor(3) as pool:
        jobs = {name: pool.submit(walk, root, name) for name in JOURNEYS}
        for name, job in jobs.items():
            try:
                print(f"  {name}: {job.result()}")
            except (SystemExit, Exception) as error:  # pylint: disable=broad-except
                failed += 1
                print(f"  {name}: FAILED: {type(error).__name__} {error}")
    print(f"{len(JOURNEYS)-failed} of {len(JOURNEYS)} journeys complete in {time.time()-start:.0f} s")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
