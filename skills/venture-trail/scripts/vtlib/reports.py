"""Documents built from records. Every line can be followed back to one."""
from . import graph, views
from .engine import title
from .values import dumps


def cell(value):
    """Text safe inside Markdown: evidence cannot add headings, links, images or HTML."""
    text = value if isinstance(value, str) else dumps(value)
    for mark in "\\`*_[]<>|#!":
        text = text.replace(mark, "\\"+mark)
    return " ".join(text.split())


def show(value):
    return f"{value:,}" if type(value) in (int, float) else cell(value)


def lines_for(rows, states, key):
    row, state = rows[key], states[key]
    yield f"### {cell(title(row))} · {key} · {state['state']}"
    yield f"Revision {row['rev']}, recorded {row['recorded'][:10]}."
    if state["reasons"]:
        yield "**Needs review.** "+cell("; ".join(r["text"] for r in state["reasons"]))+"."
    body = []
    for name, value in row["data"].items():
        if name in ("sources", "rows", "inputs", "text", "sha256", "columns", "failures", "file"):
            continue
        body.append(f"- {graph.label(name).capitalize()}: {show(value)}")
    if row["type"] == "dataset":
        for n, r in enumerate(row["data"]["rows"], 1):
            if r["excluded"]:
                body.append(f"- Row {n} is not counted: {cell(r['excluded'])}")
    for name, value in row["computed"].items():
        if name == "notes":
            body += [f"- Note: {cell(n)}" for n in value]
        else:
            body.append(f"- Computed {graph.label(name)}: {show(value)}")
    for s in row["data"].get("sources", ()):
        body.append(f"- Source {s['date']}: {cell(s['ref'])} ({cell(s['supports'])})")
    yield "\n".join(body)


def record_report(project, rows, states, day):
    """The full decision record: what is decided, on what evidence, and what argues against it."""
    out = [f"# {cell(project['name'])}: decision record", f"As of {day}. Written from recorded evidence supplied by the "
           "operator. Computed figures can be reproduced with `check-export`."]
    todo = views.today(rows, states, day)
    out.append("## Needs a decision")
    out.append("\n".join(f"- {cell(i['title'])} ({i['record']}): {cell(i['why'])}. {i['action']}." for i in todo) or "Nothing today.")
    claims = [(k, views.standing(rows, states, k)) for k in views.live(rows, "claim")]
    if claims:
        out.append("## Claims and the evidence on each side")
        for k, s in claims:
            sides = [f"  - {word} {i['record']} {cell(i['title'])} ({i['quality']}, {i['observed']})"
                     for word, side in (("For:", "supports"), ("Against:", "contradicts")) for i in s[side]]
            sides += [f"  - Not counted: {i['record']}. {cell(i['why'])}" for i in s["ignored"]]
            out.append("\n".join([f"- {cell(rows[k]['data']['statement'])} ({k}): **{s['verdict']}**"]+sides))
    groups = [("Decisions", ["decide"], ["decision"]), ("Tests and results", ["experiment", "result"], ["experiment", "measurement"]),
              ("Business", ["brief", "research", "market", "pricing", "finance"], ["calculation", "competitor", "assumption"]),
              ("Build and release", ["spec", "verify", "launch"], ["task", "risk", "receipt", "approval"]),
              ("What happened next", ["review", "board"], ["outcome"]), ("Evidence", [], ["source", "dataset", "interview"])]
    for heading, names, kinds in groups:
        keys = [k for k in names if k in rows]+[k for kind in kinds for k in views.live(rows, kind)]
        if keys:
            out.append("## "+heading)
            for k in keys:
                out.extend(lines_for(rows, states, k))
    gone = [k for k, r in rows.items() if r["op"] == "retract"]
    if gone:
        out.append("## Withdrawn\n\n"+"\n".join(f"- {k}: {cell(title(rows[k]))}" for k in gone))
    return "\n\n".join(out)+"\n"
