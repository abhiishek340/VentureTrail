"""How well recorded knowledge is found again. Synthetic data, no model, no network.

    python3 evaluation/memory.py
    python3 evaluation/memory.py --with model2vec --with fastembed [--save]

Three ways of searching get the same questions: a plain text match, the search of 1.0.0, and the current one.
Reported per family: right record first, right record among five, and mean reciprocal rank. For questions with no
answer, the figure is how often nothing was returned.

The second form also compares search by meaning, on these questions and on memory_heldout.json. It needs the packages
you name, and they download a public model once. The held-out questions were written first and never tuned on.
"""
import argparse
import datetime as dt
import json
from pathlib import Path
import platform
import re
import statistics
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"skills/venture-trail/scripts"))
from vtlib import embed, meaning, memory, views  # noqa: E402  pylint: disable=wrong-import-position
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


def build(cases="memory_cases.json", path=":memory:"):
    data = json.loads((HERE/cases).read_text(encoding="utf-8"))
    project = Project(Ledger(path))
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


def ways_with(project, names):
    """The searches to compare. Each one with a provider is tried with and without the lift for linked records."""
    ways = {"Plain match": plain_match, "Current": ids(memory.find)}
    for name in names:
        choice = embed.chosen(name)

        def by(choice=choice, **settings):
            return lambda rows, states, ask: [h["record"] for h in meaning.find(project.ledger, rows, states, ask, choice, 5, **settings)]
        ways[f"Hybrid, {name}"], ways[f"Hybrid, {name}, links lifted"] = by(), by(links=True)
        ways[f"Meaning only, {name}"] = only(project, choice)
    return ways


def only(project, choice):
    def search(rows, states, ask):
        built = meaning.index(project.ledger, rows, choice)
        asked = embed.vectors([ask], choice)[0]
        level = {k: meaning.closeness(asked, own) for k, own in built["vectors"].items()}
        return sorted((k for k in level if level[k] > built["floor"]), key=lambda k: -level[k])[:5]
    return search


def score(found, want, family):
    """(first, among five, reciprocal rank), or whether nothing was returned when there is nothing to find."""
    if not want:
        return (not found,)*3
    rank = next((n for n, k in enumerate(found, 1) if k in want), None)
    every = set(want) <= set(found[:5]) if family == "contradiction" else rank is not None  # Showing one side only would mislead.
    return rank == 1, every, 1/rank if rank else 0


def against(cases, names):
    """Every search on one set of questions."""
    with tempfile.TemporaryDirectory() as folder:
        project, asked = build(cases, Path(folder)/"p.db")
        rows, states, out = project.rows(), project.states(), {}
        back = {k: r["data"] for k, r in rows.items()}
        try:
            for way, search in ways_with(project, names).items():
                search(rows, states, "warm up")
                table, times, missed = {}, [], []
                for family, ask, want in asked:
                    start = time.perf_counter()
                    found = search(rows, states, ask)
                    times.append((time.perf_counter()-start)*1000)
                    got = score(found, want, family)
                    table.setdefault(family, []).append(got)
                    if not got[1]:
                        missed.append(dict(family=family, question=ask, returned=[title(rows[k]) for k in found[:2]]))
                real = [r for f, rows_ in table.items() if f != "nothing there" for r in rows_]
                out[way] = dict(families={f: [round(statistics.mean(map(float, col)), 3) for col in zip(*rows_)] for f, rows_ in table.items()},
                                all=[round(statistics.mean(map(float, col)), 3) for col in zip(*real)], ms=round(statistics.median(times), 2), missed=missed)
        finally:
            project.ledger.close()
        return dict(records=len(back), questions=len(asked), ways=out)


def show(name, found):
    print(f"\n{name}: {found['records']} records, {found['questions']} questions")
    families = list(next(iter(found["ways"].values()))["families"])
    print("| Search | "+" | ".join(f.capitalize() for f in families)+" | All with an answer | ms |\n|---|"+"---|"*(len(families)+2))
    for way, r in found["ways"].items():
        cells = [f"{r['families'][f][0]:.0%} silent" if f == "nothing there" else f"{r['families'][f][0]:.0%} / {r['families'][f][1]:.0%}" for f in families]
        print(f"| {way} | "+" | ".join(cells)+f" | {r['all'][0]:.0%} / {r['all'][1]:.0%} | {r['ms']} |")


def compare(names, save=False):
    sets = {name: against(name+".json", names) for name in ("memory_cases", "memory_heldout")}
    for name, found in sets.items():
        show(name, found)
        if save:
            about = dict(measured=dt.date.today().isoformat(), python=platform.python_version(), machine=platform.machine(), models={n: ":".join(embed.chosen(n)) for n in names},
                         reading="Figures are [right first, among five, mean reciprocal rank]. For `nothing there` they are the share that returned nothing. For `contradiction`, among five needs both sides. "
                                 "ms is the median for one question with the vectors already made.")
            (HERE/f"results/{name}_meaning.json").write_text(json.dumps(dict(about, **found), indent=1, ensure_ascii=False)+"\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--with", dest="providers", action="append", choices=embed.LOCAL, help="also compare search by meaning with this provider")
    parser.add_argument("--save", action="store_true", help="write evaluation/results/memory*_meaning.json")
    args = parser.parse_args(argv)
    if args.providers:
        compare(args.providers, args.save)
        return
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
