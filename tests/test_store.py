import sqlite3
import stat

from support import Clock, TempCase
from vtlib.store import SCHEMA, Ledger


class SchemaTests(TempCase):
    def test_new_file_is_versioned_and_private(self):
        path = self.dir/"a.db"
        Ledger(path).close()
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        db = sqlite3.connect(path)
        self.addCleanup(db.close)
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], SCHEMA)

    def test_reopening_keeps_the_file(self):
        path = self.dir/"a.db"
        Ledger(path).close()
        before = path.read_bytes()
        Ledger(path).close()
        self.assertEqual(before, path.read_bytes())

    def test_unrelated_database_is_refused_untouched(self):
        path = self.dir/"other.db"
        db = sqlite3.connect(path)
        db.execute("CREATE TABLE customers(id)")
        db.commit()
        db.close()
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, "not a VentureTrail database"):
            Ledger(path)
        self.assertEqual(before, path.read_bytes())

    def test_newer_schema_is_refused(self):
        path = self.dir/"new.db"
        Ledger(path).close()
        db = sqlite3.connect(path)
        db.execute(f"PRAGMA user_version={SCHEMA+1}")
        db.close()
        with self.assertRaisesRegex(ValueError, "Upgrade VentureTrail"):
            Ledger(path)
