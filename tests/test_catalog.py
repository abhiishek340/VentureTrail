import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  pylint: disable=unused-import
from vtlib import catalog

REPO = Path(__file__).resolve().parents[1]


class CatalogTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)

    def own(self, key="my-skill", manifest=None, **files):
        """A project's own skill, copied from a built-in one and changed."""
        home = self.base/catalog.LOCAL/key
        home.mkdir(parents=True)
        entry = {k: v for k, v in catalog.get("clean-commit-series").items() if k in catalog.KNOWN and k not in ("files", "source", "related")}
        entry.update(id=key, name=key, permissions=[], **(manifest or {}))
        (home/"skill.json").write_text(json.dumps(entry))
        (home/"SKILL.md").write_text(f"---\nname: {key}\ndescription: A test\n---\n"+"word "*80+files.pop("body", ""))
        for name, text in files.items():
            (home/name.replace("__", ".")).write_text(text)
        return home

    def wrong(self, home):
        return catalog.problems(catalog.read_manifest(home/"skill.json"), home)

    def test_a_copied_skill_brings_its_license_and_still_counts_as_unedited(self):
        target = self.base/"skills"
        for key in ("mcp-server-building", "structural-code-rewrite"):
            catalog.copy_to([key], target)
            terms = catalog.get(key)["source"]["license_file"]
            self.assertEqual((target/key/"LICENSE").read_bytes(), (catalog.HOME/terms).read_bytes())
        self.assertEqual(len(catalog.refresh(target)["current"]), 2)
        self.assertEqual(catalog.take_away([], target)["kept"], [])

    def test_every_changed_file_says_so_and_every_license_line_is_kept(self):
        lock = json.loads((REPO/"sources.lock.json").read_text(encoding="utf-8"))["sources"]
        for repo, spec in lock.items():
            for key, one in spec["skills"].items():
                home, listed = catalog.HOME/"skills"/key, (catalog.HOME/"skills"/key/"SKILL.md").read_text(encoding="utf-8")
                for name, code in one["originals"].items():
                    if name != "SKILL.md" and one["shipped"][name] != code:
                        text = (home/name).read_text(encoding="utf-8")
                        self.assertTrue("Changed by VentureTrail" in text or name in listed.split("Also changed:")[-1], f"{key} {name}")
                self.assertIn(one["copyright"], spec["copyright"], repo)
        self.assertIn("Copyright (c) 2026 Yeongyu Kim", " ".join(lock["NousResearch/hermes-agent"]["copyright"]))

    def test_nothing_is_left_of_the_source_projects_own_commands(self):
        for path in (catalog.HOME/"skills").rglob("*.md"):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("$ARGUMENTS", text, path)
            self.assertNotIn("superpowers:", text, path)

    def test_a_dead_link_in_any_page_is_found(self):
        home = self.own(notes__md="See [more](more.md), [site](https://example.com), `[x](gone.md)` and [yours](<name>.md).", body="[notes](notes.md)")
        self.assertEqual([p for p in self.wrong(home) if "points to" in p], ["notes.md points to more.md, which is not there"])

    def test_a_script_needs_the_permission_to_run(self):
        home = self.own(count__py="print(1)\n")
        self.assertIn("run_commands", " ".join(self.wrong(home)))
        entry = dict(catalog.read_manifest(home/"skill.json"), permissions=["run_commands"])
        self.assertEqual(catalog.problems(entry, home), [])

    def test_several_skills_of_a_closed_category_open_together(self):
        catalog.switch(["finance"], False, self.base)
        off = catalog.switch(["business-investment-case", "company-cash-review"], True, self.base)
        self.assertFalse({"finance", "business-investment-case", "company-cash-review"} & set(off))
        rest = [k for k, e in catalog.load(self.base, everything=True).items() if e["category"] == "finance" and e["enabled"]]
        self.assertEqual(sorted(rest), ["business-investment-case", "company-cash-review"])

    def test_one_broken_skill_does_not_stop_the_others(self):
        for name, text in (("empty", "{}"), ("text", "not json"), ("odd", '{"id": ["x"], "asks": 3}')):
            (self.base/catalog.LOCAL/name).mkdir(parents=True)
            (self.base/catalog.LOCAL/name/"skill.json").write_text(text)
        self.assertGreater(len(catalog.load(self.base)), 200)
        self.assertLessEqual({"empty", "text", "odd"}, set(catalog.validate(self.base, only=["empty", "text", "odd"])))


if __name__ == "__main__":
    unittest.main()
