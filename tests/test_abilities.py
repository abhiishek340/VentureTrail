"""The register of what works must follow from what is really there."""
import json
import re
import unittest

from support import ROOT, TempCase
from vtlib import abilities, api, catalog, engine, store, tooling


class RegisterTests(unittest.TestCase):
    def test_a_skill_is_as_checked_as_its_least_checked_script(self):
        made = lambda *states: [dict(status=s, helper=False) for s in states]  # noqa: E731
        self.assertEqual(abilities.skill_state([]), "GUIDANCE_ONLY")
        self.assertEqual(abilities.skill_state(made("FIXTURE_TESTED", "IMPLEMENTED")), "IMPLEMENTED")
        self.assertEqual(abilities.skill_state(made("FIXTURE_TESTED", "DEPRECATED")), "FIXTURE_TESTED")
        self.assertEqual(abilities.skill_state([dict(status="IMPLEMENTED", helper=True)]), "GUIDANCE_ONLY")

    def test_tested_means_that_samples_exist(self):
        for key, tool in tooling.scripts().items():
            if tool["status"] in ("FIXTURE_TESTED", "INTEGRATION_TESTED", "LIVE_VERIFIED") and not tool["helper"]:
                self.assertTrue(tool["cases"], key)
            if tool["status"] in ("BLOCKED", "DEPRECATED", "STRUCTURALLY_VALIDATED"):
                self.assertTrue(tool["problems"], f"{key} needs a reason")

    def test_features_name_their_proof(self):
        for part in abilities.features():
            with self.subTest(part["name"]):
                self.assertIn(part["status"], tooling.STATUS)
                self.assertTrue(part["proof"])
                for need in part.get("needs", ()):
                    self.assertRegex(need, r"^(program|package|key) \S+( or (program|package|key) \S+)*$")
                for name in re.findall(r"tests/(\w+\.py)", part["proof"]):
                    self.assertTrue((ROOT/"tests"/name).is_file(), name)

    def test_missing_needs_are_noticed(self):
        self.assertTrue(abilities.ready([]))
        self.assertFalse(abilities.ready(["program no-such-program-here"]))
        self.assertTrue(abilities.ready(["key NO_SUCH_KEY_HERE or package json"]))

    def test_the_inventory_covers_everything(self):
        saved = json.loads((ROOT/"catalog/capabilities.json").read_text(encoding="utf-8"))
        self.assertEqual(set(saved["skills"]), {e["id"] for e in catalog.built_in().values()})
        self.assertEqual(set(saved["scripts"]), set(tooling.scripts()))
        self.assertEqual({k: v["status"] for k, v in saved["scripts"].items()}, {k: v["status"] for k, v in tooling.scripts().items()}, "Run tools/build_inventory.py")
        self.assertTrue(all(v["license"] in ("MIT", "Apache-2.0", "BSD") and not v["packages"] for v in saved["scripts"].values()))


class PageTests(TempCase):
    def setUp(self):
        super().setUp()
        ledger = store.Ledger(self.dir/"p.db")
        self.addCleanup(ledger.close)
        ledger.create_project("Kits")
        self.p = engine.Project(ledger, base=self.dir)

    def test_run_and_keep_from_the_page(self):
        body = dict(id="statistical-significance/hypothesis_tester", args=["--test", "ztest", "--control-n", "5000", "--control-x", "250", "--treatment-n", "5000", "--treatment-x", "310"])
        self.assertNotIn("record", api.WRITES["use"](self.p, body))
        self.assertEqual(api.WRITES["use"](self.p, dict(body, save=True))["record"], "SRC-1")

    def test_the_page_cannot_reach_files(self):
        (self.dir/"mine.json").write_text('{"secret": 1}', encoding="utf-8")
        got = api.WRITES["use"](self.p, dict(id="financial-analysis/ratio_calculator", args=[str(self.dir/"mine.json")]))
        self.assertNotEqual(got["code"], 0)
        with self.assertRaisesRegex(ValueError, "leads out"):
            api.WRITES["use"](self.p, dict(id="financial-analysis/ratio_calculator", files={"../x": "1"}))

    def test_everything_the_pages_ask_for(self):
        self.assertGreater(len(api.READS["tools"](self.p, {})["tools"]), 100)
        self.assertIn("usage", api.READS["tools"](self.p, dict(id="statistical-significance/hypothesis_tester"))["options"])
        found = api.READS["abilities"](self.p, {})
        self.assertEqual(sum(found["skills"].values()), found["total"]["skills"])


if __name__ == "__main__":
    unittest.main()
