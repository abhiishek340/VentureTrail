"""Check a VentureTrail copy from end to end.

    python3 tools/verify.py            this folder, then an archive built from it and extracted elsewhere
    python3 tools/verify.py --here     this folder only

Exits with an error if any part fails, or if no tests ran. Uses no network. Ends with what it
did not check, because a pass covers only what ran.
"""
import argparse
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
UNCHECKED = ["answers written by a model", "a live session in Claude Code or Codex", "screen readers, and browsers other than Chrome",
             "the source archives behind the guides (tools/verify_sources.py does, after a download)"]


def python(root, *args):
    run = subprocess.run([sys.executable, *args], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, check=False)
    if run.returncode:
        raise SystemExit(f"FAILED: {' '.join(args)}\n{(run.stdout+run.stderr)[-4000:]}")
    return run.stdout


def sources(root):
    return python(root, "vt.py", "check").strip()


def tests(root):
    """Run in a child process, so the copy under test is the one imported."""
    found = json.loads(python(root, "tools/verify.py", "--tests"))
    if not found["ran"]:
        raise SystemExit("FAILED: no tests ran")
    if found["problems"]:
        raise SystemExit("FAILED tests:\n"+"\n".join(found["problems"]))
    skipped = "".join(f"\n      skipped: {name}, {why}" for name, why in found["skipped"])
    return f"{found['ran']} tests ran, 0 failed, {len(found['skipped'])} skipped{skipped}"


def run_tests():
    suite = unittest.defaultTestLoader.discover(str(ROOT/"tests"))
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


CHECKS = [("Guides and licenses", sources), ("Tests", tests), ("Demo transcript", transcript), ("New user journey", journey)]


def check(root, title):
    print(title, flush=True)
    for name, run in CHECKS:
        print(f"  {name}: {run(root)}", flush=True)


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--here", action="store_true", help="skip the archive")
    options.add_argument("--tests", action="store_true", help=argparse.SUPPRESS)
    args = options.parse_args()
    if args.tests:
        run_tests()
        return
    start = time.time()
    print(f"Python {sys.version.split()[0]} on {sys.platform}")
    check(ROOT, "This folder")
    if not args.here:
        import build_archive
        with tempfile.TemporaryDirectory(prefix="venturetrail-release-") as folder:
            folder = Path(folder).resolve()
            path, digest, count = build_archive.build(folder/"one")
            again = build_archive.build(folder/"two")[1]
            listed = (path.parent/f"{path.name}.sha256").read_text(encoding="utf-8").split()[0]
            if not digest == again == listed == hashlib.sha256(path.read_bytes()).hexdigest():
                raise SystemExit("FAILED: two builds of the archive differ")
            with zipfile.ZipFile(path) as z:
                z.extractall(folder/"clean")
            check(folder/"clean"/path.stem, f"Clean copy extracted from {path.name} ({count} files)")
            print(f"  sha256 {digest}, the same in two builds")
    print(f"PASSED in {time.time()-start:.0f} s\nNot checked here: {'; '.join(UNCHECKED)}.")


if __name__ == "__main__":
    main()
