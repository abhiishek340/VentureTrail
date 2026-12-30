import os
import sqlite3
import stat

from support import Clock, TempCase
from vtlib import keep
from vtlib.store import Ledger


class KeepTests(TempCase):
    def setUp(self):
        super().setUp()
        self.path = self.dir/"p.db"
        self.write("one")

    def write(self, text):
        ledger = Ledger(self.path, clock=Clock())
        with ledger.change("note") as ch:
            ch.put("note", "note", {"data": {"text": text}})
        ledger.close()

    def text(self, path=None):
        ledger = Ledger(path or self.path)
        try:
            return ledger.rows()["note"]["data"]["text"]
        finally:
            ledger.close()

    def test_backup_and_restore_round_trip(self):
        counts = keep.backup(self.path, self.dir/"b.db")
        self.assertEqual(counts, dict(projects=1, revisions=1))
        self.assertEqual(stat.S_IMODE((self.dir/"b.db").stat().st_mode), 0o600)
        self.write("two")
        result = keep.restore(self.dir/"b.db", self.path)
        self.assertEqual(self.text(), "one")
        self.assertEqual(self.text(result["kept"]), "two")

    def test_backup_never_overwrites(self):
        (self.dir/"b.db").write_text("mine")
        with self.assertRaisesRegex(ValueError, "already exists"):
            keep.backup(self.path, self.dir/"b.db")
        self.assertEqual((self.dir/"b.db").read_text(), "mine")

    def test_restore_into_a_missing_location(self):
        keep.backup(self.path, self.dir/"b.db")
        keep.restore(self.dir/"b.db", self.dir/"new/p.db")
        self.assertEqual(self.text(self.dir/"new/p.db"), "one")

    def test_damaged_backup_is_refused_and_current_data_kept(self):
        keep.backup(self.path, self.dir/"b.db")
        db = sqlite3.connect(self.dir/"b.db")
        db.execute("DROP TRIGGER revisions_no_update")
        db.execute("UPDATE revisions SET body=replace(body,'one','ten')")
        db.commit()
        db.close()
        with self.assertRaisesRegex(ValueError, "note revision 1 was altered"):
            keep.restore(self.dir/"b.db", self.path)
        self.assertEqual(self.text(), "one")

    def test_truncated_backup_is_refused(self):
        keep.backup(self.path, self.dir/"b.db")
        os.truncate(self.dir/"b.db", 5000)
        with self.assertRaises((ValueError, sqlite3.Error)):
            keep.restore(self.dir/"b.db", self.path)
        self.assertEqual(self.text(), "one")

    def test_removed_revision_is_noticed(self):
        self.write("two")
        self.write("three")
        db = sqlite3.connect(self.path)
        db.execute("DROP TRIGGER revisions_no_delete")
        db.execute("DELETE FROM revisions WHERE rev=2")
        db.commit()
        db.close()
        with self.assertRaisesRegex(ValueError, "out of sequence"):
            keep.check(self.path)

    def test_restoring_a_file_onto_itself_is_refused(self):
        with self.assertRaisesRegex(ValueError, "same file"):
            keep.restore(self.path, self.path)
