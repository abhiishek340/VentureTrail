"""The release tools must refuse what should not ship, and must not pass when nothing ran."""
import shutil
import sys
import zipfile

from support import ROOT, TempCase
sys.path.insert(0, str(ROOT/"tools"))
import build_archive  # noqa: E402  pylint: disable=wrong-import-position
import verify  # noqa: E402  pylint: disable=wrong-import-position


class ArchiveTests(TempCase):
    def copy(self):
        root = self.dir/"copy"
        for part in build_archive.PARTS:
            source = ROOT/part
            if source.is_dir():
                shutil.copytree(source, root/part, ignore=shutil.ignore_patterns("__pycache__"))
            else:
                root.mkdir(exist_ok=True)
                shutil.copy(source, root/part)
        return root

    def test_same_files_give_the_same_bytes(self):
        first = build_archive.build(self.dir/"a")
        self.assertEqual(first[1], build_archive.build(self.dir/"b", self.copy())[1])
        with zipfile.ZipFile(first[0]) as z:
            names = z.namelist()
        self.assertFalse([n for n in names if ".git/" in n or n.endswith((".db", ".pyc", "BUILD.md", "start.command"))])
        self.assertIn("LICENSE", {n.split("/")[-1] for n in names})

    def test_project_records_and_keys_never_ship(self):
        root = self.copy()
        (root/"docs/.venturetrail").mkdir()
        (root/"docs/.venturetrail/project.json").write_text("private")
        self.assertFalse([n for n in build_archive.contents(root) if "venturetrail/" in n])
        (root/"docs/project.db").write_text("private")
        with self.assertRaisesRegex(SystemExit, "project.db"):
            build_archive.build(self.dir/"out", root)
        (root/"docs/project.db").unlink()
        (root/"docs/notes.md").write_text("AKIA"+"ABCDEFGHIJKLMNOP")
        with self.assertRaisesRegex(SystemExit, "notes.md.*credential"):
            build_archive.build(self.dir/"out", root)

    def test_verification_fails_without_tests(self):
        root = self.copy()
        shutil.rmtree(root/"tests")
        (root/"tests").mkdir()
        with self.assertRaisesRegex(SystemExit, "no tests ran"):
            verify.tests(root)

    def test_verification_fails_on_a_changed_guide(self):
        root = self.copy()
        guide = root/"skills/venture-trail/references/market.md"
        guide.write_text(guide.read_text(encoding="utf-8")+"\nextra", encoding="utf-8")
        with self.assertRaisesRegex(SystemExit, "Changed: references/market.md"):
            verify.sources(root)
