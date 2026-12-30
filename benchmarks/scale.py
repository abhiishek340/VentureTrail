"""How the engine behaves as a project grows. Synthetic data, no network.

    python3 benchmarks/scale.py                 100, 1,000 and 10,000 records
    python3 benchmarks/scale.py 100000          one size (takes minutes)
    python3 benchmarks/scale.py --json          machine-readable

Each figure is the median of five runs, except where one run takes over two seconds.
"""
import argparse
import json
from pathlib import Path
import platform
import random
import resource
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"skills/venture-trail/scripts"))
from vtlib import engine, views  # noqa: E402  pylint: disable=wrong-import-position
from vtlib.store import Ledger  # noqa: E402  pylint: disable=wrong-import-position

WORDS = "pilot library gear overdue reminder budget renewal invoice borrower calendar shipment refund onboarding region churn survey".split()


def fill(ledger, size):
    """One source for every four claims, written in batches the way an import would."""
    rng, today = random.Random(size), ledger.today()
    made = 0
    while made < size:
        with ledger.change("Synthetic batch") as ch:
            for _ in range(min(1000, size-made)):
                text = " ".join(rng.choices(WORDS, k=12))
                if made % 5 == 0:
                    engine.store(ch, today, f"SRC-{made//5+1}", "source", dict(title=text, kind="note", ref=f"note {made}", observed="2026-01-05",
                                                                          quality="reported"))
                else:
                    engine.store(ch, today, f"CLM-{made-made//5}", "claim", dict(statement=text, kind="fact"),
                                 [{"from": f"SRC-{rng.randint(1, made//5+1)}", "role": "supports"}])
                made += 1


def timed(run, times=5):
    took = []
    for _ in range(times):
        start = time.perf_counter()
        run()
        took.append(time.perf_counter()-start)
        if took[-1] > 2:
            break
    return round(statistics.median(took)*1000, 1)


def measure(size):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/"p.db"
        ledger = Ledger(path)
        start = time.perf_counter()
        fill(ledger, size)
        filled = time.perf_counter()-start
        p = engine.Project(ledger)
        rows, states = p.rows(), p.states()
        flip = iter(range(10**6))
        result = dict(records=size, fill_s=round(filled, 1), read_ms=timed(p.rows), judge_ms=timed(lambda: p.states(rows)),
                      search_ms=timed(lambda: views.search(rows, states, "overdue gear")),
                      correct_ms=timed(lambda: p.update("SRC-1", {"scope": f"Scope {next(flip)}"}, "Edit")),
                      status_command_ms=timed(lambda: subprocess.run([sys.executable, str(ROOT/"vt.py"), "--db", str(path), "today"], check=True,
                                                                     stdout=subprocess.DEVNULL), 3))
        ledger.close()
        result["database_mb"] = round(path.stat().st_size/1e6, 2)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    result["peak_memory_mb"] = round(peak/(1e6 if sys.platform == "darwin" else 1e3))
    return result


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("sizes", nargs="*", type=int, default=[100, 1000, 10000])
    options.add_argument("--json", action="store_true")
    args = options.parse_args()
    found = [measure(size) for size in args.sizes]
    if args.json:
        print(json.dumps(dict(python=platform.python_version(), machine=platform.platform(), results=found), indent=1))
        return
    print(f"Python {platform.python_version()} on {platform.platform()}\n")
    print("| "+" | ".join(k.replace("_", " ") for k in found[0])+" |\n|"+"---:|"*len(found[0]))
    for row in found:
        print("| "+" | ".join(f"{v:,}" for v in row.values())+" |")


if __name__ == "__main__":
    main()
