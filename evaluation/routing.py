"""How often does the router find the right skill, or stay silent when none fits?

    python3 evaluation/routing.py            the untouched exam part
    python3 evaluation/routing.py --tune     the part that may be used for tuning
    python3 evaluation/routing.py --hard     neighbouring skills, vague requests and requests for several things
"""
import json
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


if __name__ == "__main__":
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
