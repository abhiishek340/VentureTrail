"""What the browser can ask for around watched sources, outside services and the care of memory. Same shape as api.py."""
from pathlib import Path

from . import connect, fetchers, insight, runs, watch
from .engine import title
from .values import require

ITEM = ("n", "title", "url", "score", "reasons", "source", "published", "found", "record", "text")


# Watching ------------------------------------------------------------------------------

def watching(project, query):
    """Watched sources, the newest items worth a look and which records they may touch. Contacts nothing."""
    with watch.Box(project.ledger) as box:
        now, sources, made = box.now(), box.sources(), box.runs()
        items = sorted((i for i in box.items() if not i.get("same_as") and i["score"] >= watch.SHOWN), key=lambda i: (i["found"], i["score"]), reverse=True)[:40]
        touched = watch.suggest(project, items, sources)
        return dict(focus=box.focus(), kinds=fetchers.PLACES, last=list(made.values())[-1]["at"] if made else None,
                    sources=[dict({k: s.get(k) for k in ("id", "kind", "name", "target", "every", "paused", "focus")}, due=watch.is_due(s, now), last=s["state"].get("last_ok"), error=s["state"].get("error"))
                             for s in sources.values()],
                    items=[dict({k: i.get(k) for k in ITEM}, text=(i.get("text") or "")[:400]) for i in items], touches={i["n"]: i["records"] for i in touched["items"]}, decisions=touched["decisions"])


def watch_(project, body):
    """One action on watched sources. `add`, `run` and `keep` read public addresses, and only when a person asks."""
    what = body["what"]
    with watch.Box(project.ledger, writes=True) as box:
        if what == "add":
            key, newest, note = watch.add(box, fetchers.Web(20, 60), body["kind"], body["target"], focus=body.get("focus") or None, every=body.get("every") or "day")
            return dict(id=key, newest=[i["title"] for i in newest], note=note)
        if what == "run":
            made = watch.run(box, fetchers.Web(60, 120), everything=body.get("all") is True)
            files = [str(p) for p in watch.write_digests(box, project)]
            failed = [f"{k}: {r['note']}" for k, r in (made["sources"] if made else {}).items() if r["status"] != "ok"]
            return dict(read=len(made["sources"])-len(failed) if made else 0, new=len(box.items("run=?", made["n"])) if made else 0, failed=failed, files=files)
        if what == "keep":
            side, record = body.get("side"), body.get("record")
            require(side in (None, "", "supports", "contradicts") and bool(side) == bool(record), "Say which record it speaks for or against")
            return watch.promote(box, project, fetchers.Web(20, 60), body["item"], [record] if side == "supports" else [], [record] if side == "contradicts" else [])
        if what == "focus":
            box.set_focus((body.get("text") or "").strip())
        elif what == "remove":
            watch.remove(box, body["id"])
        else:
            require(what in ("pause", "resume"), "No such action")
            watch.pause(box, body["id"], what == "pause")
    return {}


# Outside services -----------------------------------------------------------------------

def services(project, query):
    """Connections to other programs and what could be added. Reads settings, contacts nothing."""
    folder = Path(project.ledger.path).resolve().parent if project.ledger.path != ":memory:" else None
    return dict(connected=connect.health(folder) if folder else [],
                presets=[dict(id=k, title=p["title"], about=p["about"], needs=connect.names_of(p), proof=p["proof"]) for k, p in connect.presets().items()])


# Care of memory --------------------------------------------------------------------------

def care(project, query):
    """What in memory needs a person's eye. Everything is a suggestion."""
    rows = project.rows()
    states, day = project.states(rows), project.ledger.today()
    found = insight.upkeep(rows, states, day)
    named = {k: title(r) for k, r in rows.items() if r["op"] != "retract"}
    return dict(ties=[dict(s, names=[named[s["one"]], named[s["other"]]]) for s in insight.suggestions(rows, states, limit=8)],
                clashes=[dict(records=c["records"], why=c["why"], names=[named[k] for k in c["records"]]) for c in found["contradictions"][:8]],
                repeats=[dict(records=d["records"], names=[named[k] for k in d["records"]]) for d in found["duplicates"][:8]], expired=found["expired"][:8])


def tie(project, body):
    """Accept or refuse a suggested connection, or say that two statements do not clash."""
    if body["accept"] is True:
        return dict(record=insight.link(project, body["one"], body["other"], body["how"], request=body.get("request")).record)
    return dict(record=insight.refuse(project, body["one"], body["other"], body.get("clash") is True, request=body.get("request")).record)


def council_of(project, run, rows):
    """What a council came to, when a run is one."""
    if rows[run]["data"]["workflow"] != runs.COUNCIL:
        return None
    from . import council  # pylint: disable=import-outside-toplevel
    found = council.outcome(project, run, rows)
    said = found["summary"] or {}
    return dict(seats=found["seats"], summary=said.get("summary"), next=said.get("next_action"), unknowns=said.get("unknowns") or [], unanswered=found["unanswered"],
                **{k: said.get(k) or [] for k in ("agreement", "disagreements", "minority")})


READS = dict(watching=watching, services=services, care=care)
WRITES = dict(watch=watch_, tie=tie)
