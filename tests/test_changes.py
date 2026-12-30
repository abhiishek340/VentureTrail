import sqlite3
import subprocess
import sys
import threading

from support import SCRIPTS, Clock, TempCase
from vtlib.store import Ledger


class ChangeTests(TempCase):
    def setUp(self):
        super().setUp()
        self.path = self.dir/"p.db"
        self.ledger = self.open()

    def open(self):
        ledger = Ledger(self.path, clock=Clock())
        self.addCleanup(ledger.close)
        return ledger

    def write(self, record="note", data=None, ledger=None, expect=None, **options):
        with (ledger or self.ledger).change("test", **options) as ch:
            if not ch.replayed:
                ch.put(record, "note", {"data": data or {"text": "one"}}, expect=expect)
        return ch

    def test_revisions_accumulate(self):
        self.write()
        self.write(data={"text": "two"})
        self.assertEqual([r["data"]["text"] for r in self.ledger.history("note")], ["one", "two"])
        self.assertEqual(self.ledger.rows()["note"]["rev"], 2)

    def test_failure_leaves_no_trace(self):
        with self.assertRaises(RuntimeError):
            with self.ledger.change("half done") as ch:
                ch.put("a", "note", {"data": {}})
                raise RuntimeError("stop")
        self.assertEqual(self.ledger.rows(), {})
        self.assertEqual(self.ledger.projects(), [])
        self.write()

    def test_preview_leaves_no_trace(self):
        ch = self.write(preview=True)
        self.assertEqual(ch.touched, ["note"])
        self.assertEqual(self.ledger.rows(), {})

    def test_change_without_effect_is_not_recorded(self):
        with self.ledger.change("nothing"):
            pass
        self.assertEqual(self.ledger.changes(), [])

    def test_stale_expectation_is_a_conflict(self):
        first = self.write()
        read = self.ledger.rows()["note"]["id"]
        self.write(data={"text": "someone else"}, ledger=self.open())
        with self.assertRaisesRegex(ValueError, "changed since you read it"):
            self.write(data={"text": "mine"}, expect=read)
        with self.assertRaisesRegex(ValueError, "changed since you read it"):
            self.write(expect=0)
        self.assertEqual(self.ledger.rows()["note"]["data"]["text"], "someone else")
        self.assertEqual(first.touched, ["note"])

    def test_retry_with_the_same_key_writes_once(self):
        first = self.write(request="k1", payload={"x": 1})
        again = self.write(request="k1", payload={"x": 1})
        self.assertTrue(again.replayed)
        self.assertEqual(first.id, again.id)
        self.assertEqual(len(self.ledger.history()), 1)

    def test_reusing_a_key_for_other_content_is_an_error(self):
        self.write(request="k1", payload={"x": 1})
        with self.assertRaisesRegex(ValueError, "different change"):
            self.write(request="k1", payload={"x": 2})

    def test_history_cannot_be_rewritten_with_sql(self):
        self.write()
        for statement in ("UPDATE revisions SET body='{}'", "DELETE FROM revisions",
                          "UPDATE changes SET reason='x'", "DELETE FROM changes"):
            with self.assertRaises(sqlite3.Error):
                self.ledger.db.execute(statement)

    def test_as_of_hides_later_revisions(self):
        self.write()
        self.ledger.clock.set("2026-03-05")
        self.write(data={"text": "later"})
        day = self.ledger.clock.now.date().replace(day=4)
        self.assertEqual(self.ledger.rows(day)["note"]["data"]["text"], "one")

    def test_projects_do_not_see_each_other(self):
        self.write()
        self.ledger.create_project("Defaults")
        self.ledger.wanted = "defaults"
        self.assertEqual(self.ledger.rows(), {})
        self.write(data={"text": "other"})
        self.ledger.wanted = "default"
        self.assertEqual(self.ledger.rows()["note"]["data"]["text"], "one")

    def test_killed_process_leaves_the_last_complete_state(self):
        self.write()
        code = ("import os, sys; sys.path.insert(0, sys.argv[1])\n"
                "from vtlib.store import Ledger\n"
                "with Ledger(sys.argv[2]).change('crash') as ch:\n"
                "    [ch.put('r%d' % i, 'note', {'data': {'n': i, 'pad': 'x'*9000}}) for i in range(400)]\n"
                "    os._exit(9)\n")
        done = subprocess.run([sys.executable, "-c", code, str(SCRIPTS), str(self.path)], check=False)
        self.assertEqual(done.returncode, 9)
        after = self.open()
        self.assertEqual(list(after.rows()), ["note"])
        self.assertEqual(after.db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.write(data={"text": "still writable"}, ledger=after)

    def test_parallel_writers_all_land(self):
        self.write("seed")
        errors = []

        def work(n):
            ledger = Ledger(self.path)
            try:
                with ledger.change("parallel") as ch:
                    ch.put(f"w{n}", "note", {"data": {"n": n}})
            except Exception as error:  # reported below
                errors.append(error)
            finally:
                ledger.close()
        threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(self.ledger.rows()), 9)
