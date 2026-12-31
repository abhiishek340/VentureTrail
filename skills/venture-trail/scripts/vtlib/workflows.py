"""Plans: a set of steps with an order. Written ones live in catalog/workflows, others are put together from a request.

A step is {"key", "role", "do", "needs", "skill"?, "gate"?, "effect"?, "optional"?, "auto"?, "with"?}.
`gate` means a person approves the result before anything that needs it can start. `effect` names something that
changes the world outside, which a person or their assistant does after an approval. VentureTrail never does it.
`auto` names something VentureTrail works out itself, without a model. `with` names the runner and model for this step.

A step {"key", "workflow", "needs"} stands for all steps of another workflow. `expand` puts them in its place.
"""
import json
import re
from pathlib import Path

from . import catalog, roles, router, runners
from .values import is_text, require

LOCAL = Path(".venturetrail/workflows")
MAX_STEPS = 20
AUTO = {"recall": "Collect what is already recorded about the goal", "today": "List what needs attention now", "ready": "Check the release evidence",
        "weekly": "Put together the last seven days", "conflicts": "Find records that disagree"}
FIELDS = {"key", "role", "do", "needs", "skill", "gate", "effect", "optional", "auto", "with", "seat"}

# Which role works with the skills of a category when no written workflow applies.
WORKER = {"founder-intelligence": "business-strategist", "business-strategy": "business-strategist", "decision-making": "business-strategist", "research": "research-analyst",
          "competitive-intelligence": "research-analyst", "knowledge-management": "knowledge-curator", "product-management": "product-manager",
          "software-engineering": "backend-engineer", "architecture": "software-architect", "frontend": "frontend-engineer", "backend": "backend-engineer",
          "data-engineering": "backend-engineer", "ai-engineering": "software-architect", "devops": "devops-engineer", "quality-assurance": "qa-engineer",
          "accessibility": "ux-designer", "performance": "data-analyst", "security": "evidence-verifier", "finance": "financial-analyst", "fundraising": "business-strategist",
          "marketing": "marketing-strategist", "seo": "marketing-strategist", "sales": "marketing-strategist", "customer-success": "growth-analyst", "hiring": "project-manager",
          "leadership": "business-strategist", "productivity": "project-manager", "communication": "marketing-strategist", "analytics": "data-analyst",
          "agent-development": "software-architect", "skill-authoring": "knowledge-curator", "engineering-management": "project-manager", "design-ux": "ux-designer",
          "personal-intelligence": "knowledge-curator", "automation": "devops-engineer"}


def load(base="."):
    """Built-in workflows and those in this project. A local one replaces a built-in one of the same name."""
    found = {}
    for home, origin in ((catalog.HOME/"workflows" if catalog.HOME else None, "built in"), (Path(base)/LOCAL, "this project")):
        for path in sorted(home.glob("*.json")) if home and home.is_dir() else ():
            try:
                entry = json.loads(path.read_text(encoding="utf-8"))
            except ValueError as error:
                raise ValueError(f"{path} is not valid JSON: {error}") from None
            require(isinstance(entry, dict) and entry.get("id") == path.stem, f"{path.name} needs the id {path.stem!r}")
            found[path.stem] = dict(entry, from_=origin)
    return found


def get(key, base="."):
    known = load(base)
    require(key in known, f"No workflow {key!r}. Use one of: {', '.join(known) or 'none are installed'}")
    return known[key]


def expand(steps, known, trail=()):
    """The steps with every included workflow written out. Its keys get the including step's key in front.

    What the including step needs comes before the first included steps, and what needs it waits for the last ones.
    """
    if not isinstance(steps, list) or not any(isinstance(s, dict) and "workflow" in s for s in steps):
        return steps
    out, ends = [], {}
    for s in steps:
        if not isinstance(s, dict) or "workflow" not in s:
            out.append(s)
            continue
        key, other = s.get("key"), s["workflow"]
        require(isinstance(key, str) and re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", key), f"The step that includes {other!r} needs a key of lower-case words joined by hyphens")
        require(not set(s)-{"key", "workflow", "needs", "do"}, f"{key} includes a workflow, so it may only have: key, workflow, needs, do")
        require(isinstance(other, str) and other in known, f"{key} includes {other!r}, which is no workflow here")
        require(other not in trail, "These workflows include each other: "+" → ".join([*trail, str(other)]))
        inner = expand(known[other]["steps"], known, (*trail, other))
        used = {n for i in inner for n in i.get("needs", ())}
        ends[key] = [f"{key}-{i['key']}" for i in inner if i["key"] not in used]
        out += [dict(i, key=f"{key}-{i['key']}", needs=[f"{key}-{n}" for n in i.get("needs", ())] or list(s.get("needs", ()))) for i in inner]
        require(len(out) <= 10*MAX_STEPS, "The included workflows have far too many steps")
    return [dict(s, needs=[k for n in s.get("needs", ()) for k in ends.get(n, [n])]) if isinstance(s, dict) else s for s in out]


def problems(entry, skills, known=None):
    """What is wrong with a workflow file. `known` holds the workflows it may include."""
    out = [f"{f} is missing" for f in ("id", "name", "summary", "use_when", "not_when", "asks", "inputs", "outputs", "steps") if not entry.get(f)]
    if out:
        return out
    try:
        steps = expand(entry["steps"], load() if known is None else known, (entry["id"],))
    except ValueError as error:
        return [str(error)]
    return plan_problems(steps, skills)


def plan_problems(steps, skills=None, council=False, most=MAX_STEPS):
    """Mistakes in a list of steps that would stop a run or let it go wrong. Only a `council` hands out a council's places."""
    if not isinstance(steps, list) or not steps or not all(isinstance(s, dict) for s in steps):
        return ["steps must be a list of objects"]
    keys, out = [s.get("key") for s in steps], []
    if len(steps) > most:
        out.append(f"{len(steps)} steps are too many to follow. Keep it to {most}")
    if len(set(keys)) != len(keys):
        out.append("Two steps have the same key")
    by = {s.get("key"): s for s in steps}
    for s in steps:
        name = s.get("key")
        if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
            out.append(f"Step key {name!r} must be lower-case words joined by hyphens")
            continue
        out += [f"{name} has unknown fields: {', '.join(sorted(set(s)-FIELDS))}"] if set(s)-FIELDS else []
        out += [f"{name} does not say what to do"] if not is_text(s.get("do")) else []
        if s.get("auto"):
            out += [f"{name} asks for {s['auto']!r}, which VentureTrail cannot work out"] if s["auto"] not in AUTO else []
            out += [f"{name} is worked out from the records, so there is nothing to approve. Put the gate on the step after it"] if s.get("gate") else []
        elif s.get("role") not in roles.ROLES and not (council and s.get("role") in roles.COUNCIL):
            out.append(f"{name} has no known role")
        if s.get("with"):
            try:
                runners.parse(s["with"])
            except ValueError as error:
                out.append(f"{name}: {error}")
        out += [f"{name} needs {n}, which is no step" for n in s.get("needs", ()) if n not in by]
        if s.get("skill") and skills is not None and s["skill"] not in skills:
            out.append(f"{name} uses {s['skill']}, which is not in the catalog")
        if s.get("effect") and not any(by.get(n, {}).get("gate") for n in s.get("needs", ())):
            out.append(f"{name} changes something outside, so it must need a step that a person approves (gate)")
    return out or circles(by)


def circles(by):
    done = set()
    while len(done) < len(by):
        free = [k for k, s in by.items() if k not in done and set(s.get("needs", ())) <= done]
        if not free:
            return ["These steps wait for each other: "+", ".join(k for k in by if k not in done)]
        done.update(free)
    return []


def waves(steps):
    """Steps grouped by what can run at the same time."""
    by, done, out = {s["key"]: s for s in steps}, set(), []
    while len(done) < len(by):
        free = [k for k, s in by.items() if k not in done and set(s.get("needs", ())) <= done]
        require(free, "These steps wait for each other")
        out.append(free)
        done.update(free)
    return out


def compile_plan(request, skills, workflows, chosen=None, picked=(), found=None):
    """Read a request and put a plan together. Returns what was understood, the steps and why.

    `chosen` names a workflow and `picked` names skills, when a person or their assistant has already decided.
    `found` is a choice that was made with more help, by choose.py.
    """
    found = found or router.route(request, skills, workflows)
    if picked:
        unknown = [k for k in picked if k not in skills]
        require(not unknown, f"No skill called {', '.join(unknown)}")
        found.update(workflow=None, note="", verdict="chosen", missing=skills[picked[0]].get("inputs", []),
                     skills=[dict(id=k, score=0, explained=1, sure=True, because=["chosen by name"], part="whole request") for k in picked])
    if chosen:
        require(chosen in workflows, f"No workflow {chosen!r}")
        found["workflow"] = dict(id=chosen, score=0, because=["chosen by name"], explained=1)
    flow = found["workflow"]
    best = found["skills"][0]["score"] if found["skills"] else 0
    if flow and (chosen or flow["score"] >= .6*best):
        entry = workflows[flow["id"]]
        return dict(found, plan=expand(entry["steps"], workflows, (flow["id"],)), source=flow["id"], inputs=entry["inputs"], outputs=entry["outputs"])
    if not found["skills"]:
        return dict(found, plan=[], source=None, inputs=[], outputs=[])
    return dict(found, workflow=None, plan=assemble(found, skills), source="skills", inputs=found["missing"],
                outputs=skills[found["skills"][0]["id"]].get("outputs", []))


def assemble(found, skills):
    """The fewest steps that cover the request: what is known, the work, and a challenge and answer when it matters."""
    first = found["skills"][0]
    several = found["skills"][1:] if found["verdict"] == "chosen" else [f for f in found["skills"] if f["part"] != "whole request" and f["id"] != first["id"]]
    work, steps = [first, *several[:3]], [dict(key="known", auto="recall", do=AUTO["recall"], needs=[])]
    for f in work:
        steps.append(dict(key=f["id"], role=WORKER[skills[f["id"]]["category"]], skill=f["id"], needs=["known"],
                          do=skills[f["id"]]["summary"] if f["part"] == "whole request" else f"{f['part'][:1].upper()}{f['part'][1:]}"))
    keys = [s["key"] for s in steps[1:]]
    weighty = "decide" in found["wants"]
    if weighty:
        steps.append(dict(key="challenge", role="critical-challenger", do="Argue against the result and the plan it leads to", needs=keys))
    if weighty or len(work) > 1:
        steps.append(dict(key="answer", role="chief-of-staff", do="Give one answer to the request", needs=keys+(["challenge"] if weighty else []), gate=weighty))
        if not weighty:
            steps[-1].pop("gate")
    return steps
