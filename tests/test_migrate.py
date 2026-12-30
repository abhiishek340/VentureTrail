import json
import sqlite3
import subprocess
import sys

from support import ROOT, SCRIPTS, TempCase
from vtlib import keep, stages
from vtlib.engine import Project
from vtlib.store import Ledger

# Written by the first release after its own duplicate-order demo.
EVENTS = json.loads((ROOT/"tests/fixtures/starter-events.json").read_text())


class MigrationTests(TempCase):
    def setUp(self):
        super().setUp()
        self.path = self.dir/"project.db"
        self.make(EVENTS)

    def make(self, events):
        db = sqlite3.connect(self.path)
        db.execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, content TEXT NOT NULL)")
        db.executemany("INSERT INTO events(content) VALUES(?)", [(json.dumps(e),) for e in events])
        db.commit()
        db.close()

    def test_every_revision_and_state_survives(self):
        original = self.path.read_bytes()
        done = keep.migrate(self.path)
        self.assertEqual(done["revisions"], len(EVENTS))
        with open(done["kept"], "rb") as f:
            self.assertEqual(f.read(), original)
        ledger = Ledger(self.path)
        self.addCleanup(ledger.close)
        history = ledger.history()
        self.assertEqual([h["data"] for h in history], [e["data"] for e in EVENTS])
        self.assertEqual([h["recorded"] for h in history], [e["recorded"] for e in EVENTS])
        states = stages.status(ledger.rows(), Project(ledger).states())
        self.assertEqual({k for k, v in states.items() if v == "stale"},
                         {"decide", "spec", "verify", "launch", "review", "board"})

    def test_a_current_project_stays_current(self):
        """The first release had fewer links. A missing one is not a change."""
        sys.path.insert(0, str(ROOT/"evaluation"))
        import replay
        old, path = replay.Starter(), self.dir/"whole.db"
        self.addCleanup(old.close)
        disk = replay.starter_engine.connect(path)
        old.db.backup(disk)
        disk.close()
        keep.migrate(path)
        ledger = Ledger(path)
        self.addCleanup(ledger.close)
        states = Project(ledger).states()
        self.assertEqual(len(states), 13)
        self.assertEqual({k for k, v in states.items() if v["state"] != "current"}, set())

    def test_failed_migration_changes_nothing(self):
        self.make([dict(EVENTS[0], step="unheard-of")])
        original = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "Unknown stage"):
            keep.migrate(self.path)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual([p.name for p in self.dir.iterdir()], ["project.db"])

    def test_command_line_upgrades_and_continues(self):
        run = subprocess.run([sys.executable, str(SCRIPTS/"vt.py"), "--db", str(self.path), "next", "launch"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, check=True)
        self.assertIn("original is kept at", run.stderr)
        self.assertTrue(run.stdout.startswith("decide (stale)"), run.stdout)

    def test_current_files_are_not_migrated(self):
        other = self.dir/"now.db"
        Ledger(other).close()
        self.assertFalse(keep.is_starter(other))
        self.assertFalse(keep.is_starter(self.dir/"absent.db"))
