"""Write the worked examples in examples/ by running them. All data in them is made up.

    python3 tools/build_examples.py            run them and write the pages
    python3 tools/build_examples.py --check    run them and fail when a page no longer matches

Dates, codes and folders differ on every run and are ignored when comparing.
"""
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def day(offset):
    return (dt.date.today()+dt.timedelta(offset)).isoformat()


def text(name, content):
    return dict(file=name, content=content)


def answer(command, **data):
    return dict(command=command, data=data)


INTERVIEWS = """P1: I called four people last Friday to find our projector. It took all morning.
P2: Two weeks ago I wrote a reminder by hand for each late loan.
P3: We lost nothing this year. I would not pay for this.
"""
BUG_TEST = '''"""Refunds must lower the total once."""
from pathlib import Path
import sys
from totals import total
right = total([100, 50], [50]) == 100
body = "" if right else '<failure message="refund counted twice"/>'
Path("report.xml").write_text(f'<testsuite name="totals" tests="1" failures="{int(not right)}"><testcase classname="totals" name="one refund">{body}</testcase></testsuite>')
sys.exit(not right)
'''

PAGES = {
    "founder.md": ("A founder decides whether to go on", "Three orders came in and the rule was three. Is that enough to build?", [
        text("orders.csv", "order,library,paid\n1001,Alder Falls,240\n1002,Birch Bay,240\n1003,Birch Bay,240\n"),
        "init 'Gear reminders' --path existing",
        f"import orders.csv --observed {day(-3)} --quality firsthand --key order",
        "add calculation title='Paid pilots' formula=count_rows inputs='{}' --link 'uses:DAT-1.rows>inputs.rows'",
        "add claim statement='Libraries pay for reminders' kind=belief --link supports:CAL-1",
        f"decide 'Do we build it now?' --option Build --option 'Wait until spring' --choose Build --verdict go --because 'Three libraries paid' --worst 'We lose eight weeks' "
        f"--gives-up 'The school project' --link uses:CAL-1 --revisit {day(60)}",
        "One order is a duplicate. First look at the effect, without saving anything:",
        "exclude DAT-1 3 --reason 'Birch Bay was billed twice'",
        "CODE exclude DAT-1 3 --reason 'Birch Bay was billed twice'",
        "The count is worked out again. The decision keeps its text and waits for a person:",
        "today",
        "explain DEC-1"]),
    "engineer.md": ("An engineer fixes a bug in checked steps", "A plan hands out one step at a time, and a claim about tests has to match a real report.", [
        text("totals.py", "def total(prices, refunds):\n    return sum(prices)-2*sum(refunds)\n"),
        text("test_totals.py", BUG_TEST),
        "GIT",
        "init Shop --path existing",
        "ask --start 'Fix the bug where totals are wrong after a refund'",
        "run next RUN-1 cause",
        "Your assistant or you do the step and hand over the answer. Here, the cause:",
        answer("run done RUN-1 cause -", findings=[dict(text="total() subtracts every refund twice", basis="totals.py")], method="Read the function and tried one refund of 50 on 150",
               cannot_show=["Whether old invoices need correcting"], summary="A factor of two in totals.py."),
        "The test fails first, and its report is recorded for the exact commit:",
        "FAIL verify --report report.xml -- python3 test_totals.py",
        text("totals.py", "def total(prices, refunds):\n    return sum(prices)-sum(refunds)\n"),
        "GIT",
        "verify --report report.xml -- python3 test_totals.py",
        "run next RUN-1 fix",
        "A claim that does not match the report is refused:",
        dict(answer("FAIL run done RUN-1 fix -", files=["totals.py"], failure_cases=["Two refunds on one order"], summary="Each refund is subtracted once.",
                    tests=dict(command="python3 test_totals.py", revision="REVISION", passed=12, failed=0, skipped=0, receipt="RCP-2"))),
        answer("run done RUN-1 fix -", files=["totals.py"], failure_cases=["Two refunds on one order"], summary="Each refund is subtracted once.",
               tests=dict(command="python3 test_totals.py", revision="REVISION", passed=1, failed=0, skipped=0, receipt="RCP-2")),
        "run show RUN-1"]),
    "product.md": ("A product manager weighs interviews", "Three conversations, two in favor and one against. What do they show?", [
        text("notes.txt", INTERVIEWS),
        "init 'Lending desk' --path question",
        f"import notes.txt --observed {day(-6)} --quality firsthand",
        f"add interview participant=P1 observed={day(-7)} segment='Small library' basis=firsthand past_behavior='Called four people to find a projector'",
        f"add interview participant=P2 observed={day(-14)} segment='Small library' basis=firsthand past_behavior='Wrote a reminder by hand for each late loan'",
        f"add interview participant=P3 observed={day(-6)} segment='Small library' basis=firsthand past_behavior='Lost nothing this year and would not pay'",
        "add claim statement='Coordinators lose hours finding equipment' kind=belief --link supports:INT-1 --link supports:INT-2 --link contradicts:INT-3",
        "evidence",
        "research 'Do small libraries pay for loan reminders?'",
        "ask 'Turn what we heard into a short product requirements document'"]),
    "operator.md": ("An operator keeps the week in order", "Goals, facts that change, cash and a weekly page.", [
        "init 'Repair shop' --path existing",
        "onboard --goal 'Answer every quote within a day' --limit 'Two people, no new hires' --unknown 'Why do repeat customers leave?'",
        "remember 'Northline | price per part | 14' --since 2026-01-01",
        "remember 'Northline | price per part | 17' --since 2026-10-01",
        "remember 'Quotes sent after two days are rarely accepted' --kind lesson --applies-to quotes",
        "facts",
        "recall what does Northline charge",
        dict(command="calc runway -", data=dict(currency="USD", cash=18000, start="2027-01", receipts=[9000, 9000, 9500], payments=[11000, 11000, 11200], downside_pct=30)),
        "routine add 'Monday review' --do weekly --every week",
        "weekly",
        "ask 'write a procedure for answering quotes'"]),
}


def run(folder, command, stdin=None, fails=False):
    done = subprocess.run([sys.executable, str(ROOT/"vt.py"), *shlex.split(command)], cwd=folder, input=stdin, capture_output=True, text=True, check=False,
                          env={**os.environ, "PATH": os.pathsep.join([str(Path(sys.executable).parent), os.environ.get("PATH", "")]), "PYTHONDONTWRITEBYTECODE": "1"})
    out = (done.stdout+done.stderr).strip()
    if bool(done.returncode) != fails:
        raise SystemExit(f"FAILED: vt {command}\n{out}")
    return out


def tidy(out, folder):
    for real, shown in ((str(Path(folder).resolve()), "~/project"), (str(folder), "~/project"), (str(ROOT), "~/VentureTrail"), (sys.executable, "python3")):
        out = out.replace(real, shown)
    return "\n".join(line.rstrip() for line in out.splitlines())


def git(folder):
    quiet = dict(cwd=folder, check=True, capture_output=True, text=True)
    if not (Path(folder)/".git").exists():
        subprocess.run(["git", "init", "-q"], **quiet)
        (Path(folder)/".gitignore").write_text(".venturetrail/\nreport.xml\n__pycache__/\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], **quiet)
    subprocess.run(["git", "-c", "user.name=Example", "-c", "user.email=example@example.com", "-c", "commit.gpgsign=false", "commit", "-qm", "Example"], **quiet)
    return subprocess.run(["git", "rev-parse", "HEAD"], **quiet).stdout.strip()


def page(name):
    title, about, steps = PAGES[name]
    out = [f"# {title}", f"{about} Copied from a real run by `tools/build_examples.py`. The data is made up. `vt` stands for `python3 ~/VentureTrail/vt.py`."]
    revision = ""
    with tempfile.TemporaryDirectory() as folder:
        last = ""
        for step in steps:
            if step == "GIT":
                revision = git(folder)
                continue
            if isinstance(step, dict) and "file" in step:
                (Path(folder)/step["file"]).write_text(step["content"], encoding="utf-8")
                out.append(f"`{step['file']}`:\n\n```text\n{step['content'].rstrip()}\n```")
                continue
            command, stdin = (step["command"], json.dumps(step["data"], indent=1).replace("REVISION", revision)) if isinstance(step, dict) else (step, None)
            first = command.split()[0]
            if first.endswith(("CODE", "FAIL")):
                command = command[5:]
            elif not first.islower():
                out.append(command)
                continue
            if first == "CODE":
                command += " --confirm "+re.search(r"--confirm (\w+)", last).group(1)
            last = tidy(run(folder, command, stdin, first == "FAIL"), folder)
            shown = f"$ vt {command}"+(f" <<'END'\n{stdin}\nEND" if stdin else "")
            out.append(f"```console\n{shown}\n{last}\n```")
    return "\n\n".join(out)+"\n"


def same(value):
    for pattern in (r"\d{4}-\d\d-\d\d(?:T[\d:.+]+)?", r"\b[0-9a-f]{40}\b", r"\b[0-9a-f]{7,16}\b", r"python3?[\d.]*"):
        value = re.sub(pattern, "*", value)
    return value


def main(argv):
    with ThreadPoolExecutor(4) as pool:
        made = dict(zip(PAGES, pool.map(page, PAGES)))
    stale = []
    for name, new in made.items():
        path = ROOT/"examples"/name
        if not path.exists() or same(path.read_text(encoding="utf-8")) != same(new):
            stale.append(name)
            if "--check" not in argv:
                path.write_text(new, encoding="utf-8")
    if stale and "--check" in argv:
        raise SystemExit(f"FAILED: examples no longer match a real run: {', '.join(stale)}. Read the difference, then run python3 tools/build_examples.py")
    print(f"Written: {', '.join(stale)}" if stale else f"{len(made)} examples match a real run")


if __name__ == "__main__":
    main(sys.argv[1:])
