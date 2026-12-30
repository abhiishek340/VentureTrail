"""Read-only questions about a project. Nothing here writes."""
import datetime as dt
import re
import sqlite3

from .engine import in_force, title
from .receipts import current_runs, same_revision
from .values import require

NOT_CUSTOMERS = "AI-generated or simulated material is not evidence from customers."
NOT_EVIDENCE = "An inference or prediction is not evidence."


def live(rows, type_=None):
    return {k: r for k, r in rows.items() if r["op"] != "retract" and type_ in (None, r["type"])}


# Claims -------------------------------------------------------------------------

def simulated(row):
    data = row["data"]  # What a step of a run says is work, not evidence.
    return row["type"] in ("run", "step") or data.get("origin") in ("inferred", "predicted") or data.get("kind") == "ai_generated" or data.get("basis") == "simulated" or data.get("quality") == "synthetic"


def quality(row):
    return row["data"].get("quality") or row["data"].get("basis") or "reported"


def standing(rows, states, key):
    """How well a claim or assumption is supported right now, with both sides listed."""
    sides = dict(supports=[], contradicts=[])
    ignored = []
    for origin, role in dict.fromkeys((i["from"], i.get("role")) for i in rows[key]["inputs"]):
        if role not in sides:
            continue
        source = rows[origin]
        if states[origin]["state"] != "current":
            ignored.append(dict(record=origin, why="; ".join(r["text"] for r in states[origin]["reasons"]) or "Withdrawn"))
        elif simulated(source):
            ignored.append(dict(record=origin, why=NOT_EVIDENCE if source["data"].get("origin") else NOT_CUSTOMERS))
        else:
            sides[role].append(dict(record=origin, title=title(source), quality=quality(source),
                                    observed=source["data"].get("observed")))
    if sides["supports"] and sides["contradicts"]:
        verdict = "contested"
    elif sides["contradicts"]:
        verdict = "contradicted"
    elif sides["supports"]:
        verdict = "supported" if any(s["quality"] == "firsthand" for s in sides["supports"]) else "reported"
    else:
        verdict = "unsupported"
    return dict(sides, verdict=verdict, ignored=ignored)


def trace(rows, states, key):
    """The evidence under a record, as an indented tree with contrary evidence marked."""
    require(key in rows, f"No record {key!r} in this project")
    lines, seen = [], set()

    def walk(k, depth, role):
        row = rows[k]
        mark = {"contradicts": "against", "supports": "for"}.get(role, "from")
        lines.append(dict(depth=depth, record=k, role=mark if depth else "", title=title(row), state=states[k]["state"],
                          cites=[dict(ref=s["ref"], date=s["date"]) for s in row["data"].get("sources", ())]
                          if row["type"] == "stage" else
                          [dict(ref=row["data"]["ref"], date=row["data"]["observed"])] if row["data"].get("ref") else [],
                          repeated=k in seen))
        if k in seen:
            return
        seen.add(k)
        for origin, r in dict.fromkeys((i["from"], i.get("role")) for i in row.get("inputs", ())):
            walk(origin, depth+1, r)
    walk(key, 0, "")
    return lines


# Search -------------------------------------------------------------------------

def words_of(row):
    data = row["data"]
    parts = [str(v) for k, v in data.items() if isinstance(v, str) and k not in ("sha256", "file")]
    parts += [" ".join(v) for v in data.values() if isinstance(v, list) and v and isinstance(v[0], str)]
    if row["type"] == "dataset":
        parts += [" ".join(map(str, r["values"].values())) for r in data["rows"]]
    parts += [f"{s['ref']} {s['supports']}" for s in data.get("sources", ())]
    return "\n".join(parts)


def search(rows, states, query, limit=20):
    """Full-text search over the given rows. Pass rows from a past date to search as of then."""
    terms = re.findall(r"\w+", query)
    require(terms, "Type at least one word to search for")
    docs = [(k, title(r), words_of(r)) for k, r in live(rows).items()]
    try:
        hits = _indexed(docs, terms, limit)
    except sqlite3.OperationalError:  # SQLite built without full-text search.
        hits = _plain(docs, terms, limit)
    return [dict(record=k, title=t, type=rows[k]["type"], state=states[k]["state"], snippet=s,
                 observed=rows[k]["data"].get("observed")) for k, t, s in hits]


def _indexed(docs, terms, limit):
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE VIRTUAL TABLE docs USING fts5(record UNINDEXED, title, body, tokenize='porter unicode61')")
        db.executemany("INSERT INTO docs VALUES(?,?,?)", docs)
        wanted = " ".join(f'"{t}"' for t in terms[:-1])+f' "{terms[-1]}"*'
        return db.execute("SELECT record, title, snippet(docs, -1, '', '', '…', 16) FROM docs WHERE docs MATCH ? "
                          "ORDER BY bm25(docs, 0, 4, 1), record LIMIT ?", (wanted, limit)).fetchall()
    finally:
        db.close()


def _plain(docs, terms, limit):
    found = []
    for key, name, body in docs:
        text = f"{name}\n{body}"
        spots = [text.casefold().find(t.casefold()) for t in terms]
        if min(spots) >= 0:
            start = max(0, min(spots)-40)
            found.append((key, name, " ".join(text[start:start+120].split())))
    return found[:limit]


# Discovery ----------------------------------------------------------------------

def interviews(rows, states):
    """Count people, not mentions. Simulated conversations are listed and left out of every count."""
    from .memory import names
    kept, left_out, themes, known = {}, [], {}, names(rows)
    for key, row in live(rows, "interview").items():
        if simulated(row):
            left_out.append(dict(record=key, why=NOT_CUSTOMERS))
        elif states[key]["state"] != "current":
            left_out.append(dict(record=key, why=states[key]["reasons"][0]["text"]))
        else:
            kept[key] = row["data"]
            for tag in row["data"].get("tags") or ():
                themes.setdefault(tag.strip().casefold(), {}).setdefault(person(row, known), []).append(key)
    people = {person(rows[k], known) for k in kept}
    table = [dict(theme=t, people=len(who), of=len(people), records=sorted(k for ks in who.values() for k in ks))
             for t, who in themes.items()]
    segments = {}
    for key, data in kept.items():
        segments.setdefault(data["segment"], set()).add(person(rows[key], known))
    return dict(people=len(people), conversations=len(kept), themes=sorted(table, key=lambda t: (-t["people"], t["theme"])),
                segments={k: len(v) for k, v in sorted(segments.items())}, left_out=left_out,
                quotes=[dict(record=k, participant=d["participant"], quote=d["quote"]) for k, d in kept.items() if d.get("quote")],
                past_behavior=[dict(record=k, participant=d["participant"], text=d["past_behavior"]) for k, d in kept.items()])


def person(row, known=None):
    """Who took part. Two names that a person marked as the same count once."""
    name = row["data"]["participant"].strip().casefold()
    hits = (known or {}).get(" ".join(re.findall(r"\w+", name)), ())
    return next(iter(hits)) if len(hits) == 1 else name


def assumptions(rows, states):
    """Riskiest first: high impact, little known. Settled ones come last."""
    table = []
    for key, row in live(rows, "assumption").items():
        d = row["data"]
        table.append(dict(record=key, statement=d["statement"], priority=row["computed"]["priority"], status=d["status"],
                          test=d.get("test"), standing=standing(rows, states, key)["verdict"], state=states[key]["state"]))
    return sorted(table, key=lambda a: (a["status"] in ("held", "failed"), -a["priority"], a["record"]))


def competitors(rows, states):
    table = [dict(record=k, state=states[k]["state"], **{f: r["data"].get(f) for f in (
        "name", "kind", "offer", "price", "currency", "period", "strength", "weakness", "observed", "ref")})
        for k, r in live(rows, "competitor").items()]
    notes = []
    if table and not any(c["kind"] == "do_nothing" for c in table):
        notes.append("Doing nothing is missing. It is usually the strongest alternative.")
    units = {(c["currency"], c["period"]) for c in table if c["price"] is not None}
    if len(units) > 1:
        notes.append("Prices use different currencies or periods and cannot be compared directly.")
    return dict(competitors=table, notes=notes)


def experiments(rows, states, today):
    """Every planned test with its measurements, including the experiment stage."""
    table = []
    plans = live(rows, "experiment")
    if "experiment" in live(rows):
        plans = dict(plans, experiment=rows["experiment"])
    for key, row in plans.items():
        d = row["data"]
        found = [k for k, r in live(rows, "measurement").items() if r["data"]["experiment"] == key]
        if key == "experiment" and "result" in live(rows):
            found.append("result")
        results = [dict(record=k, value=rows[k]["data"]["value"], sample=rows[k]["data"]["sample"],
                        observed=rows[k]["data"]["observed"], state=states[k]["state"],
                        verdict=rows[k]["computed"]["verdict"], timing=rows[k]["computed"].get("timing", "unknown"))
                   for k in found]
        table.append(dict(record=key, hypothesis=d["hypothesis"], metric=d["metric"], state=states[key]["state"],
                          rule=f"{d['direction']} {d['threshold']} with at least {d['min_sample']} by {d['deadline']}",
                          deadline=d["deadline"], registered=row["computed"].get("registered"), results=results,
                          overdue=not results and d["deadline"] < today.isoformat()))
    return table


# What needs attention -------------------------------------------------------------

JUDGEMENTS = {"decide", "decision"}


def today(rows, states, day):
    """What needs a person now, most urgent first. Each item says why and what to do."""
    items, iso = [], day.isoformat()

    def item(rank, key, why, action, due=None):
        items.append(dict(rank=rank, record=key, title=title(rows[key]), why=why, action=action, due=due))
    for key, row in live(rows).items():
        d, state = row["data"], states[key]
        if row["type"] in ("run", "step"):  # `run show` offers outdated steps again.
            continue
        kind = key if row["type"] == "stage" else row["type"]
        if state["state"] == "stale":
            first = [r for r in state["reasons"] if r["kind"] != "upstream"]
            if kind in JUDGEMENTS:
                item(1, key, "; ".join(r["text"] for r in first or state["reasons"]),
                     "Decide again with the corrected evidence")
            elif first:
                item(2, key, "; ".join(r["text"] for r in first), "Review this record")
        elif kind in JUDGEMENTS and d["revisit"] <= iso and not reviewed(rows, key):
            item(3, key, f"Review was due on {d['revisit']}", "Record what happened", d["revisit"])
        elif kind == "task" and d["status"] in ("open", "doing") and d.get("due") and d["due"] <= iso:
            item(5, key, f"Due {d['due']}", f"{d['owner']}: finish, move or drop it", d["due"])
        elif kind == "claim" and standing(rows, states, key)["verdict"] in ("contested", "contradicted"):
            item(4, key, "Evidence disagrees with this claim", "Weigh both sides")
        elif kind == "source" and d.get("expires") and d["expires"] <= later(day, 14):
            item(6, key, f"Expires on {d['expires']}", "Check it again", d["expires"])
        elif kind == "assumption" and d["status"] == "failed" and not used(rows, key):
            item(4, key, "A failed assumption is not linked to any decision", "Link it or explain why it does not matter")
    checked = "verify" in live(rows) and states["verify"]["state"] == "current" and rows["verify"]["computed"]["clean"]
    newest = max(live(rows, "receipt").values(), key=lambda r: r["id"], default=None)
    revisions = ([("verify", rows["verify"]["data"]["revision"])] if checked else [])+([(newest["record"], newest["data"]["revision"])] if newest else [])
    for key, revision in revisions[:1] if len(revisions) > 1 and same_revision(revisions[0][1], revisions[1][1]) else revisions:
        failing = [r for r in current_runs(rows, revision) if not r["ok"]]
        if failing:
            item(1, key, "; ".join(f"{r['suite']}: {r['why']}" for r in failing), "Fix it, or settle which report counts")
    for key, row in live(rows, "goal").items():
        if row["data"]["status"] == "active" and row["data"].get("due") and row["data"]["due"] < iso:
            item(4, key, f"The goal was due on {row['data']['due']}", "Record the result, or set a new date", row["data"]["due"])
    for test in experiments(rows, states, day):
        if test["overdue"]:
            item(3, test["record"], f"The test ended on {test['deadline']} with no result", "Record the result, or stop it",
                 test["deadline"])
    from .memory import conflicts  # pylint: disable=import-outside-toplevel
    for clash in conflicts(rows, states, day):
        item(4, clash["values"][0]["record"], f"These cannot both hold: {clash['text']}", "Correct one, or say since when it holds")
    return sorted(items, key=lambda i: (i["rank"], i["due"] or "", i["record"]))


def later(day, days):
    return (day+dt.timedelta(days=days)).isoformat()


def reviewed(rows, key):
    """Has an outcome or review been recorded since the review date of a decision?"""
    due = rows[key]["data"]["revisit"]
    if key == "decide" and "review" in live(rows) and rows["review"]["recorded"][:10] >= due:
        return True
    return any(r["data"]["about"] == key and r["data"]["observed"] >= due for r in live(rows, "outcome").values())


def used(rows, key):
    return any(i["from"] == key for r in live(rows).values() for i in r["inputs"])


def timeline(ledger):
    """Every change in order, with the records it touched."""
    touched = {}
    for r in ledger.history():
        touched.setdefault(r["change"], []).append(dict(record=r["record"], rev=r["rev"], op=r["op"]))
    changes = ledger.changes()
    standing = in_force(changes)
    return [dict({k: c[k] for k in ("id", "at", "kind", "reason", "actor", "undoes")}, records=touched.get(c["id"], []),
                 undone=c["id"] not in standing) for c in changes]
