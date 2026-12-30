"""Steps that VentureTrail works out itself. No model, so the same records always give the same result."""
import re

from . import memory, release, reports, views
from .values import date


def compute(project, what, goal):
    """The result of one automatic step and the records it rests on."""
    rows, day = project.rows(), project.ledger.today()
    states = project.states(rows)
    return WORK[what](project, rows, states, day, goal)


def _recall(project, rows, states, day, goal):
    from .runs import OWN  # pylint: disable=import-outside-toplevel
    kept = {k: r for k, r in rows.items() if r["type"] not in OWN}
    hits = [h for h in memory.find(kept, states, goal, 10, day=day) if states[h["record"]]["state"] != "retracted"] if kept else []
    good = [h for h in hits if states[h["record"]]["state"] == "current"]
    old = [f"{h['record']}: {'; '.join(r['text'] for r in states[h['record']]['reasons'])}" for h in hits if h not in good]
    return dict(summary=f"{len(good)} records match this goal" if good else "Nothing recorded matches this goal, so the work starts without evidence",
                findings=[dict(text=h["title"]+(f" [{h['label']}]" if h["label"] else ""), basis=h["record"]) for h in good], needs_review=old), [h["record"] for h in good]


def _today(project, rows, states, day, goal):
    items = views.today(rows, states, day)
    return dict(summary=f"{len(items)} things need attention", items=[f"{i['title']} ({i['record']}): {i['why']}. {i['action']}" for i in items]), []


def _ready(project, rows, states, day, goal):
    found = release.readiness(rows, states, day)
    return dict(summary="All release checks pass" if found["ready"] else "Not ready to release",
                checks=[f"{'PASS' if c['ok'] else 'MISS'} {c['check']}: {c['detail']}" for c in found["checks"]], note=found["note"]), []


def _weekly(project, rows, states, day, goal):
    text = reports.weekly(project.ledger, rows, states, day, date(views.later(day, -7)))
    return dict(summary=re.search(r"# (.+)", text)[1], report=text), []


def _conflicts(project, rows, states, day, goal):
    found = memory.conflicts(rows, states, day)
    lines = [f"{c['subject']} · {c['attribute']}: "+" or ".join(f"{v['value']} ({v['record']})" for v in c["values"]) for c in found]
    lines += [f"{k}: the evidence disagrees" for k in views.live(rows, "claim") if views.standing(rows, states, k)["verdict"] in ("contested", "contradicted")]
    return dict(summary=f"{len(lines)} disagreements in the records", disagreements=lines), []


WORK = dict(recall=_recall, today=_today, ready=_ready, weekly=_weekly, conflicts=_conflicts)
