"""Shared test setup. Puts the packaged engine on the import path."""
import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT/"skills/venture-trail/scripts"
for entry in (str(ROOT), str(SCRIPTS)):
    if entry not in sys.path:
        sys.path.insert(0, entry)


class Clock:
    """A clock tests can move, so date rules do not depend on the day they run."""
    def __init__(self, day="2026-03-01"):
        self.set(day)

    def set(self, day):
        self.now = dt.datetime.fromisoformat(day+"T12:00:00+00:00")

    def __call__(self):
        self.now += dt.timedelta(seconds=1)
        return self.now


class TempCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
