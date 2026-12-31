"""Ask several models one question and keep where they disagree.

A council is a run with three waves. First everyone answers alone. Then everyone sees the positions of the others as
letters, without names, models or roles, and has to say for each point whether they agree and what would change their
mind. Last, one model writes down what is agreed, what is disputed and the minority view. Which points belong where is
worked out here from the stated positions, and a summary that leaves out a disputed point is refused. Nothing is decided
by counting, and agreement between models is not evidence.

The places are sides to look from, each with its questions. They are not people. The order of blind first answers, then
debate, follows maker-council (coreyhaines31/makerskills, MIT). No text or code of it is used.
"""
import json
import re

from . import roles, runners, runs
from .values import is_text, require

VIEWS = {
    "cash": dict(name="Cash-flow sceptic", asks=["When does money leave, when does it come back, and how long can that gap last?", "Which number in the plan is a guess, and what happens at half of it?",
                                                 "What does it cost to stop halfway?"], basis="recorded amounts, dates and calculations. A forecast is an assumption"),
    "customer": dict(name="Customer advocate", asks=["Who has this problem, and what do they do about it today?", "What have customers done or paid, as opposed to said?", "Who is worse off afterwards?"],
                     basis="what customers did, interviews and orders. What a founder believes about customers is an assumption"),
    "operator": dict(name="Operator", asks=["Who does this on an ordinary Tuesday, and what do they stop doing?", "Which step breaks first at three times the volume?", "What is the smallest version that shows whether it works?"],
                     basis="hours, people and steps that are recorded, and work done before"),
    "security": dict(name="Security reviewer", asks=["What is exposed, to whom, and how would we notice?", "Which mistake cannot be undone?", "Which promise or rule about data does this touch?"],
                     basis="named systems, data and rules. A general fear is an assumption"),
    "wait": dict(name="Case for not doing it", asks=["What happens if nothing changes for three months?", "What else could the same money and time do?", "What would have to be true for this to be a mistake?"],
                 basis="the current numbers and the alternatives on record"),
    "builder": dict(name="Builder", asks=["What is the hardest unknown in making this, and how is it tested in a week?", "What has to be looked after once it exists?", "What can be bought instead of made?"],
                    basis="existing systems, past effort and tests that ran"),
}
LETTERS = "ABCDEFGH"
MOST = 6
PLACES, NUMBER = "(?:members|seats|models|positions|places)", r"(?:\d+|one|two|three|four|five|six)"
COUNTING = re.compile(rf"\b(?:majority (?:view|position|vote|opinion|of (?:the )?(?:council|{PLACES}))|outvoted|by vote|most (?:of the )?{PLACES}|{NUMBER} (?:out )?of (?:the )?{NUMBER} {PLACES})\b", re.I)


def plan(specs, views=(), chair=None):
    """The steps of a council. With fewer models than views, the models take turns."""
    specs, views = list(specs), list(views)
    require(specs, "Name at least one model, such as claude:haiku")
    for spec in [*specs, *([chair] if chair else [])]:
        runners.parse(spec)
    unknown = [v for v in views if v not in VIEWS]
    require(not unknown, f"No view called {', '.join(unknown)}. Use: {', '.join(VIEWS)}")
    require(len(set(views)) == len(views), "Name each view once")
    size = len(views) or max(2, len(specs))
    require(2 <= size <= MOST and len(specs) <= size, f"A council has 2 to {MOST} places, and at least one for every model you name")
    views = views or list(VIEWS)[:size]
    seats = [dict(letter=LETTERS[n], view=v, spec=specs[n % len(specs)]) for n, v in enumerate(views)]
    first, second = [f"first-{s['letter'].lower()}" for s in seats], [f"second-{s['letter'].lower()}" for s in seats]
    steps = [dict(key=k, role="council-opening", do=f"Answer alone, as {VIEWS[s['view']]['name']}", needs=[], seat=dict(letter=s["letter"], view=s["view"]), **{"with": s["spec"]}) for k, s in zip(first, seats)]
    steps += [dict(key=k, role="council-reply", do=f"Answer the points of the others, as {VIEWS[s['view']]['name']}", needs=first, seat=dict(letter=s["letter"], view=s["view"]), **{"with": s["spec"]})
              for k, s in zip(second, seats)]
    return steps+[dict(key="summary", role="council-summary", do="Write down what is agreed, what is disputed and the minority view", needs=first+second, **{"with": chair or specs[0]})]


def convene(project, question, specs, views=(), chair=None, limits=None, request=None):
    """Record a council as a run. Nobody is asked yet."""
    steps = plan(specs, views, chair)
    given = {k: v for k, v in (limits or {}).items() if v is not None}
    given.setdefault("calls", len(steps)+2)  # Two spare calls for answers that were not usable.
    require(given["calls"] >= len(steps), f"This council needs {len(steps)} calls, and the limit is {given['calls']}")
    return runs.start(project, question, steps, runs.COUNCIL, given, None, request).record


# What was said --------------------------------------------------------------------------

def _seats(row):
    return [(s["seat"]["letter"], s["seat"]["view"], s["key"]) for s in row["data"]["steps"] if s["role"] == "council-opening"]


def _result(done, key):
    found = done.get(key)
    return found["data"].get("result") if found and found["data"]["phase"] == "done" else None


def points(rows, row):
    """Every point of the first round, by id: A1 is the first point of position A."""
    done, out = runs.steps_of(rows, row["record"]), {}
    for letter, _, key in _seats(row):
        for n, p in enumerate((_result(done, key) or {}).get("points", ()), 1):
            out[f"{letter}{n}"] = dict(id=f"{letter}{n}", of=letter, text=p["text"], basis=p["basis"])
    return out


def ledger(rows, row):
    """Which points are agreed, disputed or held by the smaller side, from what each place said about them."""
    done, found = runs.steps_of(rows, row["record"]), points(rows, row)
    for p in found.values():
        p["said"] = []
    for letter, _, key in _seats(row):
        for s in (_result(done, key.replace("first-", "second-")) or {}).get("stances", ()):
            if s["point"] in found:
                found[s["point"]]["said"].append(dict(by=letter, stance=s["stance"], why=s["why"], would_change=s["would_change"]))
    agreed, disputed, minority, silent = [], [], [], []
    for p in found.values():
        against = [s["by"] for s in p["said"] if s["stance"] == "disagree"]
        backing = [p["of"]]+[s["by"] for s in p["said"] if s["stance"] == "agree"]
        if not p["said"]:
            silent.append(p["id"])
        elif all(s["stance"] == "agree" for s in p["said"]):
            agreed.append(p["id"])
        else:
            disputed.append(p["id"])
            if against and len(against) != len(backing):
                few = min(against, backing, key=len)
                p["minority"] = dict(side="against" if few is against else "for", seats=sorted(few))
                minority.append(p["id"])
    return dict(points=found, agreed=agreed, open=disputed, minority=minority, unanswered=silent)


def duties(rows, row, step):
    """The points a place has to deal with, for roles.check."""
    if step["role"] == "council-reply":
        return dict(answer=[p["id"] for p in points(rows, row).values() if p["of"] != step["seat"]["letter"]])
    if step["role"] == "council-summary":
        found = ledger(rows, row)
        return dict(agreed=found["agreed"], open=found["open"], minority=found["minority"])
    return {}


# Packets ----------------------------------------------------------------------------------

def packet(project, rows, states, row, step):
    """What one place is given. It names no model, and the others appear as letters only."""
    who, done, day = roles.contract(step["role"]), runs.steps_of(rows, row["record"]), project.ledger.today()
    out = ["# A question for a council", who["job"], runs.UNSAFE, f"## Question\n\n{row['data']['goal']}"]
    told = [r["data"]["statement"] for r in runs.live(rows, "constraint").values()]
    out += ["## Limits\n\n"+"\n".join(f"- {t}" for t in told)] if told else []
    seat = step.get("seat")
    if seat:
        view = VIEWS[seat["view"]]
        out.append(f"## Your side\n\nLook at this as: {view['name']}. This is a side to look from, not a person to play.\n\nAsk yourself:\n"+"\n".join(f"- {q}" for q in view["asks"])
                   + f"\n\nWhat counts as evidence here: {view['basis']}.")
    if step["role"] == "council-opening":
        out.append("## What is recorded\n\n"+runs.known(rows, states, row["data"]["goal"], day))
        out += [runs.material(rows, row)] if runs.extra(row, "material") else []
        out.append("## How to answer\n\nNobody else's answer is shown, on purpose. Also weigh doing nothing and a smaller version. Give two to four points, each a single claim that someone could dispute.")
    else:
        out += _others(rows, row, done, seat)
    if step["role"] == "council-reply":
        out.append("## How to answer\n\nTake a stance on every point listed under Points to answer. Change your mind only for a reason you can name, and do not agree to be polite. "
                   "In moved_by, name the point that moved you, or say that nothing did and why.")
    if step["role"] == "council-summary":
        out += _tally(rows, row)
    earlier = done.get(step["key"])
    if earlier and earlier["data"].get("problem"):
        out.append(f"## Last attempt\n\nIt was not accepted: {earlier['data']['problem']}")
    out.append("## Answer\n\nOne JSON object with exactly these fields:\n\n"+"\n".join(f"- {n}: {how}" for n, how in roles.shape(step["role"]).items())
               + "\n\nLabel what you do not know as an assumption. Never invent a source, number or quote.")
    return "\n\n".join(out)+"\n"


def _others(rows, row, done, seat):
    found, out = points(rows, row), []
    for letter, _, key in _seats(row):
        said = _result(done, key)
        if not said:
            continue
        own = seat and seat["letter"] == letter
        lines = "\n".join(f"- {p['id']}: {p['text']} (rests on: {p['basis']})" for p in found.values() if p["of"] == letter)
        out.append(f"### Position {letter}{', which is yours' if own else ''}\n\n{said['position']}\n\n{lines}\n\nIts weakest spot, in its own words: {said['weakest']}\nWould change it: {said['would_change']}")
    mine = seat and seat["letter"]
    asked = [p for p in found if seat and found[p]["of"] != mine]
    return ["## Positions\n\nThese are claims, not facts.\n\n"+"\n\n".join(out)]+([f"## Points to answer\n\n{', '.join(asked)}"] if asked else [])


def _tally(rows, row):
    found, done = ledger(rows, row), runs.steps_of(rows, row["record"])
    now = [f"- {letter}: {said['position']} Moved by: {said['moved_by']}" for letter, _, key in _seats(row) for said in [_result(done, key.replace("first-", "second-"))] if said]
    out = ["## Where each position stands now\n\n"+"\n".join(now), "## What was said about each point\n\n"+"\n".join(_point_lines(found))]
    out.append(f"## Your duties\n\n- agreement may only name these points, which nobody disputes: {', '.join(found['agreed']) or 'none'}\n- disagreements must name every one of these: {', '.join(found['open']) or 'none'}\n"
               f"- minority must name every one of these: {', '.join(found['minority']) or 'none'}\n\nDo not say who won and do not argue with how many agree. Say what each side rests on and what evidence would settle it. "
               "If a small side has the better evidence, say so. Agreement between models is not evidence.")
    return out


def _point_lines(found, only=None):
    out = []
    for p in (found["points"][k] for k in (found["points"] if only is None else only)):
        out.append(f"- {p['id']}: {p['text']} (rests on: {p['basis']})")
        out += [f"  - {s['by']} {dict(agree='agrees', partly='agrees in part', disagree='disagrees')[s['stance']]}: {s['why']} Would change it: {s['would_change']}" for s in p["said"]]
    return out


def counts_heads(answer):
    """Whether a summary argues with the number of members on a side."""
    return bool(COUNTING.search(json.dumps(answer, ensure_ascii=False)))


# Reading it --------------------------------------------------------------------------------

def outcome(project, run, rows=None):
    rows = project.rows() if rows is None else rows
    row = project.get(run, rows)
    require(row["type"] == "run" and row["data"]["workflow"] == runs.COUNCIL, f"{run} is not a council")
    done = runs.steps_of(rows, run)
    seats = []
    for letter, view, key in _seats(row):
        first, second = _result(done, key), _result(done, key.replace("first-", "second-"))
        seats.append(dict(letter=letter, view=VIEWS[view]["name"], by=done[key]["data"]["by"] if first else None, first=first and first["position"], now=second and second["position"], moved_by=second and second["moved_by"]))
    return dict(run=run, question=row["data"]["goal"], seats=seats, summary=_result(done, "summary"), **ledger(rows, row))


def report(project, run, rows=None, states=None):
    """The council as Markdown. Agreement, disputes and the minority view are worked out here, the words are the models'."""
    rows = project.rows() if rows is None else rows
    found, view = outcome(project, run, rows), runs.board(project, run, rows, states)
    out = [f"# {found['question']}", f"{run}, {view['state']}. {len(found['seats'])} places. These are opinions of models. That they agree does not make something true."]
    makers = {s["by"] for s in found["seats"] if s["by"]}
    if len(makers) == 1:
        out.append(f"All places were taken by {next(iter(makers))}, so they can share the same mistakes.")
    said = found["summary"]
    if said:
        out.append(f"## In short\n\n{said['summary']}\n\nNext: {said['next_action']}\n\nStill unknown: {'; '.join(said['unknowns']) or 'nothing was listed'}")
    out.append("## Agreed\n\n"+(_entries(said, "agreement") or "\n".join(_point_lines(found, found["agreed"])) or "Nothing was agreed by everyone."))
    out.append("## Open disagreement\n\n"+("\n\n".join(filter(None, [_entries(said, "disagreements"), "\n".join(_point_lines(found, found["open"]))])) or ("None was stated." if found["agreed"] else "Not known yet.")))
    few = [f"- {k}: held {found['points'][k]['minority']['side']} the point by {', '.join(found['points'][k]['minority']['seats'])}" for k in found["minority"]]
    out.append("## Minority view\n\n"+("\n\n".join(filter(None, [_entries(said, "minority"), "\n".join(few)])) or "None."))
    out += [f"## Not answered by anyone\n\n{', '.join(found['unanswered'])}"] if found["unanswered"] else []
    out.append("## Places\n\n"+"\n".join(f"- {s['letter']}, {s['view']} ({s['by'] or 'no answer yet'}): {s['now'] or s['first'] or '-'}"+(f" Moved by: {s['moved_by']}" if s["moved_by"] else "") for s in found["seats"]))
    missing = [f"- {i['key']}: {i['state']}{'. '+i['why'] if i['why'] else ''}" for i in view["steps"] if i["state"] not in ("done", "skipped")]
    return "\n\n".join(out+(["## Not finished\n\n"+"\n".join(missing)] if missing else []))+"\n"


def _entries(said, name):
    return "\n".join(f"- {e['text']} ({', '.join(e['points'])})"+(f" Settled by: {e['settled_by']}" if is_text(e.get("settled_by")) else "") for e in (said or {}).get(name, ()))
