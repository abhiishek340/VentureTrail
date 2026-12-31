"""The table of what came over from makerskills must name real files and tests, and each file must carry its notice."""
import importlib
import json
import unittest

import support
from vtlib import cmd_maker  # noqa: F401  pylint: disable=unused-import
from vtlib import commands

TABLE = json.loads((support.ROOT/"evaluation/makerskills_parity.json").read_text(encoding="utf-8"))


class ParityTests(unittest.TestCase):
    def test_every_skill_has_one_honest_row(self):
        self.assertEqual(len({r["skill"] for r in TABLE["skills"]}), 26)
        for r in TABLE["skills"]:
            self.assertIn(r["status"], ("GUIDANCE_ONLY", "IMPLEMENTED", "STRUCTURALLY_VALIDATED", "FIXTURE_TESTED", "INTEGRATION_TESTED", "LIVE_VERIFIED", "BLOCKED"))
            self.assertTrue(r["limitations"] and r["verification"], r["skill"])
            self.assertEqual(r["status"] in ("FIXTURE_TESTED", "INTEGRATION_TESTED", "LIVE_VERIFIED"), bool(r["tests"]), r["skill"])

    def test_named_files_and_tests_exist(self):
        for r in TABLE["skills"]:
            for file in r["new_files"]:
                self.assertTrue((support.ROOT/file).is_file(), file)
            for name in r["tests"]:
                module, _, case = name.partition(".")
                self.assertTrue(hasattr(importlib.import_module(module), case or "__name__"), name)

    def test_each_file_that_names_the_source_carries_the_full_notice(self):
        named = {f for r in TABLE["skills"] if r["reused"] for f in r["new_files"]}
        for name in sorted(named):
            if name.startswith("tests/") or not name.endswith(".py") or name.endswith(("cmd_maker.py", "markup.py", "yaml_lite.py")):  # Written here.
                continue
            text = (support.ROOT/name).read_text(encoding="utf-8")
            for part in ("github.com/coreyhaines31/makerskills", TABLE["source"]["commit"], "MIT License", "Copyright (c) 2026 Corey Haines", "Changed for VentureTrail"):
                self.assertIn(part, text, name)

    def test_commands_that_use_the_network_say_whom_they_contact(self):
        for name in ("ci audit", "ci steps", "ci repos", "domain check", "post read"):
            self.assertRegex(commands.COMMANDS[name]["help"], r"[Cc]ontacts|[Rr]eads? api\.github\.com|Reads api")


if __name__ == "__main__":
    unittest.main()
