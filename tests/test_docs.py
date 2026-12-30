"""Links and commands in the documentation must exist."""
import re
import unittest

from support import ROOT
from vtlib import cli

PAGES = [p for p in [*ROOT.glob("*.md"), *(ROOT/"docs").glob("*.md"), *(ROOT/"examples").glob("*.md"), ROOT/"skills/venture-trail/SKILL.md"]
         if p.name != "BUILD.md"]


class DocumentTests(unittest.TestCase):
    def test_local_links_lead_somewhere(self):
        for page in PAGES:
            for target in re.findall(r"\]\(([^)#\s]+)", page.read_text(encoding="utf-8")):
                if not target.startswith("http"):
                    with self.subTest(page=page.name, target=target):
                        self.assertTrue((page.parent/target).exists())

    def test_commands_exist(self):
        found = set()
        for page in PAGES:
            for code in re.findall(r"```(?:bash|console)\n(.*?)```|`([^`\n]+)`", page.read_text(encoding="utf-8"), re.S):
                found |= set(re.findall(r"(?:vt\.py|\bVT|(?:^|\n)vt) ([a-z][a-z-]+)", "\n".join(code)))
        self.assertGreater(len(found), 15)
        self.assertEqual(found-set(cli.COMMANDS), set())

    def test_files_named_as_evidence_exist(self):
        text = (ROOT/"docs/ROADMAP.md").read_text(encoding="utf-8")
        for name in re.findall(r"`(test_\w+)`", text):
            self.assertTrue((ROOT/f"tests/{name}.py").exists(), name)
