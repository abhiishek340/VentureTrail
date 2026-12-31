"""What the browser can ask for. Each function takes a project and plain JSON."""
import datetime as dt
from pathlib import PurePath

from . import api_live, api_tools, api_work, evidence, graph, insight, memory, model, portable, release, reports, runs, stages, views
from .engine import differences, links_of, title
from .values import date, require


def state(project, query):
    """Everything the main views need, from one snapshot."""
    ledger = project.ledger
    projects = ledger.projects()
    if not projects:
        return dict(projects=[], project=None, paths=stages.PATHS)
    if not ledger.wanted:
        ledger.wanted = projects[-1]["slug"]
    selected = ledger.project()
    rows, day = ledger.rows(), ledger.today()
    states = project.states(rows)
    where, advice = stages.suggest(selected["path"], rows, states)
    current = stages.status(rows, states)
    return dict(
        projects=projects, project=selected, paths=stages.PATHS, day=day.isoformat(),
        today=views.today(rows, states, day), waiting=runs.attention(project, rows, states), next=dict(record=where, advice=advice, stage=where in stages.STEPS),
        stages=[dict(stage=k, state=v, detail=headline(rows[k]) if k in rows else "", needs=stages.STEPS[k]["parents"]) for k, v in current.items()],
        records=[dict(record=k, type=r["type"], title=title(r), state=states[k]["state"], detail=headline(r),
                      reasons=[c["text"] for c in states[k]["reasons"]], observed=r["data"].get("observed"),
                      rev=r["rev"]) for k, r in rows.items()],
        claims={k: views.standing(rows, states, k)["verdict"] for k in views.live(rows, "claim")},
        assumptions=views.assumptions(rows, states), interviews=views.interviews(rows, states),
        competitors=views.competitors(rows, states), experiments=views.experiments(rows, states, day),
        reviews=due(rows, states), timeline=views.timeline(ledger)[::-1], readiness=release.readiness(rows, states, day))


def headline(row):
    """The one line that matters most about a record."""
    if memory.erased(row):
        return "Erased"
    d, c = row["data"], row["computed"]
    if row["record"] == "result" or row["type"] == "measurement":
        return f"{d['value']} from {d['sample']} observations: {c['verdict']}"
    if row["type"] == "dataset":
        return f"{c['counted']} rows counted"+(f", {c['excluded']} left out" if c["excluded"] else "")
    if row["type"] == "calculation":
        return f"{c['value']}" if "value" in c else d["formula"].replace("_", " ")
    if row["record"] == "finance":
        months = c["base"]["months_to_zero"]
        return f"{months} months at constant flows" if months is not None else "Cash is not falling"
    for name in ("verdict", "draft", "scope", "finding", "pain", "offer", "statement", "status", "actual", "headline", "segment",
                 "hypothesis", "past_behavior", "ref"):
        if isinstance(d.get(name), str):
            return d[name]
    return ""


def due(rows, states):
    """Decisions with a review date, soonest first."""
    found = [dict(record=k, title=title(r), verdict=r["data"]["verdict"], owner=r["data"]["owner"], due=r["data"]["revisit"],
                  state=states[k]["state"], done=views.reviewed(rows, k))
             for k, r in views.live(rows).items() if k == "decide" or r["type"] == "decision"]
    return sorted(found, key=lambda r: (r["done"], r["due"]))


def record(project, query):
    rows = project.rows()
    states = project.states(rows)
    key = query["id"]
    row = project.get(key, rows)
    revisions = project.ledger.history(key)
    changes = {c["id"]: c for c in project.ledger.changes()}
    lines = {n: [d["text"] for d in evidence.likely_duplicates(row["data"]) if d["row"] == n]
             for n in range(1, len(row["data"]["rows"])+1)} if row["type"] == "dataset" and not memory.erased(row) else {}
    used = [dict(record=k, title=title(rows[k]), state=states[k]["state"]) for k in graph.downstream(rows, key)
            if rows[k]["op"] != "retract"]
    return dict(record=key, type=row["type"], title=title(row), data=row["data"], computed=row["computed"], rev=row["rev"],
                recorded=row["recorded"], state=states[key]["state"], reasons=states[key]["reasons"],
                standing=views.standing(rows, states, key) if row["type"] in ("claim", "assumption") else None,
                trace=views.trace(rows, states, key), used_by=used, questions=lines, code=project.content(key, rows),
                fields=field_kinds(key, row["type"]),
                links=[l for l in links_of(row) if "to" not in l and l["role"] != "about"],
                warnings=[dict(line=n, text=t) for n, t in evidence.find_orders(row["data"].get("text") or "")],
                history=[dict(rev=r["rev"], change=r["change"], at=r["recorded"], op=r["op"],
                              reason=changes[r["change"]]["reason"], actor=changes[r["change"]]["actor"],
                              fields=[d for d in (differences(revisions[n-1], r) if n else []) if d["field"] != "computed.notes"])
                         for n, r in enumerate(revisions)][::-1])


def field_kinds(key, type_):
    if type_ != "stage":
        return dict(model.TYPES[type_]["fields"])
    fields = {f: "count" if f in stages.COUNTS else "number" if f in stages.NUMBERS else "date" if f in stages.DATES else "text"
              for f in stages.STEPS[key]["fields"]}
    fields.update({f: "text?" for f in stages.STEPS[key]["optional"]})
    fields.update({f: v for f, v in dict(verdict="go|wait|stop", direction=">=|<=").items() if f in fields})
    return fields


def types(project, query):
    return dict(types={k: dict(purpose=v["purpose"], fields=v["fields"], typed=k not in model.PROTECTED)
                       for k, v in model.TYPES.items()},
                stages={k: dict(task=v["task"], fields=field_kinds(k, "stage")) for k, v in stages.STEPS.items()})


def template(project, query):
    rows = project.rows()
    return stages.template(query["stage"], rows, project.states(rows))


def search(project, query):
    if query.get("as_of"):
        return dict(hits=memory.find(*project.past(date(query["as_of"], "as of")), query.get("q", ""), day=date(query["as_of"], "as of")))
    rows = project.rows()
    return dict(hits=memory.find(rows, project.states(rows), query.get("q", ""), 20, day=project.ledger.today()))


def document(project, query):
    rows, day, name = project.rows(), project.ledger.today(), query["name"]
    states, chosen = project.states(rows), project.ledger.project()
    makers = dict(monthly=lambda: reports.monthly(project.ledger, rows, states, day), record=lambda: reports.record_report(chosen, rows, states, day), plan=lambda: reports.build_plan(rows, states),
                  weekly=lambda: reports.weekly(project.ledger, rows, states, day, day-dt.timedelta(days=7), runs.attention(project, rows, states)),
                  board=lambda: reports.board(rows, states, day))
    require(name in makers, "No such document")
    return dict(name=name, text=makers[name]())


def export(project, query):
    return portable.bundle(project, query.get("text") == "yes")


# Writing ------------------------------------------------------------------------

def _act(project, body, **options):
    """Run one correction. The same code serves the preview and the real change."""
    a, reason = body["action"], body.get("reason") or ""
    if a == "exclude":
        return project.exclude(body["id"], body["row"], reason, **options)
    if a in ("merge", "close"):  # Both say in words of their own what happened.
        return insight.merge(project, body["id"], body["other"], **dict(dict(preview=False), **options)) if a == "merge" else insight.close(project, body["id"], **dict(dict(preview=False), **options))
    require(reason.strip(), "Give a reason. It stays with the change.")
    if a == "include":
        return project.include(body["id"], body["row"], reason, **options)
    if a == "correct":
        return project.update(body["id"], body["fields"], reason, wording=body.get("wording") is True,
                              links=body.get("links") or [], unlink=body.get("unlink") or [], **options)
    if a == "withdraw":
        return project.retract(body["id"], reason, **options)
    require(a == "undo", "No such action")
    return project.undo(body["change"], reason, **options)


def preview(project, body):
    result = _act(project, body, preview=True)
    return dict(token=result.token, impact=result.impact, changes=bool(result.touched))


def apply(project, body):
    require(body.get("token"), "Preview the change first")
    return _saved(_act(project, body, token=body["token"], request=body.get("request")))


def _saved(result, **more):
    return dict(change=result.change, records=result.touched, impact=result.impact, **more)


def add(project, body):
    return _saved(project.add(body["type"], body["data"], body.get("links") or [], request=body.get("request")))


def stage(project, body):
    return _saved(project.record_stage(body["item"], request=body.get("request")))


def start(project, body):
    require(body.get("path", "new-idea") in stages.PATHS, "No such starting point")
    return project.ledger.create_project(body["name"], body.get("path", "new-idea"))


def import_(project, body):
    """Import text the browser read from a file the person chose. No path is accepted."""
    name, raw = PurePath(body["name"]).name, body["content"].encode()
    details = {k: v for k, v in body.get("details", {}).items() if v}
    options = dict(redact_secrets=body.get("redact") is True, request=body.get("request"))
    if name.lower().endswith(".csv"):
        details.pop("kind", None)
        result, warnings = evidence.import_csv(project, name, raw, details, key=body.get("key") or None, **options)
    else:
        result, warnings = evidence.import_document(project, name, raw, details, **options)
    return _saved(result, warnings=warnings)


def receipt(project, body):
    return _saved(project.import_receipt(PurePath(body["name"]).name, body["content"].encode(), body["revision"],
                                         suite=body.get("suite"), request=body.get("request")))


def review(project, body):
    return _saved(project.review(body["id"], body["reviewer"], body["verdict"], body["note"], body["code"], body.get("request")))


READS = dict(state=state, record=record, types=types, template=template, search=search, document=document, export=export, **api_work.READS, **api_tools.READS, **api_live.READS)
WRITES = dict(preview=preview, apply=apply, add=add, stage=stage, start=start, receipt=receipt, review=review,
              **{"import": import_}, **api_work.WRITES, **api_tools.WRITES, **api_live.WRITES)
