"""What each role in a run gets to see, may do, must hand over and is checked for.

A role is a contract, not a character. Two roles exist only if their inputs, permissions, output or checks differ.
The checks run on this computer without a model. They catch missing sources, wrong sums, tests nobody
ran and ignored objections. They cannot tell whether an opinion is right.
"""
import re
from pathlib import Path

from . import finance
from .values import is_text, require


class Table(dict):
    """The working roles. A council's places are found by name too, but are not listed, because only a council hands them out."""

    def __missing__(self, key):
        return COUNCIL[key]


ROLES, COUNCIL = Table(), {}
EFFORT = ("low", "medium", "high")

# Output field kinds and how to fill them. The same text goes to people and models.
KINDS = {
    "text": "one or a few plain sentences",
    "list": "a list of short texts",
    "points": 'a list of {"text": "...", "basis": "a record id, a web address, a file path, or: assumption"}',
    "options": 'a list of at least two {"name": "...", "for": "...", "against": "..."}, one of which is doing nothing or waiting',
    "verdict": "one of: go, wait, stop",
    "judgement": "one of: pass, fail, unverified",
    "objections": 'a list of {"text": "...", "severity": 1 to 5, "would_change": "what evidence would settle it"}. An empty list needs a reason in summary',
    "answers": 'a list of {"objection": "its id", "response": "...", "accepted": true or false}, one for every objection listed under Open objections',
    "sums": 'a list of {"title": "...", "formula": "name", "inputs": {...}, "value": the result or null}. Run `calc` for names and inputs. Every figure is recomputed',
    "tests": '{"command": "...", "revision": "...", "passed": n, "failed": n, "skipped": n, "receipt": "record id of the imported report, if there is one"}',
    "files": "a list of paths, relative to this folder, that exist now",
    "tasks": 'a list of {"title": "...", "acceptance": "how to tell it is done", "owner": "a role or person"}',
    "checked": 'a list of {"claim": "...", "verdict": "supported, contradicted or not found", "basis": "record id, address or file"}',
    "draft": "the full text, ready to edit. Nothing is sent or published",
    "queries": "a list of searches made, including those that found nothing",
    "stances": 'a list with one entry for every point listed under Points to answer: {"point": "its id", "stance": "agree, partly or disagree", "why": "...", "would_change": "what evidence would change your mind"}',
    "agreed": 'a list of {"text": "...", "points": ["ids that nobody disputes"]}. Empty if there are none',
    "open": 'a list of {"text": "both sides, fairly", "points": ["ids"], "settled_by": "what evidence would settle it"} that together name every disputed point',
    "minority": 'a list of {"text": "the view and its best reason, unsoftened", "points": ["ids"]} that together name every minority point',
}


def role(key, name, job, sees, may, **gives):
    ROLES[key] = dict(id=key, name=name, job=job, sees=tuple(sees.split()), may=tuple(may.split()), gives=dict(gives, summary="text"))


# `sees` names parts of the packet: goal, limits, memory (matching records), results (of earlier steps), objections, skill, files.
role("chief-of-staff", "Chief of Staff", "Turn the finished steps into one answer. Settle every objection openly and name what is still unknown.",
     "goal limits results objections", "", answer="text", verdict="verdict", answers="answers", unknowns="list", next_action="text")
role("research-analyst", "Research Analyst", "Find what is known about the question, for and against, from sources that can be opened.",
     "goal limits memory skill", "read_files network", findings="points", queries="queries", gaps="list")
role("product-manager", "Product Manager", "Say who has the problem, what changes for them and what is left out.",
     "goal limits memory results skill", "read_files", problem="text", acceptance="list", out_of_scope="list", reasons="points")
role("software-architect", "Software Architect", "Compare designs, choose one and say how to undo it.",
     "goal limits memory results skill files", "read_files", options="options", choice="text", rollback="text", reasons="points")
role("frontend-engineer", "Frontend Engineer", "Build the interface, including empty, loading, error and keyboard states.",
     "goal limits results skill files", "read_files write_files run_commands browser", files="files", states="list", tests="tests")
role("backend-engineer", "Backend Engineer", "Build the behaviour behind the interface, including failures and repeated requests.",
     "goal limits results skill files", "read_files write_files run_commands", files="files", failure_cases="list", tests="tests")
role("qa-engineer", "QA Engineer", "Try to break the work and report what was run, on which revision.",
     "goal results skill files", "read_files run_commands browser", tests="tests", tried="list", judgement="judgement")
role("devops-engineer", "DevOps Engineer", "Prepare the release steps, what to watch and how to go back. Do not deploy.",
     "goal limits results skill files", "read_files run_commands", steps="list", watch="list", rollback="text")
role("financial-analyst", "Financial Analyst", "Calculate with named formulas and say which inputs are guesses.",
     "goal limits memory results skill", "read_files", sums="sums", inputs="points", sensitivity="text")
role("marketing-strategist", "Marketing Strategist", "Choose an audience, a message and a channel, and draft it.",
     "goal limits memory results skill", "read_files", audience="text", message="text", proof="points", draft="draft")
role("growth-analyst", "Growth Analyst", "Find the weakest step in the funnel and design one test with a fixed rule.",
     "goal limits memory results skill", "read_files", bottleneck="points", test="text", success_rule="text", stop_rule="text")
role("ux-designer", "UX Designer", "Describe the path a person takes, where they get stuck and how it reads without sight or a mouse.",
     "goal limits memory results skill files", "read_files browser", path="list", problems="points", accessibility="list")
role("business-strategist", "Business Strategist", "Lay out real choices with what each one costs, including doing nothing.",
     "goal limits memory results skill", "read_files", options="options", recommendation="text", gives_up="text", reasons="points")
role("data-analyst", "Data Analyst", "Say what the data shows, how it was counted and what it cannot show.",
     "goal memory results skill files", "read_files run_commands", findings="points", method="text", cannot_show="list")
role("independent-reviewer", "Independent Reviewer", "Judge the result against the request and the evidence, without seeing how it was argued for.",
     "goal limits memory artifact", "read_files", judgement="judgement", problems="objections", covered="list")
role("evidence-verifier", "Evidence Verifier", "Open the source behind each important claim and say whether it holds.",
     "memory results files", "read_files network", checked="checked", weakest="text")
role("critical-challenger", "Critical Challenger", "Make the strongest case against the result and say what would settle it.",
     "goal limits memory results", "", objections="objections", best_alternative="text")
role("project-manager", "Project Manager", "Turn the outcome into owned tasks with a check for each.",
     "goal limits results", "", tasks="tasks", first="text", risks="list")
role("knowledge-curator", "Knowledge Curator", "Pick out what is worth remembering: facts, choices and lessons, each with where it came from.",
     "results memory", "", remember="points", outdated="list")

# Places in a council. They see each other's positions as letters only, see council.py.
COUNCIL["council-opening"] = dict(id="council-opening", name="Council member", job="Answer the question on your own, from the one side you are given.", sees=("goal", "limits", "memory"), may=(),
                                  gives=dict(position="text", points="points", weakest="text", would_change="text", summary="text"))
COUNCIL["council-reply"] = dict(id="council-reply", name="Council member, second round", job="Answer the points of the others one by one, then say where you stand now.", sees=("goal", "limits", "results"), may=(),
                                gives=dict(stances="stances", position="text", moved_by="text", summary="text"))
COUNCIL["council-summary"] = dict(id="council-summary", name="Council summary", job="Write down what is agreed, what is disputed and the minority view. Do not decide by counting.", sees=("goal", "limits", "results"),
                                  may=(), gives=dict(agreement="agreed", disagreements="open", minority="minority", unknowns="list", next_action="text", summary="text"))

REVIEWERS = ("independent-reviewer", "critical-challenger", "evidence-verifier", "qa-engineer")


def contract(key):
    require(key in ROLES or key in COUNCIL, f"No role {key!r}. Use one of: {', '.join(ROLES)}")
    return ROLES[key]


def shape(key):
    """The answer format in words, one line per field."""
    return {name: KINDS[kind] for name, kind in contract(key)["gives"].items()}


def example(key):
    blanks = dict(text="", draft="", verdict="wait", judgement="unverified", tests={}, points=[], options=[], objections=[], answers=[], sums=[], files=[],
                  tasks=[], checked=[], queries=[], list=[])
    return {name: blanks[kind] for name, kind in contract(key)["gives"].items()}


# Checking an answer --------------------------------------------------------------

def check(key, answer, rows, states, base=None, objections=(), day=None, council=None):
    """Problems with an answer, as plain sentences. An empty list means it can be recorded.

    `council` tells a council's places which points they have to answer, see council.duties.
    """
    gives = contract(key)["gives"]
    if not isinstance(answer, dict):
        return ["The answer has to be a JSON object with the fields that were asked for"]
    out = [f"{name} is missing" for name in gives if name not in answer]
    out += [f"{name} was not asked for" for name in answer if name not in gives]
    place = dict(rows=rows, states=states, base=base, objections=objections, day=day, council=council or {})
    for name, kind in gives.items():
        if name in answer:
            out += CHECKS[kind](name, answer[name], place)
    if answer.get("judgement") == "pass" and any(o.get("severity", 0) >= 4 for o in answer.get("problems", ()) if isinstance(o, dict)):
        out.append("judgement is pass although a serious problem is listed")
    if key == "council-summary" and not out:
        from . import council as rules  # pylint: disable=import-outside-toplevel
        out += ["Do not argue with how many agree. Say what each side rests on"] if rules.counts_heads(answer) else []
    tests = answer.get("tests")
    if answer.get("judgement") == "pass" and isinstance(tests, dict) and tests.get("failed"):
        out.append("judgement is pass although tests failed")
    return out


def tidy(answer):
    """The answer with each basis written one way, so that a stray space or capital changes nothing."""
    def one(item):
        if not isinstance(item, dict) or not isinstance(item.get("basis"), str):
            return item
        basis = item["basis"].strip()
        return dict(item, basis="assumption" if basis.casefold() == "assumption" else basis)
    return {k: [one(i) for i in v] if isinstance(v, list) else v for k, v in answer.items()} if isinstance(answer, dict) else answer


def cited(key, answer, rows):
    """The records an answer rests on, in order."""
    found = []
    for name, kind in contract(key)["gives"].items():
        if kind in ("points", "checked"):
            found += [i["basis"] for i in answer.get(name, ()) if i.get("verdict") != "not found"]
        elif kind == "tests" and answer.get(name, {}).get("receipt"):
            found.append(answer[name]["receipt"])
    return list(dict.fromkeys(f for f in found if f in rows))


RECORD = re.compile(r"[A-Z]{3}-\d+|[a-z]+")


def _basis(where, basis, place):
    if not is_text(basis):
        return [f"{where} has no basis. Name a record, address or file, or write: assumption"]
    basis = basis.strip()
    if basis == "assumption" or re.match(r"https?://[^\s/]+\.[^\s/]+", basis):
        return []
    if RECORD.fullmatch(basis) and (basis in place["rows"] or re.match(r"[A-Z]{3}-\d", basis)):
        if basis not in place["rows"] or place["rows"][basis]["op"] == "retract":
            return [f"{where} cites {basis}, which is not a record here"]
        if place["states"][basis]["state"] != "current":
            return [f"{where} cites {basis}, which needs review first"]
        return []
    return [] if _exists(basis.split(":")[0].split("#")[0], place) else [f"{where} cites {basis!r}, which is no record, address or existing file"]


def _exists(name, place):
    if place["base"] is None or Path(name).is_absolute():
        return False
    home = Path(place["base"]).resolve()
    path = (home/name).resolve()
    return home in path.parents and path.exists()


def _text(name, v, place):
    return [] if is_text(v) else [f"{name} is empty"]


def _texts(name, v, place):
    return [] if isinstance(v, list) and all(is_text(x) for x in v) else [f"{name} must be a list of texts"]


def _items(name, v, fields):
    """Problems with a list of objects that each need some text fields."""
    if not isinstance(v, list) or not all(isinstance(x, dict) for x in v):
        return [f"{name} must be a list of objects"]
    return [f"{name} {n} has no {f}" for n, x in enumerate(v, 1) for f in fields if not is_text(x.get(f))]


def _points(name, v, place):
    wrong = _items(name, v, ("text", "basis"))
    if wrong:
        return wrong
    return [p for n, x in enumerate(v, 1) for p in _basis(f"{name} {n}", x["basis"], place)] or ([] if v else [f"{name} is empty"])


def _options(name, v, place):
    return _items(name, v, ("name", "for", "against")) or ([] if len(v) >= 2 else [f"{name} needs at least two choices"])


def _objections(name, v, place):
    return _items(name, v, ("text", "would_change")) or [f"{name} {n} needs a severity from 1 to 5" for n, x in enumerate(v, 1)
                                                         if type(x.get("severity")) is not int or not 1 <= x["severity"] <= 5]


def _answers(name, v, place):
    wrong = _items(name, v, ("objection", "response"))
    if wrong:
        return wrong
    given = {x["objection"] for x in v}
    out = [f"Objection {o['id']} is not answered: {o['text']}" for o in place["objections"] if o["id"] not in given]
    return out+[f"{name} {n} must say accepted: true or false" for n, x in enumerate(v, 1) if not isinstance(x.get("accepted"), bool)]


def _sums(name, v, place):
    wrong = _items(name, v, ("title", "formula"))
    if wrong or not v:
        return wrong or [f"{name} is empty"]
    out = []
    for n, x in enumerate(v, 1):
        try:
            right = finance.calculate(x["formula"], x.get("inputs"))
        except (ValueError, TypeError, ArithmeticError, LookupError, AttributeError) as error:
            out.append(f"{name} {n} cannot be recomputed: {error}")
            continue
        if "value" in right and right["value"] != x.get("value"):
            out.append(f"{name} {n}: {x['formula']} gives {right['value']}, not {x.get('value')}")
        elif "value" not in right:
            shown = x.get("value")
            bad = [k for k, value in shown.items() if right.get(k, "?") != value] if isinstance(shown, dict) else ["value"]
            out += [f"{name} {n}: {k} does not match the recomputed {x['formula']}. Copy it from `calc`" for k in bad]
    return out


def _tests(name, v, place):
    if not isinstance(v, dict) or not is_text(v.get("command")) or not is_text(v.get("revision")):
        return [f"{name} needs the command that was run and the revision it ran on"]
    counts = [k for k in ("passed", "failed", "skipped") if type(v.get(k)) is not int or v[k] < 0]
    if counts:
        return [f"{name} needs whole numbers for {', '.join(counts)}"]
    if v["passed"]+v["failed"] == 0:
        return [f"{name} says that nothing ran"]
    if not v.get("receipt"):
        return []
    row = place["rows"].get(v["receipt"])
    if not row or row["type"] != "receipt" or row["op"] == "retract":
        return [f"{name} names {v['receipt']}, which is not an imported test report"]
    return [f"{name} says {k} is {v[k]}, but {v['receipt']} says {row['data'][k]}" for k in ("revision", "passed", "failed", "skipped") if v[k] != row["data"][k]]


def _files(name, v, place):
    return _texts(name, v, place) or ([] if v else [f"{name} is empty"]) or [f"{name}: {f} does not exist in this folder" for f in v if not _exists(f, place)]


def _checked(name, v, place):
    out = _items(name, v, ("claim",))
    if out or not v:
        return out or [f"{name} is empty"]
    for n, x in enumerate(v, 1):
        if x.get("verdict") not in ("supported", "contradicted", "not found"):
            out.append(f"{name} {n} needs a verdict: supported, contradicted or not found")
        elif x["verdict"] != "not found":
            out += [f"{name} {n} calls a claim {x['verdict']} on an assumption"] if x.get("basis") == "assumption" else _basis(f"{name} {n}", x.get("basis"), place)
    return out


def _stances(name, v, place):
    wrong = _items(name, v, ("point", "why", "would_change"))
    if wrong:
        return wrong
    asked, given = place["council"].get("answer", ()), [x["point"] for x in v]
    out = [f"Point {p} is not answered" for p in asked if p not in given]+[f"{name} names {p}, which is not a point to answer" for p in given if p not in asked]
    out += [f"{name} answers {p} twice" for p in sorted({p for p in given if given.count(p) > 1})]
    return out+[f"{name} {n} must be one of: agree, partly, disagree" for n, x in enumerate(v, 1) if x.get("stance") not in ("agree", "partly", "disagree")]


def _groups(duty, *fields):
    """A list whose entries name points of a council. `duty` says which points they must, or may only, name."""
    def look(name, v, place):
        wrong = _items(name, v, ("text", *fields))
        if wrong or not all(isinstance(x.get("points"), list) and x["points"] and all(isinstance(p, str) for p in x["points"]) for x in v):
            return wrong or [f"Each entry of {name} must name the points it is about"]
        named, points = [p for x in v for p in x["points"]], place["council"].get(duty, ())
        out = [f"{name} names {p}, which is {'disputed or unknown' if duty == 'agreed' else 'not one of its points'}" for p in dict.fromkeys(named) if p not in points]
        return out+([] if duty == "agreed" else [f"{name} leaves out {p}" for p in points if p not in named])
    return look


def _choice(*allowed):
    return lambda name, v, place: [] if v in allowed else [f"{name} must be one of: {', '.join(allowed)}"]


CHECKS = dict(text=_text, draft=_text, list=_texts, queries=_texts, points=_points, options=_options, objections=_objections, answers=_answers, sums=_sums, tests=_tests, files=_files,
              tasks=lambda name, v, place: _items(name, v, ("title", "acceptance", "owner")) or ([] if v else [f"{name} is empty"]), checked=_checked,
              stances=_stances, agreed=_groups("agreed"), open=_groups("open", "settled_by"), minority=_groups("minority"),
              verdict=_choice("go", "wait", "stop"), judgement=_choice("pass", "fail", "unverified"))
