import copy
import json
import unittest

import support  # noqa: F401
from vtlib.receipts import parse

JUNIT = """<?xml version="1.0"?>
<testsuites tests="3" failures="1" errors="0" skipped="1">
 <testsuite name="a" tests="3" failures="1" errors="0" skipped="1" timestamp="2026-03-20T10:00:00Z">
  <testcase classname="Gear" name="removed"/>
  <testcase classname="Gear" name="stale"><failure message="no"/></testcase>
  <testcase classname="Gear" name="slow"><skipped/></testcase>
 </testsuite>
</testsuites>"""
JEST = dict(numTotalTests=2, numPassedTests=1, numFailedTests=0, numPendingTests=1, success=True, startTime=1774000000000,
            testResults=[dict(name="a.test.js", status="passed", assertionResults=[
                dict(status="passed", fullName="shows gear"), dict(status="pending", fullName="slow")])])


class ReceiptTests(unittest.TestCase):
    def bad(self, message, content):
        raw = content if isinstance(content, bytes) else (content if isinstance(content, str) else json.dumps(content)).encode()
        with self.assertRaisesRegex(ValueError, message):
            parse(raw, "report")

    def test_junit_counts(self):
        r = parse(JUNIT.encode(), "r.xml")
        self.assertEqual((r["format"], r["passed"], r["failed"], r["skipped"]), ("junit", 1, 1, 1))
        self.assertEqual(r["failures"], ["Gear stale"])
        self.assertEqual(r["ran_at"], "2026-03-20T10:00:00+00:00")

    def test_jest_counts(self):
        r = parse(json.dumps(JEST).encode(), "r.json")
        self.assertEqual((r["format"], r["passed"], r["failed"], r["skipped"]), ("jest", 1, 0, 1))

    def test_a_green_run_of_nothing_is_refused(self):
        self.bad("ran no tests", '<testsuite tests="0"></testsuite>')
        self.bad("ran no tests .1 skipped", '<testsuite tests="1"><testcase name="a"><skipped/></testcase></testsuite>')
        self.bad("ran no tests", dict(JEST, numTotalTests=0, numPassedTests=0, numPendingTests=0, testResults=[]))

    def test_cut_or_edited_reports_are_refused(self):
        self.bad("not complete XML", JUNIT[:200])
        self.bad("declares 3 tests but lists 2", JUNIT.replace('<testcase classname="Gear" name="removed"/>', ""))
        self.bad("declares 1 failures but lists 0", JUNIT.replace('<failure message="no"/>', ""))
        self.bad("not complete JSON", json.dumps(JEST)[:-5])
        self.bad("incomplete", dict(JEST, numTotalTests=9))
        short = {k: v for k, v in JEST.items() if k != "success"}
        self.bad("Missing: success", short)

    def test_a_file_that_failed_to_load_counts_as_a_failure(self):
        report = copy.deepcopy(JEST)
        report.update(success=False)
        report["testResults"].append(dict(name="b.test.js", status="failed", assertionResults=[]))
        r = parse(json.dumps(report).encode(), "r.json")
        self.assertEqual((r["failed"], r["failures"]), (1, ["b.test.js could not run"]))

    def test_hidden_failure(self):
        self.bad("without naming a failure", dict(JEST, success=False))

    def test_other_files(self):
        self.bad("neither JUnit", "all tests passed")
        self.bad("not a JUnit report", "<html></html>")
        self.bad("do not need", '<!DOCTYPE x [<!ENTITY a "b">]><testsuite/>')
        self.bad("not a text file", b"<\0")
