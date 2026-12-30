"""Regular reports. Nothing runs by itself: `routine run` does what is due, and a person decides who calls it and when.

A routine only writes a report file on this computer. It cannot send, spend or change records.
"""
import datetime as dt
import re
import shlex
import sys
from pathlib import Path

from . import auto, reports, runs
from .views import later, live
from .values import date

DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
FOLDER = Path(".venturetrail/reports")
WORK = {"today": "What needs attention", "weekly": "The last seven days", "monthly": "The last month against the goals", "conflicts": "Records that disagree", "ready": "Release checks"}


def due_since(data, today):
    """The day on which this routine was last due, on or before today."""
    if data["every"] == "day":
        return today
    if data["every"] == "week":
        return today-dt.timedelta(days=(today.weekday()-DAYS.index(data.get("weekday") or "monday")) % 7)
    return today.replace(day=1)


def is_due(row, today):
    data = row["data"]
    begun = dt.date.fromisoformat(row["data"]["begins"])
    when = due_since(data, today)
    return data["status"] == "active" and when >= begun and (not data.get("last") or data["last"] < when.isoformat())


def waiting(rows, today):
    return {k: r for k, r in live(rows, "routine").items() if is_due(r, today)}


def write(project, what):
    """The report as text."""
    ledger = project.ledger
    rows, day = project.rows(), ledger.today()
    states = project.states(rows)
    if what == "monthly":
        return reports.monthly(ledger, rows, states, day)
    if what == "weekly":
        return reports.weekly(ledger, rows, states, day, date(later(day, -7)), runs.attention(project, rows, states))
    found, _ = auto.compute(project, what, "")
    lines = next((v for v in found.values() if isinstance(v, list)), [])
    if what == "today":
        lines = lines+[f"{i['title']} ({i['record']}): {i['why']}. {i['action']}" for i in runs.attention(project, rows, states)]
    return f"# {WORK[what]} · {day}\n\n{found['summary']}\n\n"+"\n".join(f"- {line}" for line in lines)+"\n"


def run_due(project, base="."):
    """Write every report that is due, once, however many times it was missed. Returns the files."""
    done, today = [], project.ledger.today()
    for key, row in waiting(project.rows(), today).items():
        folder = Path(base)/FOLDER
        folder.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^a-z0-9]+", "-", row["data"]["title"].casefold()).strip("-") or key.casefold()
        path = folder/f"{today}-{name}.md"
        path.write_text(write(project, row["data"]["work"]), encoding="utf-8")
        project.update(key, dict(last=today.isoformat()), f"Ran {row['data']['title']}")
        done.append(dict(routine=key, title=row["data"]["title"], file=str(path)))
    return done


def setup(folder, program, database):
    """Text a person can put into their own scheduler. Nothing is installed here."""
    call = [sys.executable, str(program), "--db", str(database), "routine", "run"]
    line = f"0 9 * * * cd {shlex.quote(str(folder))} && {' '.join(map(shlex.quote, call))}"
    return (f"To run what is due every day at 9:00, add this line yourself with `crontab -e` (macOS and Linux):\n\n{line}\n\n"
            f"On Windows, create a daily task in Task Scheduler with this command, started in {folder}:\n\n{' '.join(chr(34)+c+chr(34) if ' ' in c else c for c in call)}\n\n"
            "To stop it, remove that line or task. To pause one report: routine pause NUMBER. VentureTrail did not change your scheduler.")
