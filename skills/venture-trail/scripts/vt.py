"""VentureTrail. Offline decision records with evidence. Python 3.9+."""
import sys
from contextlib import closing

if sys.version_info < (3, 9):
    sys.exit("VentureTrail needs Python 3.9 or newer.")

from vtlib import engine, graph
from vtlib.cli import main
from vtlib.guides import audit, guide, pretty, prompt, report
from vtlib.stages import STEPS, next_step, route, status, template
from vtlib.store import Ledger
from vtlib.values import require

__all__ = ["STEPS", "audit", "closing", "connect", "current", "graph", "guide", "history", "main", "next_step",
           "pretty", "prompt", "report", "require", "route", "save", "status", "template"]


def connect(path, project=None, **options):
    return Ledger(path, project, **options)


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
