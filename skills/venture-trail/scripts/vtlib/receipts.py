"""Read test reports. Nothing is executed. An incomplete report is refused, not repaired."""
import datetime as dt
import json
import re
from xml.etree import ElementTree

from .evidence import decode
from .values import require

FORMATS = ("junit", "jest")


def parse(raw, name):
    """Detect JUnit XML or a Jest/Vitest JSON report and return its verified counts."""
    text, digest = decode(raw, name)
    start = text.lstrip()[:1]
    require(start in ("<", "{"), f"{name} is neither JUnit XML nor a Jest or Vitest JSON report")
    result = junit(text, name) if start == "<" else jest(text, name)
    require(result["passed"]+result["failed"] > 0,
            f"{name} ran no tests ({result['skipped']} skipped). A run that checks nothing is not evidence.")
    return dict(result, sha256=digest)


def junit(text, name):
    require("<!DOCTYPE" not in text.upper() and "<!ENTITY" not in text.upper(), f"{name} uses XML declarations that "
                                                                             "test reports do not need")
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError as error:
        raise ValueError(f"{name} is not complete XML: {error}") from None
    require(root.tag in ("testsuites", "testsuite"), f"{name} is XML but not a JUnit report")
    counts, failures = dict(passed=0, failed=0, skipped=0), []
    for case in root.iter("testcase"):
        kind = "failed" if case.find("failure") is not None or case.find("error") is not None else \
            "skipped" if case.find("skipped") is not None else "passed"
        counts[kind] += 1
        if kind == "failed":
            failures.append(f"{case.get('classname', '')} {case.get('name', '')}".strip())
    for suite in root.iter():
        if suite.tag in ("testsuite", "testsuites"):
            _match_declared(suite, name)
    stamps = [s.get("timestamp") for s in root.iter("testsuite") if s.get("timestamp")]
    return dict(counts, format="junit", failures=failures[:20], ran_at=_moment(max(stamps), name) if stamps else None)


def _match_declared(suite, name):
    """The totals a suite declares must match the cases it lists, or the file was cut or edited."""
    cases = list(suite.iter("testcase"))
    for field, found in (("tests", len(cases)),
                         ("skipped", sum(c.find("skipped") is not None for c in cases))):
        declared = suite.get(field)
        if declared is not None:
            require(declared.isdigit(), f"{name} has an unreadable {field} count")
            require(int(declared) == found, f"{name} declares {declared} {field} but lists {found}. It is incomplete.")
    bad = sum(c.find("failure") is not None or c.find("error") is not None for c in cases)
    declared = [suite.get(f) for f in ("failures", "errors") if suite.get(f) is not None]
    require(all(d.isdigit() for d in declared), f"{name} has an unreadable failure count")
    if len(declared) == 2:
        # An error outside any test case, such as a broken import, still counts against the run.
        require(sum(map(int, declared)) == bad, f"{name} declares {sum(map(int, declared))} failures but lists {bad}. "
                                                "It is incomplete.")


def jest(text, name):
    try:
        data = json.loads(text)
    except ValueError as error:
        raise ValueError(f"{name} is not complete JSON: {error}") from None
    fields = ("numTotalTests", "numPassedTests", "numFailedTests", "numPendingTests", "success", "testResults")
    missing = [f for f in fields if f not in data]
    require(not missing, f"{name} is not a complete Jest or Vitest report. Missing: {', '.join(missing)}")
    require(all(type(data[f]) is int and data[f] >= 0 for f in fields[:4]) and isinstance(data["testResults"], list),
            f"{name} has unreadable totals")
    counts, failures = dict(passed=0, failed=0, skipped=0), []
    kinds = dict(passed="passed", failed="failed", pending="skipped", skipped="skipped", todo="skipped", disabled="skipped")
    for suite in data["testResults"]:
        cases = suite.get("assertionResults")
        require(isinstance(cases, list), f"{name} lists a test file without its results")
        for case in cases:
            require(case.get("status") in kinds, f"{name} has a test with unknown status {case.get('status')!r}")
            kind = kinds[case["status"]]
            counts[kind] += 1
            if kind == "failed":
                failures.append(str(case.get("fullName") or case.get("title")))
        if suite.get("status") == "failed" and not any(c["status"] == "failed" for c in cases):
            counts["failed"] += 1  # The file failed before its tests could run.
            failures.append(f"{suite.get('name', 'a test file')} could not run")
    require(sum(counts.values()) >= data["numTotalTests"] and counts["passed"] == data["numPassedTests"],
            f"{name} declares {data['numTotalTests']} tests but lists {sum(counts.values())}. It is incomplete.")
    require(data["success"] or counts["failed"], f"{name} reports a failed run without naming a failure")
    start = data.get("startTime")
    ran = dt.datetime.fromtimestamp(start/1000, dt.timezone.utc).isoformat() if type(start) in (int, float) else None
    return dict(counts, format="jest", failures=failures[:20], ran_at=ran)


def _moment(text, name):
    try:
        moment = dt.datetime.fromisoformat(re.sub(r"\.\d+", "", text).replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"{name} has an unreadable time {text!r}") from None
    # JUnit times without a zone are local by convention.
    return moment.astimezone(dt.timezone.utc).isoformat()
