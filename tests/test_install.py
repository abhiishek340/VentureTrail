import json
import subprocess
import sys

from support import TempCase
from vtlib import install


class InstallTests(TempCase):
    def setUp(self):
        super().setUp()
        self.folder = self.dir/"skills"
        self.home = self.folder/"venture-trail"

    def test_installed_copy_works_alone_and_leaves_cleanly(self):
        install.install(self.folder)
        run = subprocess.run([sys.executable, str(self.home/"scripts/vt.py"), "check"], cwd=self.dir, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, universal_newlines=True, check=False)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertEqual(install.changed(self.home), [])
        self.assertEqual(install.remove(self.folder)["kept"], [])
        self.assertEqual(list(self.dir.iterdir()), [self.folder])
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_neighbours_and_settings_are_untouched(self):
        self.folder.mkdir()
        (self.dir/"settings.json").write_text("{}")
        (self.folder/"other").mkdir()
        (self.folder/"other/SKILL.md").write_text("mine")
        install.install(self.folder)
        install.remove(self.folder)
        self.assertEqual(sorted(p.name for p in self.dir.rglob("*")), ["SKILL.md", "other", "settings.json", "skills"])

    def test_never_replaces_something_it_did_not_install(self):
        self.home.mkdir(parents=True)
        (self.home/"SKILL.md").write_text("mine")
        for act in (lambda: install.install(self.folder), lambda: install.install(self.folder, update=True), lambda: install.remove(self.folder)):
            with self.assertRaisesRegex(ValueError, "was not installed by this command"):
                act()
        self.assertEqual((self.home/"SKILL.md").read_text(), "mine")

    def test_update_needs_asking_and_refuses_edited_copies(self):
        install.install(self.folder)
        with self.assertRaisesRegex(ValueError, "exists already"):
            install.install(self.folder)
        install.install(self.folder, update=True)
        (self.home/"SKILL.md").write_text("edited")
        with self.assertRaisesRegex(ValueError, "edited after installation.*SKILL.md"):
            install.install(self.folder, update=True)
        self.assertEqual((self.home/"SKILL.md").read_text(), "edited")

    def test_removal_keeps_added_and_edited_files(self):
        install.install(self.folder)
        (self.home/"SKILL.md").write_text("edited")
        (self.home/"notes.txt").write_text("mine")
        self.assertEqual(install.remove(self.folder)["kept"], ["SKILL.md", "notes.txt"])
        self.assertEqual(sorted(p.name for p in self.home.iterdir()), ["SKILL.md", "notes.txt"])

    def test_a_forged_list_cannot_reach_outside(self):
        install.install(self.folder)
        (self.dir/"precious.txt").write_text("keep")
        listed = json.loads((self.home/"installed.json").read_text())
        listed["files"]["../../precious.txt"] = install.sha(b"keep")
        (self.home/"installed.json").write_text(json.dumps(listed))
        with self.assertRaisesRegex(ValueError, "outside the skill"):
            install.remove(self.folder)
        self.assertTrue((self.dir/"precious.txt").exists())

    def test_links_are_refused(self):
        self.folder.mkdir()
        (self.dir/"elsewhere").mkdir()
        self.home.symlink_to(self.dir/"elsewhere")
        for act in (install.install, install.remove):
            with self.assertRaises(ValueError):
                act(self.folder)
