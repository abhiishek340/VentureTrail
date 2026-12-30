import json
import unittest

from story import build
from vtlib.portable import bundle, check_bundle
from vtlib.values import dumps, sha


def reseal(data):
    data["sha256"] = sha(dumps({k: v for k, v in data.items() if k != "sha256"}))
    return data


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.p = build()
        self.addCleanup(self.p.ledger.close)

    def export(self, **options):
        return json.loads(json.dumps(bundle(self.p, **options)))

    def entry(self, data, key):
        return next(r for r in data["records"] if r["record"] == key)

    def test_numbers_reproduce_before_and_after_a_correction(self):
        self.assertEqual(check_bundle(self.export()), dict(records=13, calculations=1, verdicts=1, links=2))
        self.p.exclude("DAT-1", 3, "Duplicate of 1002")
        data = self.export()
        self.assertEqual(self.entry(data, "result")["computed"]["verdict"], "missed")
        self.assertEqual(self.entry(data, "decide")["state"], "stale")
        check_bundle(data)

    def test_edits_are_noticed(self):
        data = self.export()
        self.entry(data, "CAL-1")["computed"]["value"] = 5
        with self.assertRaisesRegex(ValueError, "changed after it was written"):
            check_bundle(data)
        with self.assertRaisesRegex(ValueError, "CAL-1 does not reproduce"):
            check_bundle(reseal(data))

    def test_broken_link_and_verdict(self):
        data = self.export()
        self.entry(data, "result")["data"]["value"] = 9
        with self.assertRaisesRegex(ValueError, "result · value does not match CAL-1"):
            check_bundle(reseal(data))
        data = self.export()
        self.entry(data, "result")["computed"]["verdict"] = "missed"
        with self.assertRaisesRegex(ValueError, "result does not reproduce"):
            check_bundle(reseal(data))

    def test_source_text_is_left_out_unless_asked(self):
        self.p.add("source", dict(title="Call", kind="interview", ref="a", observed="2026-03-02", quality="firsthand",
                                  text="A private remark"))
        self.assertNotIn("private remark", json.dumps(self.export()))
        self.assertIn("private remark", json.dumps(self.export(with_text=True)))

    def test_exports_of_the_same_state_are_identical(self):
        self.assertEqual(self.export(), self.export())

    def test_foreign_files(self):
        for data in ({}, [], {"format": 99}):
            with self.assertRaisesRegex(ValueError, "not a VentureTrail export"):
                check_bundle(data)
