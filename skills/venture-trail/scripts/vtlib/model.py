"""Typed records kept beside the thirteen stages.

A field kind is one of: text, number, count, money, score (1 to 5), percent,
date, past (a date that is not in the future), list, json, ref, or a|b|c for a
fixed choice. A trailing ? makes the field optional.
"""
from .values import date, is_number, is_text, require

TYPES = {}


def define(name, prefix, purpose, /, **fields):
    TYPES[name] = dict(prefix=prefix, purpose=purpose, fields=fields)


QUALITY = "firsthand|reported|inferred|synthetic"

define("source", "SRC", "Where something was learned: an interview, document, page or note.",
       title="text", kind="interview|document|web|analytics|note|ai_generated", ref="text", observed="past",
       quality=QUALITY, scope="text?", geography="text?", units="text?", owner="text?", expires="date?",
       limitation="text?", file="text?", sha256="text?", text="text?")
define("dataset", "DAT", "Rows that are counted or added up, such as orders. A wrong row is excluded, never erased.",
       title="text", ref="text", observed="past", quality=QUALITY, key="text?", columns="list", rows="json",
       geography="text?", units="text?", owner="text?", expires="date?", limitation="text?", file="text?",
       sha256="text?")
define("claim", "CLM", "A statement someone could check, with evidence for and against it.",
       statement="text", kind="fact|belief|estimate", scope="text?", geography="text?", period="text?",
       confidence_basis="text?", owner="text?", expires="date?")
define("assumption", "ASM", "Something the plan needs to be true that has not been shown yet.",
       statement="text", impact="score", uncertainty="score", status="open|testing|held|failed", test="text?",
       owner="text?")
define("interview", "INT", "One conversation. Use a participant code, not a name.",
       participant="text", observed="past", segment="text", basis="firsthand|reported|simulated",
       past_behavior="text", current_solution="text?", quote="text?", tags="list?", limitation="text?")
define("competitor", "CMP", "An alternative the buyer has today, including doing nothing.",
       name="text", kind="direct|substitute|do_nothing", offer="text", price="money?", currency="text?",
       period="text?", strength="text", weakness="text", observed="past", ref="text")
define("experiment", "EXP", "A test with its pass rule fixed before measuring.",
       hypothesis="text", rival="text", method="text", metric="text", direction=">=|<=", threshold="number",
       min_sample="count", deadline="date", population="text?", eligibility="text?", measurement="text?", owner="text?",
       stop_rule="text?")
define("measurement", "MEA", "What an experiment measured.",
       experiment="ref", value="number", sample="count", observed="past", limitation="text")
define("decision", "DEC", "A choice among named options, with what it costs to choose it.",
       question="text", options="list", verdict="go|wait|stop", choice="text", rationale="text",
       opportunity_cost="text", downside="text", owner="text", revisit="date")
define("calculation", "CAL", "A number that can be reproduced from its inputs.",
       title="text", formula="text", inputs="json", note="text?")
define("task", "TSK", "One piece of work with a check for being done.",
       title="text", acceptance="text", priority="score", status="open|doing|done|dropped", owner="text",
       due="date?", promised_to="text?")
define("risk", "RSK", "Something that could go wrong at release and how to undo it.",
       title="text", likelihood="score", severity="score", mitigation="text", rollback="text",
       irreversible="text?", owner="text", status="open|mitigated|accepted")
define("outcome", "OUT", "What happened after a decision, including a stop.",
       about="ref", expected="text", actual="text", observed="past", result="better|as_expected|worse|stopped",
       lesson="text")
define("receipt", "RCP", "A test report that was read and checked, tied to one revision of the product.",
       title="text", revision="text", format="junit|jest", passed="count", failed="count", skipped="count",
       failures="json", ran_at="text?", imported="past", sha256="text", file="text?", suite="text?")
define("approval", "APR", "One person's review of the exact content of one record.",
       target="ref", content="text", reviewer="text", verdict="approved|rejected", note="text")

# Memory. `origin` says how something came to be known, and an inference never counts as evidence.
ORIGIN = "observed|stated|external|inferred|predicted"

define("person", "PER", "Someone the project deals with. Keep only what the work needs.",
       name="text", aliases="list?", role="text?", organization="text?", handles="list?", same_as="ref?", different_from="list?",
       note="text?")
define("company", "ORG", "An organization: customer, supplier, investor or rival.",
       name="text", aliases="list?", kind="text?", handles="list?", same_as="ref?", different_from="list?", note="text?")
define("product", "PRO", "Something offered or used.",
       name="text", aliases="list?", kind="text?", handles="list?", same_as="ref?", different_from="list?", note="text?")
define("fact", "FCT", "One value of one thing, and since when. A later value ends an earlier one.",
       subject="text", attribute="text", value="text", unit="text?", period="text?", since="date?", until="date?", origin=ORIGIN,
       observed="past?", ref="text?", expires="date?", note="text?")
define("goal", "GOL", "What the project is trying to reach, with a number and a date where possible.",
       statement="text", metric="text?", target="number?", actual="number?", start="number?", due="date?",
       status="active|reached|missed|dropped", owner="text?", note="text?")
define("constraint", "CON", "A limit that plans have to respect.",
       statement="text", kind="budget|time|people|legal|technical|other", until="date?", owner="text?")
define("lesson", "LES", "Something learned that should change what happens next time.",
       statement="text", applies_to="text", origin=ORIGIN, learned="past", note="text?")
define("preference", "PRF", "How someone wants things done.", statement="text", whose="text?", origin=ORIGIN, note="text?")
define("meeting", "MTG", "What was discussed, decided and promised.",
       title="text", observed="past", attendees="list", summary="text", open_questions="list?", file="text?")
define("event", "EVT", "Something that happened, on a date.", title="text", observed="past", origin=ORIGIN, ref="text?", note="text?")
define("share", "SHR", "Permission for other projects in this file to read one record.", record="ref", reason="text")

define("routine", "RTN", "A report that is due every day, week or month.",
       title="text", work="today|weekly|monthly|conflicts|ready", every="day|week|month", weekday="text?", begins="date", status="active|paused", last="date?")
define("question", "QST", "Something the project does not know yet.",
       question="text", why="text?", status="open|answered|dropped", answer="text?", owner="text?")

# Work in steps. Kept as records, so a corrected fact reopens exactly the results that used it.
define("run", "RUN", "A goal being worked on in steps.",
       goal="text", workflow="text", steps="json", limits="json", understood="json?")
define("step", "STP", "One step of a run: who did it, what came out and what it rests on.",
       title="text", run="text", key="text", role="text", phase="started|done|failed|unknown|skipped", attempt="count", by="text", result="json?",
       problem="text?", usage="json?")
define("halt", "HLT", "A run that a person stopped.", run="text", reason="text")

# `seen` holds the prints of both wordings that were judged.
define("relation", "REL", "How two records are connected, or a suggested connection that a person refused.",
       title="text", one="text", other="text", how="text", status="accepted|refused", since="date?", until="date?", seen="text?")

ENTITIES = ("person", "company", "product")

# Made only by reading a report or by a person reviewing, never typed in or edited.
PROTECTED = {"receipt": "Import a test report instead", "approval": "Review the record instead",
             "share": "Use share and unshare instead", "run": "Use `ask` or `run start` instead", "step": "Use the run commands instead",
             "halt": "Use `run stop` instead", "relation": "Use `memory link` or `memory refuse` instead"}

# Editing these never changes what a dependent record concluded.
SILENT = {"different_from", "actual", "owner", "title", "note", "priority", "due", "file", "sha256", "suite", "attempt", "by", "problem", "usage", "last"}


def check(type_, data, today):
    """Validate the shape of a record. Unknown fields are errors."""
    require(type_ in TYPES, f"Unknown record type {type_!r}. Use one of: {', '.join(TYPES)}")
    fields = TYPES[type_]["fields"]
    require(isinstance(data, dict), "Record data must be an object")
    extra = sorted(set(data)-set(fields))
    require(not extra, f"Unknown field for a {type_}: {', '.join(extra)}")
    absent = [f"{n} ({told(k)})" for n, k in fields.items() if data.get(n) is None and not k.endswith("?")]
    require(not absent, f"{'An' if type_[0] in 'aeiou' else 'A'} {type_} still needs: {', '.join(absent)}")
    for name, kind in fields.items():
        if data.get(name) is None:
            continue
        check_field(name, kind.rstrip("?"), data[name], today)


def told(kind):
    """A field kind in words."""
    if kind in (">=|<=",) or "|" in kind:
        return " or ".join(kind.split("|"))
    return dict(past="a day that is not in the future", date="a day such as 2027-01-31", score="1 to 5", count="a whole number", ref="a record such as EXP-1",
                list="a list, in the terminal with ; between the parts").get(kind, kind)


def check_field(name, kind, v, today):
    if kind in ("text", "ref"):
        require(is_text(v), f"Missing {name}")
    elif "|" in kind or kind in (">=", "<="):
        require(isinstance(v, str) and v in kind.split("|"), f"{name} must be one of: {', '.join(kind.split('|'))}")
    elif kind in ("number", "money", "percent"):
        require(is_number(v), f"{name} must be a number")
        require(kind == "number" or v >= 0, f"{name} cannot be negative")
        require(kind != "percent" or v <= 100, f"{name} is a percentage from 0 to 100")
    elif kind in ("count", "score"):
        require(type(v) is int, f"{name} must be a whole number")
        require(v >= 0, f"{name} cannot be negative")
        require(kind != "score" or 1 <= v <= 5, f"{name} is a score from 1 to 5")
    elif kind in ("date", "past"):
        day = date(v, name)
        require(kind != "past" or day <= today, f"{name} is in the future")
    elif kind == "list":
        require(isinstance(v, list) and v and all(is_text(x) for x in v), f"{name} must be a list of short texts")
    else:
        require(kind == "json" and isinstance(v, (dict, list)), f"{name} must be structured data")
