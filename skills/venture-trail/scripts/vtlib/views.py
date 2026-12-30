"""Read-only questions about a project. Nothing here writes."""
import re
import sqlite3

from .engine import title
from .values import require

NOT_CUSTOMERS = "AI-generated or simulated material is not evidence from customers."


def live(rows, type_=None):
    return {k: r for k, r in rows.items() if r["op"] != "retract" and type_ in (None, r["type"])}


# Claims -------------------------------------------------------------------------

def simulated(row):
    data = row["data"]
    return data.get("kind") == "ai_generated" or data.get("basis") == "simulated" or data.get("quality") == "synthetic"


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
            ignored.append(dict(record=origin, why=NOT_CUSTOMERS))
        else:
            sides[role].append(dict(record=origin, title=title(source), quality=source["data"].get("quality", "reported"),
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
        parts += [" ".join(r["values"].values()) for r in data["rows"]]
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
