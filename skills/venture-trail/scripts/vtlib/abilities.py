"""What VentureTrail can really do, and how far each part was checked.

Nothing here is typed in by hand for a skill: its state follows from its scripts and their samples. The parts of VentureTrail
itself are listed in features.json with the tests that cover them. A part that needs a program, package or key says so, and
`ready` looks whether it is there now.
"""
import importlib.util
import json
import os
import shutil
from pathlib import Path

from . import catalog, tooling

ORDER = list(tooling.STATUS)
FEATURES = Path(__file__).with_name("features.json")


def features():
    found = json.loads(FEATURES.read_text(encoding="utf-8"))["features"]
    return [dict(f, ready=ready(f.get("needs", []))) for f in found]


def ready(needs):
    """Whether one of the ways to use a part is there: programs, packages or keys, as "program gh" or "key NAME or package x"."""
    def there(need):
        kind, _, name = need.partition(" ")
        return bool(shutil.which(name)) if kind == "program" else bool(importlib.util.find_spec(name)) if kind == "package" else bool(os.environ.get(name, "").strip())
    return all(any(there(one) for one in need.split(" or ")) for need in needs)


def skill_state(tools):
    """A skill is as well checked as its least checked script. Without scripts it is guidance."""
    in_use = [t["status"] for t in tools if not t["helper"] and t["status"] != "DEPRECATED"]
    return min(in_use, key=ORDER.index) if in_use else "GUIDANCE_ONLY"


def register(base="."):
    """Every skill and script with its state."""
    tools, by = tooling.scripts(), {}
    for tool in tools.values():
        by.setdefault(tool["skill"], []).append(tool)
    skills = {k: dict(name=e["name"], category=e["category"], origin=e["origin"], status=skill_state(by.get(k, ())), tools=[t["id"] for t in by.get(k, ()) if not t["helper"]])
              for k, e in catalog.load(base, everything=True).items()}
    kept = ("skill", "title", "about", "needs", "status", "problems", "helper")
    return dict(skills=skills, tools={k: dict({f: t[f] for f in kept}, cases=len(t["cases"])) for k, t in tools.items()})


def counts(entries):
    """How many entries are in each state, best known order, without empty ones."""
    states = [e["status"] for e in entries]
    return {s: states.count(s) for s in ORDER if s in states}
