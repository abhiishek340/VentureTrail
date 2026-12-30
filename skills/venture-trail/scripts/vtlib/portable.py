"""Export a project as one JSON file that someone else can check without VentureTrail's database."""
from . import finance, graph, stages, views
from .engine import title
from .release import readiness
from .values import dumps, require, sha

FORMAT = 1


def bundle(project_ops, with_text=False):
    """A consistent snapshot: latest records, their states, every change and a content hash."""
    ledger = project_ops.ledger
    ledger.db.execute("BEGIN")
    try:
        project, rows, day = ledger.project(), ledger.rows(), ledger.today()
        require(project, "There is nothing to export yet")
        states = project_ops.states(rows)
        history = [dict(record=r["record"], rev=r["rev"], change=r["change"], op=r["op"]) for r in ledger.history()]
        changes = views.timeline(ledger)
    finally:
        ledger.db.execute("COMMIT")
    records = []
    for key, row in rows.items():
        data = dict(row["data"])
        if data.get("text") and not with_text:
            data["text"] = f"[{len(data['text'])} characters left out of this export]"
        records.append(dict(record=key, type=row["type"], title=title(row), revision=row["rev"], recorded=row["recorded"],
                            op=row["op"], state=states[key]["state"], reasons=states[key]["reasons"], data=data,
                            computed=row["computed"], inputs=row["inputs"]))
    body = dict(format=FORMAT, workflow=stages.WORKFLOW, project=dict(name=project["name"], id=project["id"]), as_of=day.isoformat(),
                records=records, changes=changes, history=history, readiness=readiness(rows, states, day))
    return dict(body, sha256=sha(dumps(body)))


def check_bundle(data):
    """Reproduce every computed number and link in an export. Returns what was checked, raises on a mismatch."""
    require(isinstance(data, dict) and data.get("format") == FORMAT, "This is not a VentureTrail export of a known format")
    body = {k: v for k, v in data.items() if k != "sha256"}
    require(sha(dumps(body)) == data.get("sha256"), "The export was changed after it was written")
    rows = {r["record"]: dict(r, id=r["revision"]) for r in data["records"]}
    done = dict(records=len(rows), calculations=0, verdicts=0, links=0)
    for key, row in rows.items():
        d, c = row["data"], row["computed"]
        if row["type"] == "calculation":
            require(dumps(finance.calculate(d["formula"], d["inputs"])) == dumps(c), f"{key} does not reproduce")
            done["calculations"] += 1
        plan = rows.get("experiment" if key == "result" else d.get("experiment"))
        if (key == "result" or row["type"] == "measurement") and row["state"] == "current":
            require(stages.judge(plan["data"], d["value"], d["sample"], d["observed"]) == c["verdict"], f"{key} does not reproduce")
            done["verdicts"] += 1
        for link in row["inputs"] if row["state"] == "current" else ():
            if link.get("to"):
                require(dumps(graph.value(rows[link["from"]], link["field"])) == dumps(graph.value(row, link["to"])),
                        f"{key} · {link['to']} does not match {link['from']}")
                done["links"] += 1
    return done
