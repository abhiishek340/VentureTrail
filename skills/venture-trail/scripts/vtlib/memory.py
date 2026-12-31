"""What the project knows, how well it knows it, and since when. Nothing here writes except `erase`.

Memory is stored in the same ledger as decisions, so corrections, undo, as-of views and dependencies work for
it too. Suggestions (duplicates, conflicts) are only ever suggestions: a person merges, replaces or dismisses.
"""
import datetime as dt
import hashlib
import hmac
import json
import re
import secrets
import sqlite3

from . import graph, views
from .engine import title
from .model import ENTITIES, SILENT, TYPES
from .store import seal
from .values import dumps, require, sha

LABELS = dict(observed="Observed fact", stated="Statement by a person", external="From an outside source", inferred="Inference, not evidence",
              predicted="Prediction")


# How well something is known ------------------------------------------------------

def label(rows, states, key, day=None):
    """One plain description of what kind of knowledge a record is, right now."""
    row, state = rows[key], states[key]
    if row["op"] == "retract":
        return "Withdrawn"
    if state["state"] != "current":
        return "Outdated: "+"; ".join(r["text"] for r in state["reasons"])
    data = row["data"]
    if row["type"] == "fact":
        phase = next((f for line in fact_lines(rows, states, day) for f in line["values"] if f["record"] == key), None)
        if phase and phase["phase"] == "conflict":
            return "Contradicted by "+", ".join(phase["against"])
        if phase and phase["phase"] == "past":
            return f"No longer true since {phase['until']}"
        if phase and phase["phase"] == "future":
            return f"Expected from {phase['since']}"
    if row["type"] in ("claim", "assumption"):
        verdict = views.standing(rows, states, key)["verdict"]
        return dict(unsupported="Unverified claim", contradicted="Contradicted claim", contested="Contested claim", supported="Supported claim",
                    reported="Reported claim")[verdict]
    if data.get("origin"):
        return LABELS[data["origin"]]
    if row["type"] == "source":
        return "Simulated or AI-generated material" if views.simulated(row) else "From an outside source"
    if row["type"] == "interview":
        return "Simulated conversation" if views.simulated(row) else "Statement by a person"
    return ""


# People, companies and products -----------------------------------------------------

def plain(name):
    return " ".join(re.findall(r"\w+", str(name).casefold()))


def entities(rows):
    return {k: r for k, r in rows.items() if r["type"] in ENTITIES and r["op"] != "retract"}


def canonical(rows, key):
    """Follow `same_as` to the record that stands for this one."""
    seen = set()
    while key in rows and rows[key]["op"] != "retract" and rows[key]["data"].get("same_as") and key not in seen:
        seen.add(key)
        following = rows[key]["data"]["same_as"]
        if following not in rows or rows[following]["op"] == "retract":
            break
        key = following
    return key


def names(rows):
    """Every known name in plain form, with the records it can mean."""
    found = {}
    for key, row in entities(rows).items():
        for name in [row["data"]["name"], *(row["data"].get("aliases") or ())]:
            found.setdefault(plain(name), set()).add(canonical(rows, key))
    return found


def resolve(rows, name, known=None):
    """The one record a name means, or None when unknown or ambiguous."""
    hits = (names(rows) if known is None else known).get(plain(name), ())
    return next(iter(hits)) if len(hits) == 1 else None


CROWDED = 4  # A contact detail on more records than this, such as an office number, identifies nobody.


def duplicates(rows):
    """Records that may be the same person or company. A suggestion with its reason, never a merge."""
    items, found = entities(rows), {}
    keys = [k for k in items if canonical(rows, k) == k]

    def suggest(a, b, why, strength):
        apart = set(items[a]["data"].get("different_from") or ()) | set(items[b]["data"].get("different_from") or ())
        if a != b and items[a]["type"] == items[b]["type"] and not apart & {a, b}:
            pair = tuple(sorted((a, b)))
            if pair not in found or found[pair]["strength"] < strength:
                found[pair] = dict(records=list(pair), names=[items[k]["data"]["name"] for k in pair], why=why, strength=strength)
    by_handle, by_name = {}, {}
    for key in keys:
        data = items[key]["data"]
        for handle in data.get("handles") or ():
            by_handle.setdefault(handle.strip().casefold(), []).append(key)
        for name in {plain(n) for n in [data["name"], *(data.get("aliases") or ())]}:
            by_name.setdefault(name, []).append(key)
    for handle, holders in by_handle.items():
        for other in holders[1:] if len(holders) <= CROWDED else ():
            suggest(holders[0], other, f"Both have {handle}", 3)
    for name, holders in by_name.items():
        for other in holders[1:]:
            suggest(holders[0], other, f"Both are called {name}", 2)
    from .engine import slips
    shown = sorted(by_name)
    for n, a in enumerate(shown):  # Sorted, so names with one slip after the first letters are near each other.
        for b in shown[n+1:n+40]:
            if a[:2] != b[:2]:
                break
            if min(len(a), len(b)) > 5 and abs(len(a)-len(b)) < 2 and slips(a, b) == 1 and not re.search(r"\d", a+b):
                suggest(by_name[a][0], by_name[b][0], f"{a} and {b} differ by one letter", 1)
    return sorted(found.values(), key=lambda d: (-d["strength"], d["records"]))


# Facts over time ----------------------------------------------------------------

def fact_lines(rows, states=None, day=None):
    """Facts grouped by what they describe, in order of time.

    A value holds until the next dated value starts. That end is worked out here and not stored, so undoing the
    newer value brings the older one back. Two values for the same moment, or without dates, are a conflict.
    """
    known, groups = names(rows), {}
    today = (day.isoformat() if day else "9999-12-31")
    for key, row in rows.items():
        if row["type"] != "fact" or row["op"] == "retract":
            continue
        d = row["data"]
        subject = resolve(rows, d["subject"], known) or plain(d["subject"])
        groups.setdefault((subject, plain(d["attribute"]), plain(d.get("unit") or ""), plain(d.get("period") or "")), []).append(key)
    out = []
    for keys in groups.values():
        first = rows[keys[0]]["data"]
        dated = sorted((k for k in keys if rows[k]["data"].get("since")), key=lambda k: (rows[k]["data"]["since"], k))
        undated = [k for k in keys if not rows[k]["data"].get("since")]
        ended = {k for k in undated if rows[k]["data"].get("until") and (not day or rows[k]["data"]["until"] <= today)}
        values = []
        for key in dated:
            d = rows[key]["data"]
            following = next((rows[k]["data"]["since"] for k in dated if rows[k]["data"]["since"] > d["since"]
                              and differs(rows[k]["data"]["value"], d["value"])), None)
            until = min(filter(None, (following, d.get("until"))), default=None)
            against = [k for k in dated if k != key and rows[k]["data"]["since"] == d["since"] and differs(rows[k]["data"]["value"], d["value"])]
            if not until:  # The value in force now also disagrees with one that has no date.
                against += [k for k in undated if k not in ended and d["since"] <= today and differs(rows[k]["data"]["value"], d["value"])]
            phase = "conflict" if against else "future" if d["since"] > today and day else "past" if until and (not day or until <= today) else "now"
            values.append(dict(record=key, value=d["value"], since=d["since"], until=until, phase=phase, against=against, origin=d["origin"]))
        for key in undated:
            d = rows[key]["data"]
            against = [] if key in ended else [k for k in undated if k != key and k not in ended and differs(rows[k]["data"]["value"], d["value"])]
            against += [v["record"] for v in values if key in v["against"]]
            values.append(dict(record=key, value=d["value"], since=None, until=d.get("until"), phase="conflict" if against else "past" if key in ended else "now",
                               against=against, origin=d["origin"]))
        for v in values:
            v["state"] = states[v["record"]]["state"] if states else "current"
        out.append(dict(subject=first["subject"], attribute=first["attribute"], unit=first.get("unit"), period=first.get("period"), values=values))
    return out


def differs(a, b):
    def number(text):
        cleaned = re.sub(r"[,\s$€£%]", "", str(text))
        return float(cleaned) if re.fullmatch(r"[-+]?\d+(\.\d+)?", cleaned) else None
    marks = [set(re.findall(r"[$€£%]", str(text))) for text in (a, b)]
    if all(marks) and marks[0] != marks[1]:
        return True
    x, y = number(a), number(b)
    return x != y if x is not None and y is not None else plain(a) != plain(b)


def conflicts(rows, states, day=None):
    """Facts that cannot both hold. Different dates are history, not a conflict."""
    out = []
    for line in fact_lines(rows, states, day):
        clash = [v for v in line["values"] if v["phase"] == "conflict" and v["state"] == "current"]
        if len(clash) > 1:
            out.append(dict(line, values=clash, text=f"{line['subject']} · {line['attribute']}: "+" or ".join(
                f"{v['value']} ({v['record']}, {LABELS[v['origin']].casefold()}{', since '+v['since'] if v['since'] else ', no date'})" for v in clash)))
    return out


NEGATIVE = {"not", "no", "never", "none", "without", "cannot", "neither", "nor", "nobody", "nothing"}


def restatements(rows, limit=20):
    """Statements that say almost the same thing. Different numbers, negations or names rule a pair out."""
    items = {}
    for key, row in rows.items():
        text = row["data"].get("statement")
        if text and row["op"] != "retract" and row["type"] in ("claim", "assumption", "lesson", "preference", "constraint"):
            tokens = re.findall(r"\w+", re.sub(r"n['’]t\b", " not", text.casefold()))
            items[key] = (row["type"], set(tokens), {t for t in tokens if t.isdigit()}, bool(NEGATIVE & set(tokens)),
                          set(re.findall(r"(?<=[a-z,] )[A-Z]\w+", text)))
    readers, found = {}, []
    for key, item in items.items():
        rare = sorted(item[1], key=lambda w: (len(readers.get(w, ())), w))[:6]
        near = {other for w in rare for other in readers.get(w, ())}
        for other in near:
            a, b = items[other], item
            overlap = len(a[1] & b[1])/len(a[1] | b[1])
            if overlap >= .75 and a[0] == b[0] and a[2] == b[2] and a[3] == b[3] and a[4] == b[4]:
                found.append(dict(records=[other, key], likeness=round(overlap, 2)))
        for word in item[1]:
            readers.setdefault(word, []).append(key)
    return sorted(found, key=lambda f: -f["likeness"])[:limit]


# Finding ------------------------------------------------------------------------

FUSE = 60  # Rank fusion constant. Large enough that one list cannot decide alone.


def find(rows, states, query, limit=10, types=None, day=None):
    """Search by words, names and misspellings, and say which of them matched.

    Every word must match first. Records with only some of the words are offered when nothing has them all.
    """
    terms = re.findall(r"\w+", query.casefold())
    require(terms, "Type at least one word to search for")
    live = {k: r for k, r in rows.items() if r["op"] != "retract" and (not types or r["type"] in types or k in types)}
    known, asked = names(rows), f" {plain(query)} "
    meant = {k for name, keys in known.items() if name and f" {name} " in asked for k in keys}
    alias = {k: sorted({row["data"]["name"], *(row["data"].get("aliases") or ())}) for k, row in entities(rows).items()}
    said = [n for k in meant for other in alias if canonical(rows, other) == k for n in alias[other]]
    docs = [(k, title(r), views.words_of(r)) for k, r in live.items()]
    lists = {}
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE VIRTUAL TABLE docs USING fts5(record UNINDEXED, title, body, tokenize='porter unicode61')")
        db.executemany("INSERT INTO docs VALUES(?,?,?)", docs)

        def ask(match, count=50):
            return [r[0] for r in db.execute("SELECT record FROM docs WHERE docs MATCH ? ORDER BY bm25(docs, 0, 4, 1), record LIMIT ?", (match, count))]
        useful = [t for t in terms if t not in FILLER] or terms
        lists["words"] = ask(" ".join(f'"{t}"' for t in useful[:-1])+f' "{useful[-1]}"*')
        if said:
            lists["name"] = [k for k in live if k in {canonical(rows, m) for m in meant} | meant]+ask(" OR ".join('"'+plain(n)+'"' for n in said))
        if not lists["words"]:
            lists["some words"] = ask(" OR ".join(f'"{t}"' for t in useful))
        if not any(lists.values()):
            lists["spelling"] = spelled_like(useful, docs)
    finally:
        db.close()
    score, how = {}, {}
    for arm, keys in lists.items():
        for rank, key in enumerate(dict.fromkeys(keys)):
            score[key] = score.get(key, 0)+1/(FUSE+rank+1)
            how.setdefault(key, []).append(arm)
    for key in score:  # A nudge, so that a current record precedes an outdated one that matches as well.
        score[key] *= 1 if states[key]["state"] == "current" else .97
    return described(rows, states, sorted(score, key=lambda k: (-score[k], k))[:limit], how, day, query, useful+said)


def described(rows, states, best, how, day, query, terms=None):
    """What a search tells about each record it found."""
    terms = terms or [t for t in re.findall(r"\w+", query.casefold()) if t not in FILLER]
    return [dict(record=k, type=rows[k]["type"], title=title(rows[k]), state=states[k]["state"], matched=how[k], label=label(rows, states, k, day),
                 observed=rows[k]["data"].get("observed") or rows[k]["data"].get("since"), snippet=around(views.words_of(rows[k]), terms)) for k in best]


FILLER = set("a an and are about as at be but by can did do does for from had has have how i if in into is it its me my of on or our out so than that the their "
             "them then there these they this to up us was we were what when where which who why will with you your".split())


def around(text, terms):
    flat = " ".join(text.split())
    spots = [s for s in (flat.casefold().find(str(t).casefold()) for t in terms) if s >= 0]
    start = max(0, min(spots, default=0)-40)
    return ("…" if start else "")+flat[start:start+140]+("…" if len(flat) > start+140 else "")


def spelled_like(terms, docs):
    """Records holding words that share most three-letter pieces with a term nothing else matched."""
    def pieces(word):
        padded = f"  {word} "
        return {padded[i:i+3] for i in range(len(padded)-2)}
    wanted = {t: pieces(t) for t in terms if len(t) > 3}
    out = []
    for key, name, body in docs:
        best = 0.0
        vocabulary = {w: pieces(w) for w in set(re.findall(r"\w+", (name+" "+body).casefold())) if len(w) > 3} if wanted else {}
        for want in wanted.values():
            best += max((len(want & have)/len(want | have) for have in vocabulary.values()), default=0)
        if wanted and best/len(wanted) >= .4:
            out.append((best, key))
    return [k for _, k in sorted(out, reverse=True)[:20]]


# Answering questions about the past ----------------------------------------------------

UNITS = dict(day=1, week=7, month=30, quarter=91, year=365)
NUMBERS = dict(a=1, an=1, one=1, two=2, three=3, four=4, five=5, six=6, seven=7, eight=8, nine=9, ten=10, twelve=12, couple=2, few=3)


def moment(question, today):
    """A past day named in a question and the words that name it, or (None, "")."""
    q = question.casefold()
    found = re.search(r"\b(\d+|"+"|".join(NUMBERS)+r")(?: of)? (day|week|month|quarter|year)s? ago\b", q)
    if found:
        count = int(found[1]) if found[1].isdigit() else NUMBERS[found[1]]
        return today-dt.timedelta(days=min(count*UNITS[found[2]], 36500)), found[0]
    found = re.search(r"\b(?:since |on |by |before |as of )?(\d{4}-\d{2}-\d{2})\b", q)
    if found:
        try:
            return dt.date.fromisoformat(found[1]), found[0]
        except ValueError:
            return None, ""
    found = re.search(r"\blast (week|month|quarter|year)\b", q)
    if found:
        return today-dt.timedelta(days=UNITS[found[1]]), found[0]
    found = re.search(r"\b(?:since |last |on )?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", q)
    if found:
        days = "monday tuesday wednesday thursday friday saturday sunday".split()
        return today-dt.timedelta(days=(today.weekday()-days.index(found[1])-1) % 7+1), found[0]
    return (today-dt.timedelta(days=1), "yesterday") if "yesterday" in q else (None, "")


KINDS = (
    ("changes", r"\bwhat(?:'s| has| have)? (?:been )?changed\b|\bwhat is new\b|\bwhat's new\b"),
    ("depends", r"\b(?:depends?|rests?|relies|rely|based) (?:up)?on\b|\bwould (?:break|change) if\b"),
    ("wrong", r"\b(?:assumptions?|bets?|beliefs?|predictions?|goals?)\b.*\b(?:wrong|false|failed|missed|disproved|incorrect|did not hold)\b|\bwhat were we wrong about\b"),
    ("lessons", r"\blessons?\b|\bwhat (?:did|have) (?:we|i) learn"),
    ("why", r"\bwhy (?:did|do|have|are|were|was|not)\b"),
    ("decided", r"\b(?:decide|decided|decision|decisions|choose|chose|chosen|agreed?)\b"),
)
NOISE = r"\b(?:reject(?:ed)?|which|decisions?|decided?|choose|chose|chosen|agreed?|proven|prove|wrong|false|failed|missed|lessons?|learn(?:ed|t)?|apply|applies|changed?|new|" \
        r"depends?|rests?|based|relies|rely|assumptions?|previous|earlier|startup|project|one|last|review|since|tell|know|goals?)\b"


def recall(project, question, shared=()):
    """Answer a question from what is recorded. Returns kind, text lines and the records used. Never guesses."""
    today = project.ledger.today()
    rows = project.rows()
    states = project.states(rows)
    day, said = moment(question, today)
    kind = next((k for k, pattern in KINDS if re.search(pattern, question.casefold())), "search")
    if kind == "search" and day and day < today:
        kind = "past"
    topic = " ".join(w for w in re.findall(r"\w+", re.sub(NOISE, " ", question.casefold().replace(said, " ") if said else question.casefold())) if w not in FILLER)
    answer = dict(question=question, kind=kind, topic=topic, day=day.isoformat() if day else None, lines=[], records=[], gaps=[])
    handlers = dict(changes=_changes, depends=_depends, wrong=_wrong, lessons=_lessons, why=_why, decided=_decided)
    if kind in handlers:
        handlers[kind](project, rows, states, topic, day, answer, shared)
    else:
        view, judged = (project.past(day) if day and kind == "past" else (rows, states))
        hits = find(view, judged, topic or question, day=day if kind == "past" else today) if view else []
        for hit in hits[:6]:
            _line(answer, hit["record"], f"{hit['title']} ({hit['record']}{', '+hit['label'] if hit['label'] else ''})")
    if kind in ("search", "decided", "why") and topic:
        for item in match_shared(shared, topic):
            if kind == "search" or item["type"] in ("decision", "stage"):
                note = "" if item["state"] == "current" else ", needs review there"
                answer["lines"].append(f"From {item['project']}: {item['title']} ({item['record']}, shared{note})")
    if not answer["lines"]:
        answer["gaps"].append("Nothing recorded answers this."+(f" The search was for: {topic}." if topic else ""))
    return answer


def match_shared(shared, words):
    """Shared records of other projects that hold every word of the question."""
    asked = set(re.findall(r"\w+", words.casefold()))-FILLER
    found = []
    for item in shared:
        values = [v for value in item["data"].values() for v in (value if isinstance(value, list) else [value])]
        if asked and asked <= set(re.findall(r"\w+", " ".join(map(str, [item["title"], *values])).casefold())):
            found.append(item)
    return found


def _line(answer, record, text):
    answer["lines"].append(text)
    if record and record not in answer["records"]:
        answer["records"].append(record)


def _about(rows, states, topic, wanted, limit=6):
    """Records of the wanted kinds on a topic. Without a topic, all of them."""
    if not topic:
        return [k for k in rows if rows[k]["op"] != "retract" and (rows[k]["type"] in wanted or k in wanted)][:limit]
    return [h["record"] for h in find(rows, states, topic, limit, wanted)]


def _choice(row):
    d = row["data"]
    if row["type"] == "decision":
        others = [o for o in d["options"] if o != d["choice"]]
        return f"{d['question']} → {d['choice']} ({d['verdict']}). Because: {d['rationale']}. Not chosen: {'; '.join(others)}"
    return f"{d['verdict']}: {d['rationale']}. Not chosen: {d['rejected']}"


def _decided(project, rows, states, topic, day, answer, shared):
    view, judged = project.past(day) if day else (rows, states)
    for key in _about(view, judged, topic, ("decision", "decide")):
        if key not in view:
            continue
        when = view[key]["recorded"][:10]
        _line(answer, key, f"{when}: {_choice(view[key])} ({key})")
        now = rows.get(key)
        if day and now and now["op"] == "retract":
            answer["lines"].append(f"   Since then it was withdrawn on {now['recorded'][:10]}.")
        elif day and now and now["data"] != view[key]["data"]:
            answer["lines"].append(f"   Since then it changed on {now['recorded'][:10]}: {_choice(now)}")
        if states[key]["state"] == "stale":
            answer["lines"].append("   It needs another look now: "+"; ".join(r["text"] for r in states[key]["reasons"]))


def _why(project, rows, states, topic, day, answer, shared):
    for key in _about(rows, states, topic, ("decision", "decide"), 3):
        _line(answer, key, f"{rows[key]['recorded'][:10]}: {_choice(rows[key])} ({key})")
        evidence = [l for l in views.trace(rows, states, key) if l["depth"] and l["cites"] and not l["repeated"]][:5]
        for item in evidence:
            _line(answer, item["record"], f"   Rests on {item['title']} ({item['record']}): "+"; ".join(f"{c['date']} {c['ref']}" for c in item["cites"][:2]))
        if not evidence:
            answer["gaps"].append(f"{key} names no evidence.")


def _depends(project, rows, states, topic, day, answer, shared):
    named = [k for k in rows if re.search(rf"\b{re.escape(k.casefold())}\b", answer["question"].casefold()) and rows[k]["op"] != "retract"]
    for key in (named or _about(rows, states, topic, None, 3) if topic or named else []):
        below = [k for k in graph.downstream(rows, key) if rows[k]["op"] != "retract"]
        if named or below:
            _line(answer, key, f"{title(rows[key])} ({key}) is used by {len(below)} record{'' if len(below) == 1 else 's'}")
        for other in below:
            _line(answer, other, f"   {title(rows[other])} ({other}, {states[other]['state']})")


def _wrong(project, rows, states, topic, day, answer, shared):
    for key, row in rows.items():
        d, bad = row["data"], None
        if row["op"] == "retract" or (day and row["recorded"][:10] < day.isoformat()):
            continue
        if row["type"] == "assumption" and d["status"] == "failed":
            bad = "The assumption did not hold"
        elif row["type"] == "goal" and d["status"] == "missed":
            bad = "The goal was missed"
        elif (row["type"] == "measurement" or key == "result") and row["computed"]["verdict"] == "missed":
            bad = "The test missed its rule"
        elif row["type"] == "claim" and views.standing(rows, states, key)["verdict"] == "contradicted":
            bad = "Evidence contradicts it"
        elif row["type"] == "outcome" and d["result"] == "worse":
            bad = f"Expected {d['expected']}, got {d['actual']}"
        if bad:
            _line(answer, key, f"{title(row)} ({key}). {bad}")


def _lessons(project, rows, states, topic, day, answer, shared):
    keys = _about(rows, states, topic, ("lesson", "outcome"), 10) or _about(rows, states, "", ("lesson", "outcome"), 10)
    for key in keys:
        d = rows[key]["data"]
        text = f"{d['statement']} Applies to: {d['applies_to']}" if rows[key]["type"] == "lesson" else f"{d['lesson']} (after {d['about']})"
        _line(answer, key, f"{text} ({key})")
    for item in shared:
        if item["type"] in ("lesson", "outcome"):
            answer["lines"].append(f"From {item['project']}: {item['data'].get('statement') or item['data'].get('lesson')} ({item['record']}, shared)")


def _changes(project, rows, states, topic, day, answer, shared):
    since = (day or project.ledger.today()-dt.timedelta(days=7)).isoformat()
    answer["day"] = since
    for change in views.timeline(project.ledger):
        if change["at"][:10] >= since and not change["undone"]:
            _line(answer, change["records"][0]["record"] if change["records"] else "", f"{change['at'][:10]}: {change['reason']} ({', '.join(r['record'] for r in change['records'])})")
    stale = [k for k, s in states.items() if s["state"] == "stale"]
    if stale:
        answer["lines"].append(f"Needs another look now: {', '.join(stale)}")


# Sharing between projects ----------------------------------------------------------

def shared_records(ledger):
    """Records that other projects in this file have shared. Nothing else of them is read out."""
    from .engine import Project
    from .store import Ledger
    out, mine = [], ledger.project()
    if ledger.path == ":memory:":
        return out
    for project in ledger.projects():
        if mine and project["id"] == mine["id"]:
            continue
        other = Ledger(ledger.path, project["slug"], ledger.clock)
        try:
            rows = other.rows()
            states = Project(other).states(rows)
            for row in rows.values():
                target = row["data"].get("record") if row["type"] == "share" and row["op"] != "retract" else None
                if target and rows[target]["op"] != "retract":
                    data = {k: v for k, v in rows[target]["data"].items() if k not in SILENT | {"text", "rows"}}
                    out.append(dict(project=project["name"], record=target, type=rows[target]["type"], title=title(rows[target]), data=data,
                                    state=states[target]["state"]))
        finally:
            other.close()
    return out


# Erasing ------------------------------------------------------------------------

GONE = "[erased]"


def erased(row):
    """Its content was removed for good, so only the place in the history is left."""
    return row["op"] == "retract" and GONE in row["data"].values() and len(row["data"]) == 1


def _own_texts(history):
    """Wording of a record that is long enough to recognize elsewhere."""
    found = set()
    for row in history:
        kinds = TYPES.get(row["type"], {}).get("fields", {})
        values = [title(row)]+[v for k, v in row["data"].items() if isinstance(v, str) and k not in ("subject", "attribute", "sha256") and kinds.get(k, "text").startswith("text")]
        found |= {" ".join(v.casefold().split()) for v in values if v and len(v.strip()) >= 8}
    return found-{GONE}


def _tells(text, record, own):
    """Does this text name the record or repeat its wording?"""
    flat = " ".join(str(text).casefold().split())
    return bool(re.match(r"[A-Z]{3}-\d", record) and re.search(rf"\b{re.escape(record)}\b", str(text))) or any(t in flat for t in own)


def _scrub(value, record, own):
    """Take what a step result says about a record out of it, line by line."""
    if isinstance(value, dict):
        about = value.get("basis") == record
        return {k: GONE if about and isinstance(v, str) and k not in ("basis", "verdict") else v if k in ("basis", "verdict") else _scrub(v, record, own) for k, v in value.items()}
    if isinstance(value, list):
        return [_scrub(v, record, own) for v in value]
    if isinstance(value, str) and _tells(value, record, own):
        lines = value.split("\n")
        left = [GONE if _tells(line, record, own) else line for line in lines]
        return "\n".join(left) if left != lines else GONE
    return value


def _clean_step(data, record, own):
    return dict(data, **{k: _scrub(data[k], record, own) for k in ("result", "problem") if k in data})


def erase_plan(ledger, record):
    """What erasing a record removes, and what it cannot reach. Every revision counts, also of withdrawn records."""
    from . import meaning  # pylint: disable=import-outside-toplevel
    rows, everything = ledger.rows(), ledger.history()
    history = [r for r in everything if r["record"] == record]
    require(history, f"No record {record!r} in this project")
    own = _own_texts(history)
    copies, named, steps = {}, {}, {}
    for row in everything:
        key = row["record"]
        if key == record:
            continue
        if any(i["from"] == record and i.get("to") for i in row.get("inputs", ())):
            copies[key] = True
        if row["type"] == "step" and _clean_step(row["data"], record, own) != row["data"]:
            steps[key] = True
        elif row["type"] != "step" and _tells(dumps(row["data"]), record, own):
            named[key] = True
    users = [k for k in graph.downstream(rows, record) if rows[k]["op"] != "retract"]
    later = [k for k in dict.fromkeys(d for s in steps for d in graph.downstream(rows, s)) if k not in steps and k != record]
    return dict(record=record, revisions=len(history), used_by=users, copies=list(copies), mentioned=list(named), steps=list(steps), later=later,
                code=sha(f"{record}:{everything[-1]['id']}")[:8],
                beyond=[f"The text that was sent to {place} for search by meaning" for place in meaning.sent_to(ledger.path, ledger.project()["id"], record)]+["Backups, exports and copies of this file", "Reports saved as files, such as those in .venturetrail/reports", "Watched items and digests in watch.db and the watch folder",
                        "The original file, if the record was imported", "Text that someone retyped or reworded in another record"])


def erase(ledger, record, code):
    """Remove every revision's content for good. The place in the history stays, so the rest still verifies."""
    plan = erase_plan(ledger, record)
    require(code == plan["code"], "The project changed after the preview. Look at it again.")
    require(not plan["copies"], f"{', '.join(plan['copies'])} took values from {record}. Erase them first, even if they were withdrawn.")
    db, project = ledger.db, ledger.project()["id"]
    from . import meaning  # pylint: disable=import-outside-toplevel
    meaning.forget(ledger.path, project, [record, *plan["steps"]])  # First: it can be made again, so a failure further on loses nothing.
    triggers = [r[0] for r in db.execute("SELECT sql FROM sqlite_master WHERE type='trigger'")]
    db.execute("PRAGMA secure_delete=ON")
    db.execute("BEGIN IMMEDIATE")
    try:
        # The block on changing history is lifted only inside this transaction and put back before it ends.
        for name in ("revisions_no_update", "changes_no_update"):
            db.execute(f"DROP TRIGGER {name}")
        key, blocked = secrets.token_hex(16), []
        type_ = db.execute("SELECT type FROM revisions WHERE project=? AND record=? LIMIT 1", (project, record)).fetchone()[0]
        head = next((f for f in ("title", "statement", "question", "hypothesis", "name", "participant", "subject", "lesson", "goal") if f in TYPES.get(type_, {}).get("fields", ())), "title")
        prev, own, cleaned = "", set(), {record}
        texts = _own_texts(ledger.history(record))
        frame = _step_left(ledger.rows(), record) if type_ == "step" else None
        for id_, name, kind, rev, change, op, body, at in db.execute("SELECT id, record, type, rev, change, op, body, recorded FROM revisions WHERE project=? "
                                                                     "ORDER BY id", (project,)).fetchall():
            row = json.loads(body)
            if name == record:
                if row["data"].get("sha256"):
                    blocked.append(row["data"]["sha256"])
                row, op = (dict(row, data=frame(row["data"]), inputs=[]), op) if frame else (dict(data={head: GONE}, computed={}, inputs=[]), "retract")
                own.add(change)
            else:
                if kind == "step" and _clean_step(row["data"], record, texts) != row["data"]:
                    row["data"] = _clean_step(row["data"], record, texts)
                    cleaned.add(name)
                for link in row.get("inputs", ()):
                    if link["from"] in cleaned:
                        link.update(was=GONE, print=sha(key+link["print"])[:16])
            text = dumps(row) if name in cleaned or any(i["from"] in cleaned for i in row.get("inputs", ())) else body
            digest = seal(project, name, kind, rev, change, op, text, at, prev)
            db.execute("UPDATE revisions SET op=?, body=?, prev=?, sha=? WHERE id=?", (op, text, prev, digest, id_))
            prev = digest
        for change in own:
            others = db.execute("SELECT COUNT(*) FROM revisions WHERE change=? AND record<>?", (change, record)).fetchone()[0]
            db.execute("UPDATE changes SET reason=?, request_sha=NULL WHERE id=?", (f"{GONE} {record}" if not others else f"{GONE}, with other records", change))
        for change, reason in db.execute("SELECT id, reason FROM changes WHERE project=?", (project,)).fetchall():
            if change not in own and any(t in " ".join(reason.casefold().split()) for t in texts):
                db.execute("UPDATE changes SET reason=? WHERE id=?", (GONE, change))
        note = json.dumps(dict(erased=record, key=key, files=[hmac.new(key.encode(), d.encode(), hashlib.sha256).hexdigest() for d in blocked]))
        db.execute("INSERT INTO changes(project, at, kind, reason, actor, request) VALUES(?,?,?,?,?,?)",
                   (project, ledger.clock().isoformat(), "erase", f"Erase {record}", "operator", note))
        for statement in triggers:
            if "no_update" in statement:
                db.execute(statement)
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise
    db.execute("VACUUM")
    return plan


def _step_left(rows, record):
    """What stays of an erased step: that it was tried, and what it cost. Otherwise erasing would allow a second try."""
    run = rows.get(rows[record]["data"].get("run"), {})
    plan = next((s for s in run.get("data", {}).get("steps", ()) if s["key"] == rows[record]["data"].get("key")), {})

    def left(data):
        kept = {k: data[k] for k in ("run", "key", "role", "attempt", "phase", "by", "usage") if k in data}
        if data.get("phase") == "done":
            kept["phase"] = "skipped" if plan.get("effect") else "failed"
        return dict(kept, title=GONE, **({"problem": GONE} if kept.get("phase") != "started" else {}))
    return left


def erased_file(ledger, digest):
    """Was a file with this content erased from the project before?"""
    for change in ledger.changes():
        if change["kind"] == "erase":
            note = json.loads(change["request"])
            if hmac.new(note["key"].encode(), digest.encode(), hashlib.sha256).hexdigest() in note["files"]:
                return note["erased"]
    return None


# Understanding what someone wants kept ---------------------------------------------------

def reading(text, kind, origin, since, applies_to, today):
    """Turn one typed line into a record type and its fields. Refuses rather than guesses a missing part."""
    text = " ".join(text.split())
    parts = [p.strip() for p in text.split("|")]
    if kind is None:
        kind = "fact" if len(parts) == 3 else "lesson" if applies_to else \
            "preference" if re.search(r"\b(?:prefers?|likes? to|always|never|please)\b", text, re.I) else None
        require(kind, "Say what this is with --kind: fact, lesson, preference, event, constraint or goal. A fact is written \"Subject | attribute | value\".")
    if kind == "fact":
        require(len(parts) == 3 and all(parts), "Write a fact as \"Subject | attribute | value\", such as \"Acme | plan | Pro\"")
        return kind, dict(subject=parts[0], attribute=parts[1], value=parts[2], since=since, origin=origin)
    if kind == "lesson":
        require(applies_to, "Say when this lesson matters with --applies-to")
        return kind, dict(statement=text, applies_to=applies_to, origin=origin, learned=today)
    if kind == "event":
        return kind, dict(title=text, observed=since or today, origin=origin)
    return kind, dict(preference=dict(statement=text, origin=origin), constraint=dict(statement=text, kind="other"),
                      goal=dict(statement=text, status="active"))[kind]
