"""Search by meaning, beside the word search. Optional: nothing here runs until a person names a provider.

The vectors live in a file of their own next to the database, never in the ledger. That file only saves time: it can
be deleted and is made again. Erasing a record removes its vectors too, because a vector tells something of its text.
"""
import array
import math
import operator
import os
import sqlite3
from pathlib import Path

from . import embed, evidence, memory, views
from .engine import title
from .model import TYPES
from .runners import Failed
from .values import require, sha

PART, PARTS = 1200, 40  # Characters in one part of a long text, and how many parts of one record are read.
FUSE = memory.FUSE
WEAK = .5  # Weight of a word match that found only some of the words, or a similar spelling.
LINKED = .3  # Weight of being linked to a strong hit.
PAST = .97  # The same nudge that the word search gives to an outdated record.
HERE = ("localhost", "127.0.0.1", "::1")

# Questions of the kind a company asks, on subjects that few projects record. A record that is no nearer to a question
# than records are to these is not an answer. The level is worked out from them for each model and set of records.
PROBES = ("office lease renewal", "company car policy", "import duties on furniture", "press release template", "customer loyalty card", "fire drill schedule", "cleaning contract for the building",
          "business card design", "visa rules for staff abroad", "recycling of old computers", "first aid course", "elevator repair", "stationery supplier discount", "company choir rehearsal",
          "museum opening hours", "history of the steam engine")


# Where texts go ------------------------------------------------------------------

def stays_here(choice):
    """Does the text stay on this computer with this provider?"""
    where = embed.goes_to(choice)
    return choice[0] in embed.LOCAL or where in HERE or where == "Ollama on this computer"


def parts(row):
    """The texts of a record that get a vector. Credentials are taken out and contact details left out."""
    head, fields = title(row), {} if row["type"] == "stage" else TYPES[row["type"]]["fields"]
    data = {k: v for k, v in row["data"].items() if k not in ("handles", "ref") and v != head and "|" not in fields.get(k, "")}  # A choice such as "belief" is a code, not a text.
    body = views.words_of(dict(row, data=data))
    flat = evidence.redact(" ".join((head+(". "+body if body.strip() else "")).split()))
    out = []
    while flat and len(out) < PARTS:
        cut = len(flat) if len(flat) <= PART else max(flat.rfind(". ", PART//2, PART)+1, 0) or max(flat.rfind(" ", PART//2, PART), 0) or PART
        out.append(flat[:cut].strip())
        flat = flat[cut:].strip()
    return out


def searchable(rows):
    """Records of this project that are in use. Steps, shares and relations hold no knowledge of their own."""
    return {k: r for k, r in rows.items() if r["op"] != "retract" and r["type"] not in ("run", "step", "halt", "share", "approval", "relation")}


# The file with vectors -------------------------------------------------------------

def beside(path):
    """Where the vectors of a database are kept. The name starts like the database, so the same ignore rule covers both."""
    return Path(str(path)+".vectors")


class Kept:
    """Vectors of one project under one model."""

    def __init__(self, ledger, choice):
        self.project, self.model = (ledger.project() or dict(id=""))["id"], ":".join(choice)
        self.away = "" if stays_here(choice) else embed.goes_to(choice)
        self.path = None if ledger.path == ":memory:" else beside(ledger.path)
        self.db = _open(self.path)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.db.close()

    def load(self):
        return {k: array.array("f", v) for k, v in self.db.execute("SELECT key, vector FROM vectors WHERE project IN (?, '') AND model=?", (self.project, self.model))}

    def save(self, items, vectors):
        """`items` are (record, revision, key). An empty record marks a text of ours, not of the project."""
        with self.db:
            self.db.executemany("INSERT OR IGNORE INTO vectors VALUES(?,?,?,?,?,?,?)", [
                (self.project if record else "", record, revision, self.model, key, self.away if record else "", array.array("f", vectors[key]).tobytes())
                for record, revision, key in items if key in vectors])

    def floor(self, digest, work_out):
        """The level that unrelated questions reach, worked out once for the same set of records."""
        found = self.db.execute("SELECT level FROM floors WHERE project=? AND model=? AND digest=?", (self.project, self.model, digest)).fetchone()
        if found:
            return found[0]
        level = work_out()
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO floors VALUES(?,?,?,?)", (self.project, self.model, digest, level))
        return level


def _open(path):
    if path and not path.exists():
        os.close(os.open(path, os.O_CREAT | os.O_WRONLY, 0o600))
    db = sqlite3.connect(str(path) if path else ":memory:", timeout=5)
    try:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("CREATE TABLE IF NOT EXISTS vectors(project TEXT, record TEXT, revision INTEGER, model TEXT, key TEXT, away TEXT, vector BLOB, "
                   "PRIMARY KEY(project, record, revision, model, key))")
        db.execute("CREATE TABLE IF NOT EXISTS floors(project TEXT, model TEXT, digest TEXT, level REAL, PRIMARY KEY(project, model))")
    except sqlite3.DatabaseError as error:
        db.close()
        raise ValueError(f"{path} cannot be used ({error}). It only holds copies: delete it and it is made again.") from None
    return db


def forget(path, project, records):
    """Remove the vectors of some records, or of all when `records` is None. Returns how many went."""
    file = beside(path)
    if str(path) == ":memory:" or not file.exists():
        return 0
    db = sqlite3.connect(str(file), timeout=5)
    try:
        db.execute("PRAGMA secure_delete=ON")
        with db:
            if records is None:
                gone = db.execute("DELETE FROM vectors WHERE project=?", (project,)).rowcount
            else:
                gone = sum(db.execute("DELETE FROM vectors WHERE project=? AND record=?", (project, r)).rowcount for r in records)
            db.execute("DELETE FROM floors WHERE project=?", (project,))
        db.execute("VACUUM")
        return gone
    except sqlite3.OperationalError as error:
        if "locked" in str(error) or "busy" in str(error):
            raise ValueError(f"{file} is in use by another search. Nothing was erased. Try again in a moment.") from None
        db.close()
        file.unlink()  # Unreadable, and only a copy. Leaving it could leave the vectors in it.
        return 0
    except sqlite3.DatabaseError:
        db.close()
        file.unlink()
        return 0
    finally:
        db.close()


def sent_to(path, project, record):
    """Places outside this computer that got the text of a record, as far as the file with vectors shows."""
    file = beside(path)
    if str(path) == ":memory:" or not file.exists():
        return []
    db = sqlite3.connect(str(file), timeout=5)
    try:
        return [r[0] for r in db.execute("SELECT DISTINCT away FROM vectors WHERE project=? AND record=? AND away<>'' ORDER BY away", (project, record))]
    except sqlite3.DatabaseError:
        return []
    finally:
        db.close()


def kept(path, project):
    """How many vectors the file holds, by model, and where the texts went."""
    file = beside(path)
    if str(path) == ":memory:" or not file.exists():
        return []
    db = _open(file)
    try:
        return [dict(zip(("model", "away", "records", "vectors"), r)) for r in
                db.execute("SELECT model, away, COUNT(DISTINCT record), COUNT(*) FROM vectors WHERE project=? GROUP BY model, away ORDER BY model", (project,))]
    finally:
        db.close()


# Vectors of the records ----------------------------------------------------------------

def _wanted(rows, choice):
    return {k: [(embed.key_of(choice, t), t) for t in parts(r)] for k, r in searchable(rows).items()}


def pending(ledger, rows, choice):
    """What still has to be turned into vectors: number of records and of characters."""
    with Kept(ledger, choice) as store:
        known = store.load()
    new = {k: [t for key, t in items if key not in known] for k, items in _wanted(rows, choice).items()}
    return dict(records=sum(bool(v) for v in new.values()), characters=sum(len(t) for v in new.values() for t in v), known=bool(known), to=embed.goes_to(choice), here=stays_here(choice))


def index(ledger, rows, choice, ask=None):
    """Vectors of every record in use, with the level of unrelated questions. Only new or changed texts are worked out."""
    wanted = _wanted(rows, choice)
    with Kept(ledger, choice) as store:
        gone = [k for k, r in rows.items() if memory.erased(r)]
        with store.db:  # Also covers a record that was erased by a version without this file.
            store.db.executemany("DELETE FROM vectors WHERE project=? AND record=?", [(store.project, k) for k in gone])
        known = store.load()
        had = set(known)
        texts = [t for items in wanted.values() for _, t in items]
        try:
            _ask(PROBES, choice, known, ask)
            _ask(texts, choice, known, ask)
        finally:  # A provider that stops halfway does not cost the part it did answer.
            fresh = [(k, rows[k]["id"], key) for k, items in wanted.items() for key, _ in items if key not in had]
            store.save([("", 0, embed.key_of(choice, t)) for t in PROBES]+fresh, known)
        found = {k: [known[key] for key, _ in items] for k, items in wanted.items()}
        digest = sha("".join(sorted(key for items in wanted.values() for key, _ in items)))
        level = store.floor(digest, lambda: _level([known[embed.key_of(choice, t)] for t in PROBES], found))
    return dict(vectors=found, floor=level, choice=choice)


def _ask(texts, choice, known, ask):
    try:
        return embed.vectors(list(texts), choice, known, ask)
    except Failed as error:
        raise ValueError(f"No vectors from {choice[0]}: {error}") from None


def near(one, other):
    return sum(map(operator.mul, one, other))


def closeness(vector, own):
    """The best match of a question among the parts of one record."""
    return max((near(vector, v) for v in own), default=-1.0)


def _level(probes, found):
    """Three of four unrelated questions stay below this. One or two may touch a subject the project does have."""
    best = sorted(max((closeness(p, own) for own in found.values()), default=1.0) for p in probes)
    return best[math.ceil(len(best)*.75)-1]


# Finding ------------------------------------------------------------------------------

def find(ledger, rows, states, query, choice, limit=10, day=None, types=None, links=False, ask=None):
    """The word search and nearness in meaning, joined by rank. Says of each hit which of them found it.

    Scores of the two cannot be compared, ranks can. A record that is only near in meaning counts when it is nearer
    than unrelated questions come, so a question without an answer still gets none. `links` also lifts records linked to
    the best hits. It is off because it did not help in evaluation/memory.py.
    """
    by_words = memory.find(rows, states, query, 50, types, day)
    built = index(ledger, rows, choice, ask)
    asked = _ask([query], choice, {}, ask)[0]  # The question itself is not kept.
    level = {k: closeness(asked, own) for k, own in built["vectors"].items() if not types or rows[k]["type"] in types or k in types}
    by_meaning = sorted((k for k in level if level[k] > built["floor"]), key=lambda k: (-level[k], k))[:50]
    score, how = {}, {}
    for rank, hit in enumerate(by_words):
        sure = {"words", "name"} & set(hit["matched"])
        score[hit["record"]] = (1 if sure else WEAK)/(FUSE+rank+1)
        how[hit["record"]] = list(hit["matched"])
    for rank, key in enumerate(by_meaning):
        score[key] = score.get(key, 0)+1/(FUSE+rank+1)
        how.setdefault(key, []).append("meaning")
    if links:
        _lift(rows, states, day, score, how)
    past = {v["record"] for line in memory.fact_lines(rows, states, day) for v in line["values"] if v["phase"] == "past"}
    for key in score:
        score[key] *= PAST if states[key]["state"] != "current" or key in past else 1
    ranked = varied(rows, sorted(score, key=lambda k: (-score[k], k)))[:limit]
    found = memory.described(rows, states, ranked, how, day, query)
    return [dict(h, nearness=round(level[h["record"]], 3) if h["record"] in level else None) for h in found]


def _lift(rows, states, day, score, how):
    """Raise hits that are linked to one of the three best. Never adds a record that nothing else found."""
    from .insight import edges  # pylint: disable=import-outside-toplevel
    top = sorted(score, key=lambda k: (-score[k], k))[:3]
    linked = {}
    for edge in edges(rows, states, day):
        for one, other in ((edge["one"], edge["other"]), (edge["other"], edge["one"])):
            if one in top and other in score:
                linked[other] = min(linked.get(other, 9), top.index(one))
    for key, rank in linked.items():
        score[key] += LINKED/(FUSE+rank+1)
        how[key].append("linked")


def varied(rows, ranked):
    """Move a repeat of a better hit behind the rest. Two records that differ in a number, a date or a "not" are no repeats."""
    from .insight import repeats  # pylint: disable=import-outside-toplevel
    first, later = [], []
    for key in ranked:
        (later if len(first) < 20 and any(repeats(rows, k, key) for k in first) else first).append(key)
    return first+later
