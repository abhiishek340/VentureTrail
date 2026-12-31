"""A local queue of post drafts, checked for rhythm, length and habits. Nothing is ever published from here.

The three kinds of post, the rhythm and the limits come from makerskills:
  Repository: https://github.com/coreyhaines31/makerskills  Commit: d1ca17e61d017b2c68570e7b5261546efcda88d2
  Files: skills/jab-hook/SKILL.md, skills/jab-hook/references/content-types.md, skills/jab-hook/references/voice.md
  MIT License. Copyright (c) 2026 Corey Haines. The full text is in licenses/makerskills/LICENSE.
Changed for VentureTrail: written as code over a file on this computer, without Typefully.
"""
import collections
import datetime as dt
import difflib
import json
import os
from pathlib import Path
import re

from .. import evidence
from ..values import require

KINDS = {"ask": "asks for something: buy, sign up, book", "build": "shows work in progress", "teach": "gives something useful"}
PLACES = {"x": (280, 280), "linkedin": (3000, 400), "bluesky": (300, 300), "mastodon": (500, 500), "threads": (500, 500)}
OVERDUE, FRESH, ASKS_A_WEEK, A_DAY = 21, 14, 2, 2
WEAK = ("btw", "psa", "hot take", "just dropped", "excited to share", "excited to announce", "thrilled to", "big news", "unpopular opinion", "a thread")
FILE = Path(".venturetrail/posts.json")


def load(base="."):
    path = Path(base)/FILE
    if not path.exists():
        return []
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
        require(isinstance(found, list) and all(isinstance(p, dict) and {"id", "kind", "about", "place", "text", "state"} <= set(p) for p in found), "")
        return found
    except ValueError:
        raise ValueError(f"{path} is damaged. Repair it or move it away") from None


def save(posts, base="."):
    path = Path(base)/FILE
    path.parent.mkdir(exist_ok=True)
    part = path.with_suffix(".new")
    part.write_text(json.dumps(posts, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
    os.replace(part, path)


def fresh(posts, kind, about, place, text, day=None, state="draft"):
    require(kind in KINDS, "The kind is ask, build or teach")
    require(place in PLACES, f"The place is one of: {', '.join(PLACES)}")
    require(text.strip() and about.strip(), "A post needs its text and what it is about")
    if day:
        dt.date.fromisoformat(day)
    return dict(id=max([p["id"] for p in posts], default=0)+1, kind=kind, about=about.strip(), place=place, text=evidence.guard(text.strip(), "This post"), day=day, state=state)


def length(text, place):
    """How long the place counts it. X counts wide signs double and every address as 23."""
    if place != "x":
        return len(text)
    links = re.findall(r"https?://\S+", text)
    rest = re.sub(r"https?://\S+", "", text)
    return 23*len(links)+sum(1 if ord(c) < 0x1100 or 0x2000 <= ord(c) <= 0x200d or 0x2010 <= ord(c) <= 0x201f or 0x2032 <= ord(c) <= 0x2037 else 2 for c in rest)


def look(post):
    """What to fix in one draft."""
    out, text, (most, comfort) = [], post["text"], PLACES[post["place"]]
    size = length(text, post["place"])
    if size > most:
        out.append(f"{size} characters, {post['place']} takes {most}")
    elif size > comfort:
        out.append(f"{size} characters. Above {comfort} fewer people read to the end")
    if re.search(r"https?://", text):
        out.append("Has a link in the text. Put it in the first reply")
    if re.search(r"(?<!\w)#[A-Za-z]\w+", text):
        out.append("Has hashtags")
    if re.search(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]", text):
        out.append("Has emoji")
    start = re.sub(r"^\W+", "", text.lower())
    out += [f"Opens with \"{w}\", which says nothing yet" for w in WEAK if re.match(re.escape(w)+r"\b", start)]
    return out


def check(posts, today):
    """Faults of single drafts and of the whole row, as dicts with the post they concern."""
    out = [dict(post=p["id"], text=t) for p in posts if p["state"] == "draft" for t in look(p)]
    for i, p in enumerate(posts):
        for q in posts[:i]:
            if "draft" in (p["state"], q["state"]) and not (p["about"] == q["about"] and p["place"] != q["place"] and p.get("day") == q.get("day")) \
                    and difflib.SequenceMatcher(None, p["text"].casefold(), q["text"].casefold(), autojunk=False).ratio() > 0.8:
                out.append(dict(post=p["id"], text=f"Nearly the same as post {q['id']}"))
    dated = sorted((p for p in posts if p.get("day")), key=lambda p: (p["day"], p["id"]))
    for place in PLACES:
        row = [p for p in dated if p["place"] == place]
        for day, n in collections.Counter(p["day"] for p in row).items():
            if n > A_DAY:
                out.append(dict(post=None, text=f"{n} posts on {place} on {day}. {A_DAY} a day is the most"))
        asks = [p for p in row if p["kind"] == "ask"]
        for a, b in zip(asks, asks[1:]):
            if (dt.date.fromisoformat(b["day"])-dt.date.fromisoformat(a["day"])).days <= 1 and "draft" in (a["state"], b["state"]):
                out.append(dict(post=b["id"], text=f"Asks for something right after post {a['id']} did, on {place}"))
        for i, p in enumerate(asks):
            start = dt.date.fromisoformat(p["day"])
            many = [q for q in asks[i:] if (dt.date.fromisoformat(q["day"])-start).days < 7]
            if len(many) == ASKS_A_WEEK+1 and any(q["state"] == "draft" for q in many):
                out.append(dict(post=many[-1]["id"], text=f"The third ask within a week on {place}. {ASKS_A_WEEK} is the most"))
        for a in row:
            for b in asks:
                if a["kind"] == "build" and a["about"] == b["about"] and b["state"] == "draft" and (dt.date.fromisoformat(b["day"])-dt.date.fromisoformat(a["day"])).days == 1:
                    out.append(dict(post=b["id"], text=f"Asks about {b['about']} one day after post {a['id']} showed work on it. Wait some days"))
    recent = [p for p in dated if today-dt.timedelta(days=30) <= dt.date.fromisoformat(p["day"]) <= today+dt.timedelta(days=30)]
    asks = sum(p["kind"] == "ask" for p in recent)
    if len(recent) >= 5 and asks*3 > len(recent):
        out.append(dict(post=None, text=f"{asks} of {len(recent)} posts ask for something. Give at least two for each ask"))
    return out


def standing(posts, today):
    """Days since each subject last had a post that asks, longest first."""
    out = []
    for about in dict.fromkeys(p["about"] for p in posts):
        days = [dt.date.fromisoformat(p["day"]) for p in posts if p["about"] == about and p["kind"] == "ask" and p["state"] == "posted" and p.get("day") and dt.date.fromisoformat(p["day"]) <= today]
        out.append(dict(about=about, days=(today-max(days)).days if days else None, overdue=not days or (today-max(days)).days > OVERDUE))
    return sorted(out, key=lambda s: -(s["days"] if s["days"] is not None else 10**6))


def plan(posts, today, days=7):
    """A kind and a subject for each day: at most two asks a week, never next to each other, giving posts between."""
    row = standing(posts, today)
    due = [s["about"] for s in row if s["days"] is None or s["days"] >= FRESH]
    taken = {p["day"]: p for p in posts if p.get("day") and p["state"] == "draft"}
    past = [p for p in posts if p["kind"] == "ask" and p.get("day")]
    out, give = [], ["teach", "build"]
    for n in range(days):
        day = today+dt.timedelta(days=n)
        if day.isoformat() in taken:
            p = taken[day.isoformat()]
            out.append(dict(day=day.isoformat(), kind=p["kind"], about=p["about"], post=p["id"]))
            continue
        near = [dt.date.fromisoformat(p["day"]) for p in past]+[dt.date.fromisoformat(p["day"]) for p in out if p["kind"] == "ask"]
        if due and all(abs((day-d).days) > 2 for d in near) and sum(0 <= (day-d).days < 7 for d in near) < ASKS_A_WEEK:
            out.append(dict(day=day.isoformat(), kind="ask", about=due.pop(0), post=None))
        else:
            out.append(dict(day=day.isoformat(), kind=give[0], about=None, post=None))
            give.reverse()
    return out
