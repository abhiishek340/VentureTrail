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


class ProjectTests(TempCase):
    def setUp(self):
        super().setUp()
        self.ledger = Ledger(":memory:", clock=Clock())
        self.addCleanup(self.ledger.close)

    def test_identifier_is_stable_and_not_derived_from_the_name(self):
        project = self.ledger.create_project("Acme Pilot")
        self.assertEqual(project["slug"], "acme-pilot")
        self.assertRegex(project["id"], r"^[0-9a-f]{32}$")
        self.ledger.wanted = project["id"]
        self.assertEqual(self.ledger.project()["name"], "Acme Pilot")

    def test_names_that_differ_only_in_case_are_refused(self):
        self.ledger.create_project("Acme Pilot")
        with self.assertRaisesRegex(ValueError, "already uses the short name"):
            self.ledger.create_project("acme  pilot!")

    def test_a_near_miss_never_selects_another_project(self):
        self.ledger.create_project("Acme Pilot")
        self.ledger.create_project("Acme Pilots")
        self.ledger.wanted = "acme-pilt"
        with self.assertRaisesRegex(ValueError, "Did you mean acme-pilot"):
            self.ledger.project()

    def test_ambiguous_file_asks_for_a_project(self):
        self.ledger.create_project("One")
        self.ledger.create_project("Two")
        with self.assertRaisesRegex(ValueError, "--project: one, two"):
            self.ledger.project()
