"""How well recorded knowledge is found again. Synthetic data, no model, no network.

    python3 evaluation/memory.py

Three ways of searching get the same questions: a plain text match, the search of 1.0.0, and the current one.
Reported per family: right record first, right record among five, and mean reciprocal rank. For questions with no
answer, the figure is how often nothing was returned.
"""
import json
from pathlib import Path
import re
import statistics
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"skills/venture-trail/scripts"))
from vtlib import memory, views  # noqa: E402  pylint: disable=wrong-import-position
from vtlib.engine import Project, title  # noqa: E402  pylint: disable=wrong-import-position
from vtlib.store import Ledger  # noqa: E402  pylint: disable=wrong-import-position


def plain_match(rows, states, query):
    """What grep would do: count the query's words in each record."""
    words = [w for w in re.findall(r"\w+", query.casefold()) if len(w) > 2]
    scored = [(sum(w in (title(r)+" "+views.words_of(r)).casefold() for w in words), k) for k, r in rows.items()]
    return [k for n, k in sorted(scored, key=lambda s: (-s[0], s[1])) if n][:5]


def ids(search):
    return lambda rows, states, query: [h["record"] for h in search(rows, states, query, 5)]


WAYS = {"Plain match": plain_match, "Search of 1.0.0": ids(views.search), "Current": ids(memory.find)}


def build():
    data = json.loads((HERE/"memory_cases.json").read_text(encoding="utf-8"))
    project = Project(Ledger(":memory:"))
    keys = {name: project.add(kind, fields).record for name, kind, fields in data["records"]}
    return project, [(family, ask, [keys[w] for w in want]) for family, ask, want in data["cases"]]


def measure():
    project, cases = build()
    rows, states = project.rows(), project.states()
    out = {}
    for way, search in WAYS.items():
        table, times, arms = {}, [], {}
        for family, ask, want in cases:
            start = time.perf_counter()
            found = search(rows, states, ask)
            times.append((time.perf_counter()-start)*1000)
            rank = next((n for n, k in enumerate(found, 1) if k in want), None)
            table.setdefault(family, []).append((not found,)*3 if not want else (rank == 1, rank is not None, 1/rank if rank else 0))
        if way == "Current":
            for _, ask, _ in cases:
                for hit in memory.find(rows, states, ask, 5):
                    for arm in hit["matched"]:
                        arms[arm] = arms.get(arm, 0)+1
        out[way] = dict(families={f: [round(statistics.mean(map(float, col)), 2) for col in zip(*rows_)] for f, rows_ in table.items()},
                        ms=round(statistics.median(times), 2), arms=arms)
        real = [r for f, rows_ in table.items() if f != "nothing there" for r in rows_]
        out[way]["all"] = [round(statistics.mean(map(float, col)), 2) for col in zip(*real)]
    project.ledger.close()
    return out


def main():
    found = measure()
    families = list(found["Current"]["families"])
    print("| Questions | "+" | ".join(f"{w}: first / in five" for w in found)+" |\n|---|"+"---|"*len(found))
    for family in families+["All with an answer"]:
        cells = []
        for way in found.values():
            first, five, _ = way["all"] if family == "All with an answer" else way["families"][family]
            cells.append(f"{first:.0%} said nothing" if family == "nothing there" else f"{first:.0%} / {five:.0%}")
        print(f"| {family.capitalize()} | "+" | ".join(cells)+" |")
    print("\nMean reciprocal rank: "+", ".join(f"{w} {r['all'][2]}" for w, r in found.items()))
    print("Median time: "+", ".join(f"{w} {r['ms']} ms" for w, r in found.items()))
    print("Which part of the current search answered:", ", ".join(f"{k} {v}" for k, v in found["Current"]["arms"].items()))


if __name__ == "__main__":
    main()
