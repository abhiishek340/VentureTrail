"""Check a VentureTrail copy from end to end.

    python3 tools/verify.py            this folder, then an archive built from it and extracted elsewhere
    python3 tools/verify.py --here     this folder only

Exits with an error if any part fails, or if no tests ran. Uses no network. Ends with what it
did not check, because a pass covers only what ran.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import contextlib
import difflib
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
WORKERS = 3  # Child processes at a time. Enough to be quick, few enough to keep a laptop usable.
UNCHECKED = ["answers written by a model", "a live session in Claude Code or Codex", "the interface in a browser (tools/browser_check.js does, with two extra packages) or with a screen reader",
             "the source archives behind the guides (tools/verify_sources.py does, after a download)"]


def python(root, *args):
    run = subprocess.run([sys.executable, *args], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, check=False)
    if run.returncode:
        raise SystemExit(f"FAILED: {' '.join(args)}\n{(run.stdout+run.stderr)[-4000:]}")
    return run.stdout


def sources(root):
    return python(root, "vt.py", "check").strip()


def half(root, part):
    """One half of the tests in a child process, so the copy under test is the one imported."""
    return json.loads(python(root, "tools/verify.py", "--tests", part))


def tests(root):
    return joined([half(root, part) for part in "01"])


def joined(parts):
    found = dict(ran=sum(p["ran"] for p in parts), problems=sum((p["problems"] for p in parts), []), skipped=sum((p["skipped"] for p in parts), []))
    if not found["ran"]:
        raise SystemExit("FAILED: no tests ran")
    if found["problems"]:
        raise SystemExit("FAILED tests:\n"+"\n".join(found["problems"]))
    skipped = "".join(f"\n      skipped: {name}, {why}" for name, why in found["skipped"])
    return f"{found['ran']} tests ran, 0 failed, {len(found['skipped'])} skipped{skipped}"


def each(suite):
    for item in suite:
        yield from each(item) if isinstance(item, unittest.TestSuite) else [item]


def run_tests(part):
    """Run every other test, starting at `part`. Together the two parts are the whole suite."""
    suite = unittest.TestSuite(list(each(unittest.defaultTestLoader.discover(str(ROOT/"tests"))))[part::2])
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        result = unittest.TextTestRunner(stream=output, verbosity=0).run(suite)
    problems = [f"{test}\n{text}" for test, text in result.failures+result.errors]+[f"{t} passed unexpectedly" for t in result.unexpectedSuccesses]
    print(json.dumps(dict(ran=result.testsRun-len(result.skipped), problems=problems, skipped=[[str(t), why] for t, why in result.skipped])))


def transcript(root):
    fresh, kept = python(root, "demo.py"), (root/"examples/demo.md").read_text(encoding="utf-8")
    if fresh != kept:
        raise SystemExit("FAILED: demo.py no longer matches examples/demo.md\n"+"\n".join(list(difflib.unified_diff(kept.splitlines(), fresh.splitlines(), lineterm=""))[:20]))
    return "matches examples/demo.md"


def journey(root):
    return python(root, "tools/journey.py", str(root)).strip().splitlines()[-1]


def journeys(root):
    return python(root, "tools/journeys.py", str(root)).strip().splitlines()[-1]


def examples(root):
    return python(root, "tools/build_examples.py", "--check").strip()


CHECKS = [("Guides and licenses", sources), ("Demo transcript", transcript), ("Worked examples", examples), ("New user journey", journey), ("Ten journeys", journeys)]


def begin(pool, root):
    """Start every check of one copy. None depends on another, and each uses its own temporary folder."""
    parts = [pool.submit(half, root, part) for part in "01"]
    return parts, [(name, pool.submit(run, root)) for name, run in CHECKS]


def finish(title, started):
    parts, others = started
    print(title, flush=True)
    print(f"  Tests: {joined([p.result() for p in parts])}", flush=True)
    for name, job in others:
        print(f"  {name}: {job.result()}", flush=True)


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--here", action="store_true", help="skip the archive")
    options.add_argument("--tests", type=int, choices=(0, 1), help=argparse.SUPPRESS)
    args = options.parse_args()
    if args.tests is not None:
        run_tests(args.tests)
        return
    start = time.time()
    print(f"Python {sys.version.split()[0]} on {sys.platform}")
    with ThreadPoolExecutor(WORKERS) as pool, tempfile.TemporaryDirectory(prefix="venturetrail-release-") as folder:
        here = begin(pool, ROOT)
        if not args.here:
            import build_archive
            folder = Path(folder).resolve()
            path, digest, count = build_archive.build(folder/"one")
            again = build_archive.build(folder/"two")[1]
            listed = (path.parent/f"{path.name}.sha256").read_text(encoding="utf-8").split()[0]
            if not digest == again == listed == hashlib.sha256(path.read_bytes()).hexdigest():
                raise SystemExit("FAILED: two builds of the archive differ")
            with zipfile.ZipFile(path) as z:
                z.extractall(folder/"clean")
            copy = begin(pool, folder/"clean"/path.stem)
        finish("This folder", here)
        if not args.here:
            finish(f"Clean copy extracted from {path.name} ({count} files)", copy)
            print(f"  sha256 {digest}, the same in two builds")
    print(f"PASSED in {time.time()-start:.0f} s\nNot checked here: {'; '.join(UNCHECKED)}.")


if __name__ == "__main__":
    main()
