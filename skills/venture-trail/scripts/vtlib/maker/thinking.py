"""Three small decision aids: which way of thinking fits a wall, the verdict on an idea, and whether the task board is overloaded.

The kinds of wall and techniques, the nine questions with their verdict rules and the limits of the board come from makerskills:
  Repository: https://github.com/coreyhaines31/makerskills  Commit: d1ca17e61d017b2c68570e7b5261546efcda88d2
  Files: skills/unstuck/references/techniques.md, skills/business-brainstorm/SKILL.md, skills/business-brainstorm/references/framework.md, skills/project-manager/SKILL.md
  MIT License. Copyright (c) 2026 Corey Haines. The full text is in licenses/makerskills/LICENSE.
Changed for VentureTrail: tables and rules turned into code, texts shortened.
"""
import datetime as dt
import difflib
import re

from ..values import require
from ..views import live

WAYS = {
    "T1": ("Take the assumptions apart", "List every assumption in the sentence, also the hidden ones. Mark each as checked by you or only believed. Test the cheap beliefs now."),
    "T2": ("Turn it around", "How would you make sure this fails? Write that list honestly, then reverse each line."),
    "T3": ("Start from what is really required", "Leave out how it is done today. What do physics, money and the person strictly need? Build the shortest way from there."),
    "T4": ("Change the height", "One level up: what is this step for, and can that happen without it? One level down: what exactly fails, in which line or sentence?"),
    "T5": ("Work back from solved", "It is three months later and it works. Write the note about it. What must have been true just before?"),
    "T6": ("Borrow from elsewhere", "Describe the problem without its trade. Who has the same shape of problem in another field, and how do they solve it?"),
    "T7": ("Move the limit", "With no limit, what would you do, and what does a twentieth of that cost? With a tenth of what you have, what would you do?"),
    "T8": ("Say something wrong on purpose", "State an absurd version of the situation. Which direction does it point to?"),
    "T9": ("Change the part that blocks", "Substitute, combine, adapt, enlarge or shrink, use otherwise, remove, or reverse it."),
    "T10": ("Look at the no", "Who said no, and to what exactly? What does yes cost them, and can you take that away? If they understood and meant it, look for another door."),
}
WALLS = {
    "assumption": (["T1", "T3"], ["T5"], "something believed, not checked"), "framing": (["T1", "T4", "T2"], ["T5"], "the question itself may be wrong"), "gatekeeper": (["T1", "T10"], ["T6"], "a person or organisation said no"),
    "tool": (["T1", "T9", "T6"], ["T3"], "a program or service cannot do it"), "resource": (["T1", "T7"], ["T8"], "not enough money, time or people"), "physics": (["T1"], ["T4"], "a real law or number forbids it. Then change the goal"), "unclear": (["T1", "T4"], ["T8"], "none of these, or several"),
}
SIGNS = {"gatekeeper": r"refus|reject|said no|declin|denied|not allow|won't let|approval|policy|support (?:said|told)", "resource": r"afford|budget|money|too expensive|no time|not enough|deadline|only one person|headcount|capacity",
         "tool": r"\bapi\b|library|framework|browser|doesn't support|does not support|no endpoint|version|plugin|error|cannot export", "assumption": r"always been|everyone knows|supposed to|you can't just|impossible|has to be|must be",
         "physics": r"speed of light|physically|mathematically|proven impossible|thermodynamic", "framing": r"tried everything|keeps? (?:coming back|failing)|no idea|going in circles|wrong question"}
SORTS = ("now", "research", "wild", "dead")


def wall(text, kind=None):
    """The likely kind of wall and the techniques to use, with the words that decided it."""
    require(text.strip(), "Say what blocks you, in a sentence")
    require(kind is None or kind in WALLS, f"The kind is one of: {', '.join(WALLS)}")
    hits = {k: re.findall(p, text, re.I) for k, p in SIGNS.items()}
    best = sorted((k for k in hits if hits[k]), key=lambda k: -len(hits[k]))
    clear = kind or (best[0] if best and (len(best) == 1 or len(hits[best[0]]) > len(hits[best[1]])) else "unclear")
    lead, backup, why = WALLS[clear]
    return dict(kind=clear, meaning=why, because=sorted({w.lower() for w in hits.get(clear, ())}), others=[k for k in best if k != clear], steps=[dict(id=t, name=WAYS[t][0], do=WAYS[t][1]) for t in lead], if_stale=[dict(id=t, name=WAYS[t][0], do=WAYS[t][1]) for t in backup])


def angles(rows):
    """Check a list of ideas, each {text, sort, next}: enough of them, really different, and one to three chosen with a next step."""
    require(isinstance(rows, list) and all(isinstance(r, dict) and isinstance(r.get("text"), str) and r["text"].strip() for r in rows), "Give a list of objects, each with a text")
    bad = [f"{len(rows)} ideas. Collect at least 10 before you judge any"] if len(rows) < 10 else []
    for i, a in enumerate(rows):
        twin = next((n for n, b in enumerate(rows[:i], 1) if difflib.SequenceMatcher(None, a["text"].lower(), b["text"].lower(), autojunk=False).ratio() > 0.75), None)
        if twin:
            bad.append(f"Idea {i+1} is idea {twin} in other words")
        if a.get("sort") not in SORTS:
            bad.append(f"Idea {i+1} is not sorted: {', '.join(SORTS)}")
        if a.get("sort") == "dead" and not a.get("why"):
            bad.append(f"Idea {i+1} is dead without a reason in `why`")
    chosen = [a for a in rows if a.get("chosen")]
    alive = [a for a in rows if a.get("sort") in ("now", "wild", "research")]
    if alive and not 1 <= len(chosen) <= 3:
        bad.append(f"{len(chosen)} ideas are chosen. Choose one to three")
    bad += [f"Chosen without a next step: {a['text'][:60]}" for a in chosen if not a.get("next")]
    bad += [f"Chosen although dead: {a['text'][:60]}" for a in chosen if a.get("sort") == "dead"]
    return dict(ok=not bad, findings=bad, verdict="The wall is real. Change the goal" if rows and not alive else None)


ASKED = {"problem": "Is it a real, painful problem?", "audience": "Do you know exactly who has it, and can you reach them?", "offer": "Can the first version be said in one sentence?", "money": "Who pays, how much, how often?", "moat": "Why can others not copy it quickly?",
         "fit": "Does it fit what you already have?", "distribution": "How do the first hundred customers find it?", "energy": "Will you still want this in two years?", "cost": "Is it worth more than what it pushes aside?"}
MARKS = ("strong", "ok", "weak", "unknown")


def verdict(marks):
    """Build, sleep on it, pass or research first. The first rule that fits decides."""
    lacking = [f"{k} ({ASKED[k]})" for k in ASKED if marks.get(k) not in MARKS]
    require(not lacking and set(marks) <= set(ASKED), f"Mark each as {', '.join(MARKS)}. Still open: {', '.join(lacking) or 'none'}. Not known: {', '.join(sorted(set(marks)-set(ASKED))) or 'none'}")
    of = {m: [k for k in ASKED if marks[k] == m] for m in MARKS}
    dead = [k for k in ("problem", "energy") if marks[k] == "weak"]
    if dead:
        out = ("pass", f"{' and '.join(dead)} is weak, and nothing else makes up for that")
    elif marks["fit"] == "weak":
        out = ("take one angle", "It does not fit what you have. Use its best idea in something you run already")
    elif len(of["unknown"]) >= 3:
        out = ("research first", f"{len(of['unknown'])} answers are unknown: {', '.join(of['unknown'])}")
    elif len(of["strong"]) >= 5 and not [k for k in ("audience", "distribution") if marks[k] == "weak"]:
        out = ("build", f"{len(of['strong'])} strong answers and none of the four that matter most is weak")
    elif len(of["strong"]) >= 3 and len(of["weak"]) <= 2:
        out = ("sleep on it", "Some strong answers, not enough to start. Look again in 30 days")
    else:
        out = ("pass", f"Only {len(of['strong'])} strong answers, {len(of['weak'])} weak")
    return dict(verdict=out[0], why=out[1], would_change=[k for k in ASKED if marks[k] in ("weak", "unknown")], **of)


DOING, READY = 3, 10


def board(rows, today, history=()):
    """Open tasks in four groups, and whether too much is going on at once. Priority 1 and 2 count as important, a week as soon."""
    tasks = {k: r["data"] for k, r in live(rows, "task").items() if r["data"]["status"] in ("open", "doing")}
    since = {}
    for r in history:
        if r["type"] == "task" and r["op"] != "retract":
            if since.get(r["record"], (None,))[0] != r["data"].get("status"):
                since[r["record"]] = (r["data"].get("status"), dt.date.fromisoformat(r["recorded"][:10]))
    groups, notes = {"do": [], "plan": [], "hand on": [], "drop?": []}, []
    for k, t in tasks.items():
        soon = bool(t.get("due")) and dt.date.fromisoformat(t["due"]) <= today+dt.timedelta(days=7)
        groups[("do" if soon else "plan") if t["priority"] <= 2 else "hand on" if soon else "drop?"].append(k)
    doing = [k for k, t in tasks.items() if t["status"] == "doing"]
    if len(doing) > DOING:
        notes.append(f"{len(doing)} tasks are being done at once ({', '.join(doing)}). Finish some before you start more: {DOING} is enough")
    owners = {}
    for k in doing:
        owners.setdefault(tasks[k]["owner"], []).append(k)
    notes += [f"{who} has {len(ks)} tasks in work at once" for who, ks in owners.items() if len(owners) > 1 and len(ks) > 2]
    for k in doing:
        if k in since and (today-since[k][1]).days > 5:
            notes.append(f"{k} has been in work for {(today-since[k][1]).days} days. Is it blocked, or too big?")
    if len(tasks)-len(doing) > READY:
        notes.append(f"{len(tasks)-len(doing)} tasks wait. Above {READY} nobody reads the list. Drop or merge some")
    late = [k for k, t in tasks.items() if t.get("due") and dt.date.fromisoformat(t["due"]) < today]
    notes += [f"Late: {', '.join(late)}"] if late else []
    first = [k for k, t in tasks.items() if t["priority"] == 1]
    if len(tasks) >= 4 and len(first)*2 > len(tasks):
        notes.append(f"{len(first)} of {len(tasks)} tasks have priority 1, so the number says nothing")
    return dict(groups={g: [dict(record=k, title=tasks[k]["title"], due=tasks[k].get("due"), owner=tasks[k]["owner"]) for k in sorted(v, key=lambda k: (tasks[k].get("due") or "9", tasks[k]["priority"]))] for g, v in groups.items()}, notes=notes)
