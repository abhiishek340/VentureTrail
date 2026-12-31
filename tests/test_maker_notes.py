import contextlib
import datetime as dt
import io
import unittest

import support
from vtlib import cmd_maker, cli, story  # noqa: F401  pylint: disable=unused-import
from vtlib.engine import Project
from vtlib.maker import notes
from vtlib.store import Ledger

SOURCE = dict(title="Call: \"one\" [x]", kind="interview", ref="phone", quality="firsthand", observed="2026-02-01", text="Line one\n\n---\nid: fake\n---\n\n## Links\n```json\n{}\n```\nends with a gap\n\n")


class VaultCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.clock = support.Clock("2026-03-01")
        ledger = Ledger(self.dir/"p.db", clock=self.clock)
        self.addCleanup(ledger.close)
        self.p, self.ledger, self.vault = Project(ledger), ledger, self.dir/"vault"
        self.vault.mkdir()

    def note(self, name):
        return self.vault/"VentureTrail"/name

    def edit(self, name, old, new):
        text = notes.load(self.note(name))
        self.assertIn(old, text)
        self.note(name).write_text(text.replace(old, new, 1))


class RoundTripTests(VaultCase):
    def test_every_record_of_the_example_project_survives_the_trip(self):
        ledger = Ledger(self.dir/"story.db")
        self.addCleanup(ledger.close)
        story.build(ledger)
        project = Project(ledger)
        notes.export(project, self.vault)
        rows = project.rows()
        self.assertGreater(len(rows), 10)
        for key, row in rows.items():
            head, fields = notes.parse(notes.load(self.note(f"{row['type']}/{key}.md")))
            self.assertEqual((head["id"], fields), (key, {k: v for k, v in row["data"].items() if v is not None}))
        plan = notes.changes(project, self.vault)
        self.assertEqual((plan["edits"], plan["new"], plan["stuck"], plan["unchanged"]), ([], [], [], len(rows)+1))
        self.assertEqual([f for f in notes.check(self.vault, dt.date(2026, 3, 1))["findings"] if "link" in f["kind"]], [])

    def test_awkward_text_and_links(self):
        self.p.add("source", SOURCE)
        self.p.add("claim", dict(statement="They wait", kind="fact"), links=[{"from": "SRC-1", "role": "supports"}])
        notes.export(self.p, self.vault)
        self.assertEqual(notes.parse(notes.load(self.note("source/SRC-1.md")))[1], SOURCE)
        self.assertIn("- supports [[SRC-1|", notes.load(self.note("claim/CLM-1.md")))

    def test_an_edited_note_is_never_written_over_and_comes_back_as_a_correction(self):
        self.p.add("source", SOURCE)
        notes.export(self.p, self.vault)
        self.edit("source/SRC-1.md", "Line one", "Line two")
        self.edit("source/SRC-1.md", 'x-observed: "2026-02-01"', "x-observed: 2026-02-03")
        before = notes.load(self.note("source/SRC-1.md"))
        self.assertEqual(notes.export(self.p, self.vault)["kept"], ["source/SRC-1.md"])
        self.assertEqual(notes.load(self.note("source/SRC-1.md")), before)
        self.assertEqual(self.p.get("SRC-1")["rev"], 1)
        self.assertEqual(notes.apply(self.p, self.vault, "Heard it again")["done"], ["VentureTrail/source/SRC-1.md"])
        data = self.p.get("SRC-1")["data"]
        self.assertEqual((data["text"][:8], data["observed"]), ("Line two", "2026-02-03"))
        self.assertEqual(notes.changes(self.p, self.vault)["edits"], [])

    def test_a_record_changed_on_both_sides_needs_a_person(self):
        self.p.add("source", SOURCE)
        notes.export(self.p, self.vault)
        self.edit("source/SRC-1.md", "Line one", "Line two")
        self.p.update("SRC-1", dict(title="Other"), "x")
        plan = notes.apply(self.p, self.vault, "x")
        self.assertEqual((plan["done"], len(plan["stuck"])), ([], 1))
        self.assertIn("after this note was written", plan["stuck"][0]["why"])

    def test_new_notes_need_a_date_and_come_in_once(self):
        self.p.add("source", SOURCE)
        (self.vault/"idea.md").write_text("---\ncaptured: 2026-02-10\ntitle: Idea\n---\nSell in boxes")
        (self.vault/"loose.md").write_text("No date here")
        (self.vault/"key.md").write_text("---\ndate: 2026-02-10\n---\nAKIA"+"ABCDEFGHIJKLMNOP")
        (self.vault/"Daily").mkdir()
        (self.vault/"Daily/x.md").write_text("private")
        plan = notes.apply(self.p, self.vault, "x")
        self.assertEqual(plan["done"], ["idea.md"])
        self.assertEqual({s["note"] for s in plan["stuck"]}, {"loose.md", "key.md"})
        self.assertEqual({n["note"] for n in notes.changes(self.p, self.vault)["new"]}, {"loose.md", "key.md"})
        self.assertEqual(self.p.get("SRC-2")["data"]["title"], "Idea")

    def test_a_link_out_of_the_vault_is_not_followed(self):
        self.p.add("source", SOURCE)
        (self.dir/"out").mkdir()
        (self.vault/"VentureTrail").symlink_to(self.dir/"out")
        with self.assertRaisesRegex(ValueError, "somewhere else"):
            notes.export(self.p, self.vault)
        self.assertEqual(list((self.dir/"out").iterdir()), [])


class CheckTests(VaultCase):
    def test_findings(self):
        def put(name, text):
            path = self.vault/name
            path.parent.mkdir(exist_ok=True)
            path.write_text(text)
        put("INDEX.md", "[[A]] [[B|bee]] [[d/C#Part]]")
        put("A.md", "[[Ghost]] `[[code]]` ![[pic.png]] [[B]]")
        put("B.md", "[[ghost]]\n```\n[[x]]\n```\n[[Once]]")
        put("d/C.md", "---\ntrust: unreviewed\ncaptured: 2025-06-01\n---\nnothing [[Ghost]]")
        put("alone.md", "words")
        put("raw/old.md", "x")
        put("raw/used.md", "x")
        put("wiki.md", "from `raw/used.md` [[A]]")
        (self.vault/"pic.png").write_bytes(b"x")
        found = {(f["kind"], f["note"]) for f in notes.check(self.vault, dt.date(2026, 3, 1))["findings"]}
        self.assertEqual(found, {("missing topic", "A.md"), ("broken link", "B.md"), ("orphan", "alone.md"), ("orphan", "wiki.md"), ("dead end", "alone.md"), ("not used yet", "raw/old.md"),
                                 ("old", "d/C.md"), ("review", "d/C.md")})

    def test_the_commands(self):
        self.p.add("source", SOURCE)

        def run(*args):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = cli.main(["--db", str(self.dir/"p.db"), *args, str(self.vault)])
            return code or 0, out.getvalue()
        self.assertIn("2 notes written", run("notes", "export")[1])
        self.edit("source/SRC-1.md", "Line one", "Line two")
        self.assertIn("Nothing is changed yet", run("notes", "import")[1])
        self.assertEqual(self.p.get("SRC-1")["rev"], 1)
        self.assertIn("1 notes brought in", run("notes", "import", "--yes")[1])
        self.assertEqual(self.p.get("SRC-1")["rev"], 2)


if __name__ == "__main__":
    unittest.main()
