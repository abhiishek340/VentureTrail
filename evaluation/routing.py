"""How often does the router find the right skill, or stay silent when none fits?

    python3 evaluation/routing.py            the untouched exam part
    python3 evaluation/routing.py --tune     the part that may be used for tuning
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


if __name__ == "__main__":
    chosen = "tune" if "--tune" in sys.argv else "exam"
    exact, area = measure(chosen)
    print(f"Reworded requests, part {chosen} ({exact['cases']} requests, {exact['ms']} ms each)")
    print(f"  right skill first          {exact['first']:.0%}\n  right skill in three       {exact['third']:.0%}\n  right area in three        {area['third']:.0%}\n"
          f"  no answer although one fits {exact['empty']:.0%}\n  silent when nothing fits   {exact['refused']:.0%}")
    if "--misses" in sys.argv:
        print("\n".join(f"- {m['ask']} | want {', '.join(m['want'][:1]) or 'nothing'} | got {', '.join(m['got']) or 'nothing'}" for m in exact["misses"]))
