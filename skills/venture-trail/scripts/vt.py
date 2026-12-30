"""VentureTrail. Offline decision records with evidence. Python 3.9+."""
import sys
from contextlib import closing

if sys.version_info < (3, 9):
    sys.exit("VentureTrail needs Python 3.9 or newer.")

import datetime as dt

from vtlib import engine, graph, guides, stages
from vtlib.cli import main
from vtlib.guides import audit, guide, pretty
from vtlib.stages import STEPS, route
from vtlib.state import assess
from vtlib.store import Ledger
from vtlib.values import require

__all__ = ["STEPS", "audit", "closing", "connect", "current", "graph", "guide", "history", "judged", "main", "next_step",
           "pretty", "prompt", "report", "require", "route", "save", "status", "template"]


def connect(path, project=None, **options):
    return Ledger(path, project, **options)


def judged(rows, day=None):
    """States of the given rows, judged on a day (default: today)."""
    return assess(rows, day or dt.datetime.now(dt.timezone.utc).date())


def status(rows):
    return stages.status(rows, judged(rows))


def next_step(goal, rows):
    return stages.next_step(goal, rows, judged(rows))


def template(key, rows):
    return stages.template(key, rows, judged(rows))


def prompt(key, rows):
    return guides.prompt(key, rows, judged(rows))


def report(rows):
    return guides.report(rows, judged(rows))


def current(ledger):
    """Latest revision of every record in the project."""
    return ledger.rows()


def history(ledger):
    return ledger.history()


def save(ledger, item, reason=None):
    """Record a completed template and return its revision id."""
    engine.Project(ledger).record_stage(item, reason)
    return ledger.rows()[item["step"]]["id"]


if __name__ == "__main__":
    sys.exit(main())
