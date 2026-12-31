"""How often does the router find the right skill, or stay silent when none fits?

    python3 evaluation/routing.py            the untouched exam part
    python3 evaluation/routing.py --tune     the part that may be used for tuning
    python3 evaluation/routing.py --hard     neighbouring skills, vague requests and requests for several things
    python3 evaluation/routing.py --fit      work out the numbers RANK and FIT in router.py from the tuning cases (with --embed PROVIDER for the ones with vectors)
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"skills/venture-trail/scripts"))
from vtlib import catalog, router  # noqa: E402  pylint: disable=wrong-import-position


def measure(part="exam"):
    cases = [c for c in json.loads((ROOT/"evaluation/routing_cases.json").read_text(encoding="utf-8"))["cases"] if c["part"] == part]
    skills = catalog.load(base=ROOT/"catalog")  # Built-in skills only.
    near = [dict(c, want=[k for k, s in skills.items() if c["want"] and s["category"] == skills[c["want"][0]]["category"]]) for c in cases]
    return router.score(cases, skills), router.score(near, skills)


def hard(answers=None):
    """Score answers (lists of ids, best first) to the hard cases. Without answers, the offline router gives them."""
    cases = json.loads((ROOT/"evaluation/routing_hard.json").read_text(encoding="utf-8"))["cases"]
    skills = catalog.load(base=ROOT/"catalog")
    answers = answers or [[f["id"] for f in router.route(c["ask"], skills)["skills"]] for c in cases]
    points = {}
    for case, got in zip(cases, answers):
        want = set(case["want"])
        point = {"neighbour": got[:1] == case["want"], "open": bool(want & set(got[:3])), "several": len(want & set(got))/len(want)}[case["kind"]]
        points.setdefault(case["kind"], []).append(float(point))
    wrong = sum(got[:1] == [c.get("near")] for c, got in zip(cases, answers))
    return dict({k: f"{sum(v):g} of {len(v)}" for k, v in points.items()}, took_the_neighbour=wrong, no_answer=sum(not g for g in answers)), cases


def tuning():
    """The cases that may be used for tuning: the part called tune, and the ones written while building the router."""
    first = [c for c in json.loads((ROOT/"evaluation/routing_cases.json").read_text(encoding="utf-8"))["cases"] if c["part"] == "tune"]
    return first+[c for c in json.loads((ROOT/"evaluation/routing_tune.json").read_text(encoding="utf-8"))["cases"] if c["kind"] != "several"]


def fit_rank(seen, start, pull=.01, steps=150):
    """Weights that put a right skill first as often as possible, kept near the ones they start from."""
    weights = list(start)
    for _ in range(steps):
        slope = [-pull*(w-s) for w, s in zip(weights, start)]
        for parts, want in seen:
            points = {k: sum(w*x for w, x in zip(weights, row)) for k, row in parts.items()}
            right = [k for k in want if k in parts]
            if right:
                shares = {k: math.exp(p-max(points.values())) for k, p in points.items()}
                all_, good = sum(shares.values()), sum(shares[k] for k in right)
                for i in range(len(weights)):
                    slope[i] += (sum(shares[k]*parts[k][i] for k in right)/good-sum(shares[k]*parts[k][i] for k in parts)/all_)/len(seen)
        weights = [w+.8*s for w, s in zip(weights, slope)]
    return [round(w, 2) for w in weights]


def fit_chance(rows, pull=.003, steps=6000):
    """A logistic formula for whether the first match is right, from (signs, right) pairs."""
    weights = [0.0]*(len(rows[0][0])+1)
    for _ in range(steps):
        slope = [0.0]+[-pull*w for w in weights[1:]]
        for signs, right in rows:
            miss = right-1/(1+math.exp(-sum(w*s for w, s in zip(weights, [1, *signs]))))
            slope = [s+miss*x/len(rows) for s, x in zip(slope, [1, *signs])]
        weights = [w+.8*s for w, s in zip(weights, slope)]
    return [round(w, 2) for w in weights]


def fit(embed=None):
    skills = catalog.load(base=ROOT/"catalog")
    index, cases, key = router.Index(skills), tuning(), "meaning" if embed else "offline"
    meanings = [None]*len(cases)
    if embed:
        from vtlib import choose  # pylint: disable=import-outside-toplevel
        near = choose.Meaning(skills, embed, None)
        meanings = [near(c["ask"]) for c in cases]
    router.RANK[key] = fit_rank([(index.compare(index.mend(c["ask"]), m)["parts"], c["want"]) for c, m in zip(cases, meanings) if c["want"]], [2.0]*(6 if embed else 5))
    first = [(index.search(c["ask"], 1, meaning=m, signs=True), c) for c, m in zip(cases, meanings)]
    rows = [(f[0]["signs"], float(f[0]["id"] in c["want"])) for f, c in first if f]
    router.FIT[key] = fit_chance(rows)
    print(f"RANK {key}={router.RANK[key]}\nFIT {key}={router.FIT[key]}")
    for least in (.2, .3, .4, .5, .6, .7, .8):
        kept = [right for signs, right in rows if router.likely(signs, bool(embed)) >= least]
        print(f"  chance {least:.0%} or more: {len(kept)} of {len(cases)} answered, {sum(kept)/max(1, len(kept)):.0%} right")


if __name__ == "__main__":
    if "--fit" in sys.argv:
        fit(sys.argv[sys.argv.index("--embed")+1] if "--embed" in sys.argv else None)
        sys.exit()
    if "--hard" in sys.argv:
        print(json.dumps(hard()[0], indent=1))
        sys.exit()
    chosen = "tune" if "--tune" in sys.argv else "exam"
    exact, area = measure(chosen)
    print(f"Reworded requests, part {chosen} ({exact['cases']} requests, {exact['ms']} ms each)")
    print(f"  right skill first          {exact['first']:.0%}\n  right skill in three       {exact['third']:.0%}\n  right area in three        {area['third']:.0%}\n"
          f"  a wrong skill instead      {1-exact['third']-exact['empty']:.0%}\n  no answer although one fits {exact['empty']:.0%}\n  silent when nothing fits   {exact['refused']:.0%}")
    if "--misses" in sys.argv:
        print("\n".join(f"- {m['ask']} | want {', '.join(m['want'][:1]) or 'nothing'} | got {', '.join(m['got']) or 'nothing'}" for m in exact["misses"]))
