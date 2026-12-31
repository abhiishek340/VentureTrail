"""How often does a request find the ready-made plan it is about?

    python3 evaluation/plans.py                                   offline
    python3 evaluation/plans.py --with claude --model haiku       a model chooses. Sends these made-up requests, uses your account
"""
import argparse
import json

from routing import ROOT, catalog, router
from vtlib import choose, runners, workflows


def score(cases, routes):
    """Right plans, wrong plans and right plans that were only offered, over requests with their routes."""
    out = dict(cases=len(cases), for_a_plan=sum(bool(c["want"]) for c in cases), right=0, offered=0, wrong=0)
    for case, found in zip(cases, routes):
        got = (found["workflow"] or {}).get("id")
        out["right"] += bool(got) and got == case["want"]
        out["wrong"] += bool(got) and got != case["want"]
        out["offered"] += not got and bool(case["want"]) and (found.get("near") or {}).get("id") == case["want"]
    return out


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--with", dest="runner", choices=runners.RUNNERS)
    options.add_argument("--model")
    args = options.parse_args()
    rows, skills, flows = json.loads((ROOT/"evaluation/plans.json").read_text(encoding="utf-8"))["cases"], catalog.load(base=ROOT/"catalog"), workflows.load()
    for part in ("tune", "fresh"):
        cases = [c for c in rows if c["part"] == part]
        routes = [router.route(c["ask"], skills, flows) for c in cases]
        if args.runner:
            wishes, usage = choose.ask_model([c["ask"] for c in cases], {**skills, **{choose.PLAN+k: w for k, w in flows.items()}}, args.runner, args.model, timeout=400, usd=.4)
            routes = [choose._merge(f, w, skills, usage, args.runner) for f, w in zip(routes, wishes)]  # pylint: disable=protected-access
        print(part, score(cases, routes))


if __name__ == "__main__":
    main()
