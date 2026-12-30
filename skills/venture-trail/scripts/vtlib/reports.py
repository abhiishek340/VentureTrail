"""Documents built from records. Every line can be followed back to one."""
import re

from . import graph, views
from .engine import title
from .values import dumps, require


def cell(value):
    """Text safe inside Markdown: evidence cannot add headings, links, images or HTML."""
    text = value if isinstance(value, str) else dumps(value)
    text = re.sub(r"([\\`*\[\]<>|#!])", r"\\\1", text)
    text = re.sub(r"(?<![^\W_])_|_(?![^\W_])", r"\\_", text)  # An underscore inside a word is not emphasis.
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
        for n, r in enumerate(row["data"].get("rows", ()), 1):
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


# Working documents ----------------------------------------------------------------

def bullet(rows, key, text):
    return f"- {text} ({key})"


def not_current(states, *keys):
    """A warning line for each named stage that should not be relied on yet."""
    return [f"> **Do not use yet.** {k}: {cell('; '.join(r['text'] for r in states[k]['reasons']))}."
            for k in keys if k in states and states[k]["state"] != "current"]


def build_plan(rows, states):
    """Minimal specification, ordered work, risks and the way back."""
    require("spec" in rows, "Record the spec stage first. It opens after a go decision.")
    spec, decision = rows["spec"]["data"], rows["decide"]["data"]
    out = ["# Build plan (draft)", *not_current(states, "decide", "spec"),
           "## Why\n\n"+bullet(rows, "decide", f"{cell(decision['verdict'])}: {cell(decision['rationale'])}")
           + "\n"+bullet(rows, "decide", f"Given up: {cell(decision['rejected'])}"),
           "## Scope\n\n"+bullet(rows, "spec", cell(spec["scope"]))+"\n"+bullet(rows, "spec", "Not included: "+cell(spec["excluded"])),
           "## Done when\n\n"+bullet(rows, "spec", cell(spec["acceptance"]))]
    tasks = sorted(views.live(rows, "task").items(), key=lambda t: (t[1]["data"]["status"] in ("done", "dropped"),
                                                                    -t[1]["data"]["priority"], t[0]))
    out.append("## Work, most important first\n\n"+("\n".join(
        f"- [{'x' if t['data']['status'] == 'done' else ' '}] {cell(t['data']['title'])} · {t['data']['status']} · "
        f"{cell(t['data']['owner'])} · done when {cell(t['data']['acceptance'])} ({k})" for k, t in tasks) or
        "No tasks recorded."))
    risks = sorted(views.live(rows, "risk").items(), key=lambda r: -r[1]["data"]["likelihood"]*r[1]["data"]["severity"])
    lines = [bullet(rows, "spec", f"{cell(spec['blocker'])}. Mitigation: {cell(spec['mitigation'])}")]
    for k, r in risks:
        d = r["data"]
        beyond = f" Cannot be undone: {cell(d['irreversible'])}." if d.get("irreversible") else ""
        lines.append(bullet(rows, k, f"{cell(d['title'])} · {d['status']} · {d['likelihood']*d['severity']} of 25. "
                            f"Mitigation: {cell(d['mitigation'])}. Way back: {cell(d['rollback'])}.{beyond}"))
    out.append("## Risks and the way back\n\n"+"\n".join(lines))
    if "verify" in rows:
        out.append("Rollback for the verified revision: "+cell(rows["verify"]["data"]["rollback"])+" (verify)")
    return "\n\n".join(out)+"\n"


def weekly(ledger, rows, states, day, since, waiting=()):
    """What moved, what is stuck and who acts next, from the change log. `waiting` lists what runs need, see `runs.attention`."""
    changes = [c for c in views.timeline(ledger) if c["at"][:10] >= since.isoformat()]
    out = [f"# Weekly review · {since} to {day}"]
    for heading, kinds in (("Corrected", ("correct", "retract", "undo", "wording")), ("Added or decided", ("add", "stage"))):
        lines = [f"- {c['at'][:10]} {cell(c['reason'])}"+(" (later undone)" if c["undone"] else "")+" · "
                 + ", ".join(r["record"] for r in c["records"]) for c in changes if c["kind"] in kinds]
        out.append(f"## {heading}\n\n"+("\n".join(lines) or "Nothing."))
    todo = views.today(rows, states, day)
    out.append("## Needs a person\n\n"+("\n".join(f"- {cell(i['title'])} ({i['record']}): {cell(i['why'])}. {cell(i['action'])}."
                                                  for i in [*todo, *waiting]) or "Nothing."))
    still = [k for k in views.live(rows) if states[k]["state"] == "stale"]
    out.append("## Waiting on the above\n\n"+(", ".join(k for k in still if k not in {i["record"] for i in todo}) or "Nothing."))
    soon = views.later(day, 7)
    ahead = [(r["data"].get("due") or r["data"].get("revisit"), k) for k, r in views.live(rows).items()
             if day.isoformat() < (r["data"].get("due") or r["data"].get("revisit") or "") <= soon
             and r["data"].get("status") not in ("done", "dropped")]
    out.append("## Next seven days\n\n"+("\n".join(f"- {when} {cell(title(rows[k]))} ({k})" for when, k in sorted(ahead)) or "Nothing dated."))
    return "\n\n".join(out)+"\n"


def monthly(ledger, rows, states, day):
    """Goals against numbers, what was decided and learned, and what is still open."""
    since = views.later(day, -30)
    out = [f"# Monthly review · {since} to {day}"]
    lines = []
    for k, r in views.live(rows, "goal").items():
        d = r["data"]
        part = ""
        if d.get("target") is not None and d.get("actual") is not None:
            start = d.get("start") or 0
            way = d["target"]-start
            part = f": {show(d['actual'])} of {show(d['target'])}"+(f", {round(100*(d['actual']-start)/way)}% of the way" if way else "")
        elif d.get("target") is not None:
            part = f": target {show(d['target'])}, no current number recorded"
        late = " **Overdue.**" if d["status"] == "active" and d.get("due") and d["due"] < day.isoformat() else ""
        lines.append(f"- {cell(d['statement'])}{part} · {d['status']}"+(f", due {d['due']}" if d.get("due") else "")+f".{late} ({k})")
    out.append("## Goals\n\n"+("\n".join(lines) or "No goals are recorded."))

    def recent(row, field):
        return since <= (row["data"].get(field) or row["recorded"][:10]) <= day.isoformat()
    made = [f"- {cell(r['data'].get('question') or 'Main decision')} → {cell(r['data'].get('choice') or r['data']['verdict'])} ({k})"+("" if states[k]["state"] == "current" else " **needs another look**")
            for k, r in views.live(rows).items() if (r["type"] == "decision" or k == "decide") and r["recorded"][:10] >= since]
    out.append("## Decided\n\n"+("\n".join(made) or "Nothing."))
    learned = [f"- {cell(r['data'].get('statement') or r['data'].get('lesson'))} ({k})" for t, f in (("lesson", "learned"), ("outcome", "observed")) for k, r in views.live(rows, t).items() if recent(r, f)]
    out.append("## Learned\n\n"+("\n".join(learned) or "Nothing recorded."))
    asked = [f"- {cell(r['data']['question'])} ({k})" for k, r in views.live(rows, "question").items() if r["data"]["status"] == "open"]
    out.append("## Not known yet\n\n"+("\n".join(asked) or "No open questions."))
    todo = views.today(rows, states, day)
    out.append("## Needs a person\n\n"+("\n".join(f"- {cell(i['title'])} ({i['record']}): {cell(i['why'])}" for i in todo) or "Nothing."))
    return "\n\n".join(out)+"\n"


def board(rows, states, day):
    """A draft board update that keeps outdated figures out and says which are missing."""
    out = ["# Board update (draft, not sent)", f"Prepared {day}."]
    if "board" in rows:
        out += not_current(states, "board")
        if states["board"]["state"] == "current":
            d = rows["board"]["data"]
            out.append(f"**{cell(d['headline'])}**\n\n- Progress: {cell(d['progress'])}\n- Biggest risk: {cell(d['risk'])}\n"
                       f"- Request: {cell(d['ask'])} (board)")
    else:
        out.append("The board stage has not been recorded, so there is no headline or request yet.")
    lines = []
    for key in ("result", "decide", "finance"):
        if key not in rows:
            lines.append(f"- {key.title()}: not recorded")
        elif states[key]["state"] != "current":
            lines.append(f"- {key.title()}: withheld. {cell('; '.join(r['text'] for r in states[key]['reasons']))}")
        elif key == "result":
            plan, got = rows["experiment"]["data"], rows["result"]["data"]
            lines.append(f"- {cell(plan['metric'])}: {show(got['value'])} against {plan['direction']} {show(plan['threshold'])} "
                         f"({rows['result']['computed']['verdict']}, sample {got['sample']}, {rows['result']['computed'].get('timing')}) (result)")
        elif key == "decide":
            lines.append(f"- Decision: {rows[key]['data']['verdict']}. {cell(rows[key]['data']['rationale'])} (decide)")
        else:
            f, c = rows[key]["data"], rows[key]["computed"]
            months = [show(c[n]["months_to_zero"]) if c[n]["months_to_zero"] is not None else "not falling" for n in ("base", "downside")]
            lines.append(f"- Cash: {cell(f['currency'])} {show(f['cash'])}. Projection, months to zero at constant flows: {months[0]}, or "
                         f"{months[1]} with receipts down {show(f['downside_pct'])}%. {cell(f['caveat'])} (finance)")
    out.append("## Figures\n\n"+"\n".join(lines))
    misses = [f"- {cell(rows[k]['data']['actual'])} against {cell(rows[k]['data']['expected'])}. Learned: {cell(rows[k]['data']['lesson'])} ({k})"
              for k, r in views.live(rows, "outcome").items() if r["data"]["result"] in ("worse", "stopped")]
    if misses:
        out.append("## What fell short\n\n"+"\n".join(misses))
    return "\n\n".join(out)+"\n"
