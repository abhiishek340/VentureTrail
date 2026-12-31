"""Command line. Reading never creates files. Corrections are previewed first."""
import argparse
import difflib
import json
import shlex
import signal
import sqlite3
import sys
import tempfile
import webbrowser
from contextlib import closing
from pathlib import Path

from . import __version__, engine, evidence, finance, graph, guides, install, keep, memory, model, portable, release, reports, runs, server, stages, story, views
from .commands import COMMANDS, build, command, option
from .guides import pretty
from .store import Ledger
from .values import date, require

DATABASE = Path(".venturetrail/project.db")


class Context:
    """The open project and how to print results."""

    def __init__(self, args, ledger):
        self.args, self.ledger = args, ledger
        self.project = engine.Project(ledger, base=Path.cwd())

    def now(self):
        """The latest records with their states."""
        rows = self.ledger.rows()
        return rows, self.project.states(rows)

    def say(self, text, data=None):
        print(pretty(data) if self.args.json and data is not None else text)


STAGE = dict(choices=stages.STEPS, metavar="STAGE")


# Stages -----------------------------------------------------------------------

@command("check", "Check the packaged guides against their recorded hashes", offline=True)
def check(ctx):
    print(guides.audit())


@command("list", "List the stages", offline=True)
def list_(ctx):
    for key, spec in stages.STEPS.items():
        print(key.ljust(12), spec["task"])


@option("step", **STAGE)
@command("guide", "Print guidance for one question. Saves nothing", offline=True)
def guide(ctx):
    print(guides.guide(ctx.args.step))


@option("step", **STAGE)
@command("plan", "Show the stages needed to reach a goal", offline=True)
def plan(ctx):
    print(" → ".join(stages.route(ctx.args.step)))


@command("status", "Show the state of every stage")
def status(ctx):
    rows = ctx.ledger.rows()
    states = stages.status(rows, ctx.project.states(rows))
    for key, state in states.items():
        row = rows.get(key, {})
        computed = json.dumps(row["computed"]) if state == "current" and row.get("computed") else ""
        print(key.ljust(12), state.ljust(9), str(row.get("id", "")).ljust(4), computed)


@option("step", **STAGE)
@command("next", "Say what to do next for a goal")
def next_(ctx):
    print(stages.next_step(ctx.args.step, *ctx.now()))


@option("step", **STAGE)
@command("template", "Print an empty record for a stage")
def template(ctx):
    print(pretty(stages.template(ctx.args.step, *ctx.now())))


@option("step", **STAGE)
@command("prompt", "Print the prompt for a stage with its inputs and guides")
def prompt(ctx):
    guides.audit()
    print(guides.prompt(ctx.args.step, *ctx.now()))


@option("file", help="JSON file, or - for standard input")
@command("save", "Save a completed stage record", writes=True)
def save(ctx):
    item = read_json(ctx.args.file)
    result = ctx.project.record_stage(item, request=ctx.args.request)
    print("Recorded revision", ctx.ledger.rows()[item["step"]]["id"])
    announce(result)


@command("report", "Print the stage-by-stage report")
def report(ctx):
    print(guides.report(*ctx.now()))


@command("history", "Print every revision as JSON")
def history(ctx):
    print(pretty(ctx.ledger.history()))


# Projects ---------------------------------------------------------------------

@option("--path", choices=stages.PATHS, default="new-idea", help="new-idea, existing business or a single question")
@option("name", help="for example \"Library pilots\"")
@command("new", "Start a project", writes=True)
def new(ctx):
    project = ctx.ledger.create_project(ctx.args.name, ctx.args.path)
    several = len(ctx.ledger.projects()) > 1
    prefix = f"--project {project['slug']} " if several else ""
    ctx.say(f"Started {project['name']} ({project['slug']}). {stages.PATHS[project['path']]['about']}.\n"
            f"Next: {program()} {prefix}today", project)


def program():
    """How this program was called, so that a suggested command works when it is copied."""
    name = Path(sys.argv[0])
    if name.name == "__main__.py":
        return "python3 -m venturetrail"
    return f"python3 {shlex.quote(str(name))}" if name.suffix == ".py" else "vt"


@command("projects", "List the projects in this file")
def projects(ctx):
    found = ctx.ledger.projects()
    ctx.say("\n".join(f"{p['slug'].ljust(24)} {p['path'].ljust(10)} {p['name']}" for p in found) or
            f"No projects yet. Start one with: {program()} init \"My idea\"", found)


@command("today", "Show what needs a decision now")
def today(ctx):
    project = ctx.ledger.project()
    if not project:
        ctx.say(f"Nothing is recorded yet. Start with: {program()} init \"My idea\"\n"
                f"To look around first: {program()} demo", dict(project=None, items=[], next=None))
        return
    rows, day = ctx.ledger.rows(), ctx.ledger.today()
    states = ctx.project.states(rows)
    items = views.today(rows, states, day)
    where, advice = stages.suggest(project["path"], rows, states)
    lines = [f"{project['name']} · {day}", ""]
    lines += [f"{n}. {i['title']} ({i['record']})\n   {i['why']}.\n   → {i['action']}" for n, i in enumerate(items, 1)]
    waiting = runs.attention(ctx.project, rows, states)
    lines += [f"{n}. {i['title']} ({i['record']})\n   {i['why']}.\n   → {i['action']}" for n, i in enumerate(waiting, len(items)+1)]
    lines += [] if items or waiting else ["Nothing is waiting for a decision."]
    lines += ["", f"Next step: {where+'. ' if where else ''}{advice}"]
    lines += [f"To write it down: {program()} template {where} > {where}.json, fill it in, then {program()} save {where}.json. Or use the form in the browser: {program()} serve"] if where in stages.STEPS else []
    ctx.say("\n".join(lines), dict(project=project, items=items, waiting=waiting, next=dict(record=where, advice=advice)))


# Evidence and records -----------------------------------------------------------

@option("type", nargs="?", choices=model.TYPES, metavar="TYPE")
@command("fields", "Show record types, or the fields of one type", offline=True)
def fields(ctx):
    if not ctx.args.type:
        for name, spec in model.TYPES.items():
            print(name.ljust(12), spec["purpose"])
        return
    for name, kind in model.TYPES[ctx.args.type]["fields"].items():
        note = "optional" if kind.endswith("?") else "required"
        print(name.ljust(18), note, " ", kind.rstrip("?").replace("|", " | "))


def parse_link(text):
    """role:RECORD, role:RECORD.field, or uses:RECORD.field>target"""
    role, _, rest = text.partition(":")
    origin, _, target = rest.partition(">")
    record, _, field = origin.partition(".")
    require(role in engine.ROLES[:3] and record, f"Write a link as supports:SRC-1, contradicts:SRC-2 or "
                                               f"uses:CAL-1.computed.value>value, not {text!r}")
    return dict({"from": record, "role": role}, **({"field": field} if field else {}), **({"to": target} if target else {}))


def parse_values(pairs, type_):
    """field=value pairs. Numbers and lists are read by the kind of the field."""
    result = {}
    for pair in pairs:
        name, eq, text = pair.partition("=")
        require(eq, f"Write a field as name=value, not {pair!r}")
        result[name] = None if text == "" else convert(name, text, type_)
    return result


def convert(name, text, type_):
    kind = ("number" if name in stages.NUMBERS else "text") if type_ == "stage" else \
        model.TYPES[type_]["fields"].get(name, "text").rstrip("?")
    if kind in ("number", "money", "percent", "count", "score"):
        try:
            return int(text) if text.lstrip("-").isdigit() else float(text)
        except ValueError:
            raise ValueError(f"{name} must be a number, not {text!r}") from None
    if kind == "list":
        return [part.strip() for part in text.split(";") if part.strip()]
    return json.loads(text) if kind == "json" else text


@option("--link", action="append", default=[], help="supports:SRC-1, contradicts:SRC-2 or \"uses:DAT-1.rows>inputs.rows\"")
@option("values", nargs="*", metavar="field=value", help="or one JSON file, or - for standard input")
@option("type", choices=[t for t in model.TYPES if t not in model.PROTECTED], metavar="TYPE")
@command("add", "Add a record, such as a source, claim, task or decision", writes=True)
def add(ctx):
    a = ctx.args
    single = a.values[0] if len(a.values) == 1 and "=" not in a.values[0] else None
    data = read_json(single) if single else parse_values(a.values, a.type)
    done(ctx, ctx.project.add(a.type, data, [parse_link(t) for t in a.link], request=a.request))


@option("record", help="for example CLM-1 or decide")
@command("show", "Show one record, why it needs review and its evidence")
def show(ctx):
    rows = ctx.ledger.rows()
    states = ctx.project.states(rows)
    row = ctx.project.get(ctx.args.record, rows)
    data = dict(row, state=states[row["record"]]["state"], reasons=states[row["record"]]["reasons"])
    if row["type"] in ("claim", "assumption"):
        data["standing"] = views.standing(rows, states, row["record"])
    text = "\n\n".join(reports.lines_for(rows, states, row["record"]))
    if "standing" in data:
        text += f"\n\nEvidence: {data['standing']['verdict']}"
    ctx.say(text+"\n\n"+tree(views.trace(rows, states, row["record"])), data)


def tree(lines):
    out = []
    for line in lines:
        flag = "" if line["state"] == "current" else f" [{line['state']}]"
        cites = "; ".join(f"{c['date']} {c['ref']}" for c in line["cites"])
        out.append("  "*line["depth"]+(f"{line['role']} " if line["role"] else "")
                   + f"{line['record']} · {line['title']}{flag}"
                   + (f" — {cites}" if cites and not line["repeated"] else "")
                   + (" (shown above)" if line["repeated"] else ""))
    return "\n".join(out)


@option("record")
@command("trace", "Follow a conclusion down to its evidence")
def trace(ctx):
    rows = ctx.ledger.rows()
    lines = views.trace(rows, ctx.project.states(rows), ctx.args.record)
    ctx.say(tree(lines), lines)


@option("--send", action="store_true", help="agree to send text to a provider that is not on this computer")
@option("--meaning", nargs="?", const="", metavar="PROVIDER", help="also search by meaning: model2vec, fastembed, ollama or openai. Put it after the words")
@option("--everywhere", action="store_true", help="also records that other projects in this file have shared")
@option("--as-of", metavar="DATE", help="only what was recorded by this day")
@option("words", nargs="+")
@command("search", "Search all recorded text")
def search(ctx):
    words = " ".join(ctx.args.words)
    day = date(ctx.args.as_of) if ctx.args.as_of else None
    if ctx.args.meaning is not None:
        hits = cmd_memory.by_meaning(ctx, words, ctx.args.meaning, 20, day=day)
        if hits is None:
            return
    else:
        hits = memory.find(*(ctx.project.past(day) if day else ctx.now()), words, 20, day=day or ctx.ledger.today())
    if ctx.args.everywhere:
        hits += [dict(record=f"{s['project']}/{s['record']}", state=s["state"], title=s["title"], snippet="Shared by another project")
                 for s in memory.match_shared(memory.shared_records(ctx.ledger), words)]
    ctx.say("\n".join(f"{h['record'].ljust(11)} {h['state'].ljust(9)} {h['title']}\n    {h['snippet']}" for h in hits)
            or "Nothing found.", hits)


def done(ctx, result, verb="Recorded"):
    if not result.record:
        ctx.say("Nothing changed.", dict(change=None))
        return
    note = " (already done, returned the first result)" if result.replayed else ""
    ctx.say(f"{verb} {', '.join(result.touched)} in change {result.change}{note}",
            dict(change=result.change, records=result.touched, replayed=result.replayed, impact=result.impact))
    if not ctx.args.json:
        announce(result)


# Corrections --------------------------------------------------------------------

def correction(run):
    """Shared options: every correction needs a reason and is previewed until confirmed."""
    run = option("--confirm", metavar="CODE", help="apply it, using the code from the preview")(run)
    return option("--reason", required=True)(run)


def preview_or_apply(ctx, act):
    """Show the effect first. Apply only with the code from that preview."""
    a = ctx.args
    if a.confirm:
        done(ctx, act(preview=False, token=a.confirm, request=a.request), "Changed")
        return
    result = act(preview=True, token=None, request=None)
    ctx.say(effect_text(result.impact)+(f"\n\nNothing is saved yet. To apply, repeat the command with --confirm {result.token}"
                                        if result.touched else ""),
            dict(preview=True, confirm=result.token, impact=result.impact))


def effect_text(impact):
    out = []
    for a in impact["affected"]:
        how = "recomputed" if a["recomputed"] else f"{a['before']} → {a['after']}" if a["before"] != a["after"] else "changed"
        out.append(f"{a['record']} · {a['title']} · {how}")
        out += [f"    {graph.label(f['field'])}: {f['was']} → {f['now']}" for f in a["fields"]
                if not f["field"].startswith("inputs") and f["field"] != "computed.notes"]
        if a["after"] == "stale":
            out += [f"    because {r['text']}" for r in a["reasons"]]
    same = [u["record"] for u in impact["unaffected"] if u["state"] != "retracted"]
    out.append("Not affected: "+(", ".join(same) or "nothing else"))
    return "\n".join(out) if impact["affected"] else "This changes nothing."


@option("--wording", action="store_true", help="a spelling fix that keeps the meaning, so nothing reopens")
@option("--unlink", action="append", default=[], metavar="RECORD", help="it no longer rests on this record")
@option("--link", action="append", default=[], metavar="LINK", help="add evidence, such as supports:SRC-1")
@option("values", nargs="*", metavar="field=value")
@option("record")
@command("correct", "Correct fields or evidence of a record. Shows the effect first", writes=True)
def correct(ctx):
    a = ctx.args
    fields_ = parse_values(a.values, ctx.project.get(a.record)["type"])
    preview_or_apply(ctx, lambda **o: ctx.project.update(a.record, fields_, a.reason, wording=a.wording, links=[parse_link(l) for l in a.link],
                                                       unlink=a.unlink, **o))


@option("row", type=int, help="row number, counting from 1")
@option("record", help="a dataset, such as DAT-1")
@command("exclude", "Stop counting one dataset row, such as a duplicate order", writes=True)
def exclude(ctx):
    a = ctx.args
    preview_or_apply(ctx, lambda **o: ctx.project.exclude(a.record, a.row, a.reason, **o))


@option("row", type=int)
@option("record")
@command("include", "Count an excluded dataset row again", writes=True)
def include(ctx):
    a = ctx.args
    preview_or_apply(ctx, lambda **o: ctx.project.include(a.record, a.row, a.reason, **o))


@option("record")
@command("withdraw", "Withdraw a record. It stays in the history", writes=True)
def withdraw(ctx):
    a = ctx.args
    preview_or_apply(ctx, lambda **o: ctx.project.retract(a.record, a.reason, **o))


@option("change", type=int, help="number from `timeline`")
@command("undo", "Put back what one change replaced", writes=True)
def undo(ctx):
    a = ctx.args
    preview_or_apply(ctx, lambda **o: ctx.project.undo(a.change, a.reason, **o))


for run in (correct, exclude, include, withdraw, undo):
    correction(run)


@command("timeline", "Show every change with its reason")
def timeline(ctx):
    entries = views.timeline(ctx.ledger)
    ctx.say("\n".join(f"{str(c['id']).rjust(4)}  {c['at'][:16].replace('T', ' ')}  {c['reason']}"
                      f"{' (undone)' if c['undone'] else ''}\n      {', '.join(r['record'] for r in c['records'])}"
                      for c in entries) or "No changes yet.", entries)


# Files --------------------------------------------------------------------------

@option("--redact", action="store_true", help="remove text that looks like a credential instead of stopping")
@option("--set", action="append", default=[], metavar="field=value", help="any other field, such as geography=EU")
@option("--key", help="for CSV: the column that identifies a row, such as order")
@option("--quality", choices=model.QUALITY.split("|"), help="how close this is to the event (default: reported)")
@option("--kind", help="for text: interview, document, web, analytics, note or ai_generated")
@option("--observed", required=True, metavar="DATE", help="when it happened or was measured")
@option("file", type=Path)
@command("import", "Import a .txt, .md or .csv file as evidence", writes=True)
def import_(ctx):
    a = ctx.args
    raw, table = a.file.read_bytes(), a.file.suffix.lower() == ".csv"
    details = dict({k: v for k, v in (("observed", a.observed), ("quality", a.quality), ("kind", a.kind)) if v},
                   **parse_values(a.set, "dataset" if table else "source"))
    path = local_name(a.file)
    options = dict(file=path, redact_secrets=a.redact, request=a.request)
    if table:
        require(not a.kind, "--kind applies to text files")
        result, warnings = evidence.import_csv(ctx.project, a.file.name, raw, details, key=a.key, **options)
    else:
        require(not a.key, "--key applies to CSV files")
        result, warnings = evidence.import_document(ctx.project, a.file.name, raw, details, **options)
    done(ctx, result)
    for w in warnings:
        print("Check:", w, file=sys.stderr)


def local_name(path):
    """Store a path relative to the working folder when possible, so the project can move."""
    full = path.resolve()
    base = Path.cwd().resolve()
    return full.relative_to(base).as_posix() if base in full.parents else str(full)


@option("--vanished", choices=("excluded", "counted"), help="if one of several identical rows is gone: was it the excluded one or a counted one?")
@option("--redact", action="store_true")
@option("--wording", action="store_true", help="the file changed only in spelling")
@option("--file", type=Path, help="read this file instead of the original path")
@option("record")
@command("refresh", "Bring a changed evidence file up to date", writes=True)
def refresh(ctx):
    a = ctx.args
    row = ctx.project.get(a.record)
    where = a.file or Path(row["data"].get("file") or "")
    raw = where.read_bytes() if where.is_file() else None
    require(raw is not None, f"No file at {where}. Name it with --file.")

    def act(request, **o):
        return evidence.reimport(ctx.project, a.record, raw, a.reason, wording=a.wording, redact_secrets=a.redact, vanished=a.vanished, **o)
    preview_or_apply(ctx, act)


correction(refresh)


@option("--suite", metavar="NAME", help="which tests these are (default: the file name). A newer report replaces an older one of the same suite")
@option("--revision", required=True, help="the commit or version that was tested")
@option("file", type=Path)
@command("receipt", "Import a JUnit XML or Jest/Vitest JSON test report", writes=True)
def receipt(ctx):
    a = ctx.args
    result = ctx.project.import_receipt(a.file.name, a.file.read_bytes(), a.revision, local_name(a.file), a.request, suite=a.suite)
    done(ctx, result)
    d = ctx.ledger.rows()[result.record]["data"]
    if not a.json:
        print(f"{d['passed']} passed, {d['failed']} failed, {d['skipped']} skipped for {d['revision']}")
        print(f"To rest a verification on it, add this to the record: \"links\": "
              f"[{{\"from\": \"{result.record}\", \"role\": \"supports\"}}]")


# Release ------------------------------------------------------------------------

@option("--reject", action="store_true")
@option("--note")
@option("--by", metavar="NAME", help="the person who read it")
@option("--code", help="the code shown with the version that was read")
@option("record")
@command("review", "Read a record in full, then approve or reject exactly that version", writes=True)
def review(ctx):
    a = ctx.args
    if not a.code:
        rows = ctx.ledger.rows()
        text = "\n\n".join(reports.lines_for(rows, ctx.project.states(rows), a.record)) if a.record in rows else ""
        code = ctx.project.content(a.record)
        ctx.say(f"{text}\n\nVersion code: {code}\nA person who has read this can approve it with:\n"
                f"  review {a.record} --code {code} --by NAME --note \"What was checked\"", dict(record=a.record, code=code))
        return
    require(a.by and a.note, "Give --by and --note. A review names the person and what they checked.")
    done(ctx, ctx.project.review(a.record, a.by, "rejected" if a.reject else "approved", a.note, a.code, a.request))


@command("ready", "Check whether the launch is supported by its evidence")
def ready(ctx):
    rows = ctx.ledger.rows()
    result = release.readiness(rows, ctx.project.states(rows), ctx.ledger.today())
    ctx.say("\n".join(f"{'PASS' if c['ok'] else 'MISS'}  {c['check']}. {c['detail'].rstrip('.')}." for c in result["checks"])
            + f"\n\n{'Ready' if result['ready'] else 'Not ready'}. {result['note']}", result)
    return 0 if result["ready"] else 3


# Sharing and safety ---------------------------------------------------------------

DOCUMENTS = ("record", "plan", "weekly", "board")


@option("--since", metavar="DATE", help="for weekly: first day covered (default: 7 days ago)")
@option("name", choices=DOCUMENTS)
@command("document", "Draft a decision record, build plan, weekly review or board update")
def document(ctx):
    rows, day = ctx.ledger.rows(), ctx.ledger.today()
    states, name = ctx.project.states(rows), ctx.args.name
    project = ctx.ledger.project()
    require(project, "Nothing is recorded yet")
    since = date(ctx.args.since) if ctx.args.since else date(views.later(day, -7))
    print({"record": lambda: reports.record_report(project, rows, states, day), "plan": lambda: reports.build_plan(rows, states),
           "weekly": lambda: reports.weekly(ctx.ledger, rows, states, day, since, runs.attention(ctx.project, rows, states)),
           "board": lambda: reports.board(rows, states, day)}[name](), end="")


@option("--with-text", action="store_true", help="include the full text of imported files")
@option("file", type=Path)
@command("export", "Write the project to a JSON file that others can check")
def export(ctx):
    data = portable.bundle(ctx.project, ctx.args.with_text)
    with open(ctx.args.file, "x", encoding="utf-8") as f:
        f.write(pretty(data)+"\n")
    print(f"Wrote {len(data['records'])} records to {ctx.args.file}. It contains project details. Share it with care.")


@option("file", type=Path)
@command("check-export", "Recompute every number in an export", offline=True)
def check_export(ctx):
    done_ = portable.check_bundle(read_json(ctx.args.file))
    print("Export is consistent: "+", ".join(f"{v} {'carried values' if k == 'links' else k}" for k, v in done_.items()))


@option("file", type=Path)
@command("backup", "Copy the database and check the copy", offline=True)
def backup(ctx):
    counts = keep.backup(ctx.args.db, ctx.args.file)
    print(f"Backed up {counts['revisions']} revisions in {counts['projects']} project(s) to {ctx.args.file}")


@option("file", type=Path)
@command("restore", "Replace the database with a checked backup. Keeps the old one", offline=True)
def restore(ctx):
    counts = keep.restore(ctx.args.file, ctx.args.db)
    print(f"Restored {counts['revisions']} revisions."+(f" The previous database is at {counts['kept']}" if counts["kept"] else ""))


@command("verify-data", "Check the database for damage or outside edits")
def verify_data(ctx):
    counts = keep.verify(ctx.ledger)
    print(f"{counts['revisions']} revisions in {counts['projects']} project(s) are intact")


@option("file", nargs="?", help="JSON inputs, or - for standard input")
@option("formula", nargs="?", metavar="FORMULA")
@command("calc", "List formulas, or calculate one without saving", offline=True)
def calc(ctx):
    a = ctx.args
    if not a.formula:
        for name, spec in finance.FORMULAS.items():
            print(f"{name.ljust(18)} {spec['purpose']}\n{' '*19}needs {', '.join(spec['required'])}"
                  + (f"; optional {', '.join(spec['optional'])}" if spec["optional"] else ""))
        return
    if not a.file and a.formula in finance.EXAMPLES:
        print(f"{finance.FORMULAS[a.formula]['purpose']}: {finance.FORMULAS[a.formula]['text']}\n\nGive the inputs as a JSON file, or - for standard input. An example:\n{pretty(finance.EXAMPLES[a.formula])}")
        return
    if a.formula not in finance.FORMULAS:
        near = difflib.get_close_matches(a.formula, finance.FORMULAS, 1, 0.5)
        raise ValueError(f"No formula called {a.formula}."+(f" Did you mean {near[0]}?" if near else " `calc` lists them all."))
    require(not a.file or a.file == "-" or Path(a.file).is_file(), f"No file called {a.file[:60] if a.file else ''}. Put the inputs in a JSON file, or pass them with: echo '{{...}}' | {program()} calc {a.formula} -")
    require(a.file, "Give the inputs as a JSON file, or - for standard input")
    print(pretty(finance.calculate(a.formula, read_json(a.file))))


# Browser ------------------------------------------------------------------------

def stop_like_control_c():
    """Closing the terminal should clean up like Control-C does. Call this before anything needs cleaning up."""
    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), signal.default_int_handler)


def run_server(database, demo, no_open, port):
    stop_like_control_c()
    web = server.Server(database, Path.cwd(), port)
    web.demo = demo
    try:
        print(f"VentureTrail is running on this computer only:\n\n  {web.address}\n\nPress Control-C to stop.", flush=True)
        if not no_open:
            webbrowser.open(web.address)
        web.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        web.server_close()


@option("--port", type=int, default=0, help="default: any free port")
@option("--no-open", action="store_true", help="print the address without opening a browser")
@command("serve", "Open the browser interface for this folder", offline=True)
def serve(ctx):
    a = ctx.args
    if keep.is_starter(a.db):
        print(f"Upgraded. The original is kept at {keep.migrate(a.db)['kept']}")
    a.db.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    run_server(a.db.resolve(), False, a.no_open, a.port)


@option("--port", type=int, default=0)
@option("--no-open", action="store_true")
@command("demo", "Open a guided five-minute demo with fictional data. Leaves nothing behind", offline=True)
def demo(ctx):
    stop_like_control_c()
    with tempfile.TemporaryDirectory(prefix="venturetrail-demo-") as folder:
        path = Path(folder)/"demo.db"
        with closing(Ledger(path)) as ledger:
            story.build(ledger)
        run_server(path, True, ctx.args.no_open, ctx.args.port)


@option("--update", action="store_true", help="replace an unedited copy that this command installed")
@option("--to", type=Path, required=True, metavar="FOLDER",
        help=".claude/skills or ~/.claude/skills for Claude Code, .agents/skills or ~/.agents/skills for Codex")
@command("install", "Copy the skill into a skills folder that you name. Changes nothing else", offline=True)
def install_skill(ctx):
    done = install.install(ctx.args.to, ctx.args.update)
    print(f"Copied {done['files']} files to {done['home']}\nStart a new session in the assistant so it finds the skill.\n"
          f"To take it away: {program()} remove --from {ctx.args.to}")


@option("--from", dest="folder", type=Path, required=True, metavar="FOLDER", help="the same folder given to `install`")
@command("remove", "Remove an installed copy. Files you edited are kept", offline=True)
def remove_skill(ctx):
    done = install.remove(ctx.args.folder)
    print(f"Removed {done['removed']} files from {done['home']}. Projects are stored elsewhere and were not touched.")
    if done["kept"]:
        print("Kept because they were added or edited:", ", ".join(done["kept"]))


from . import cmd_connect, cmd_maker, cmd_memory, cmd_runs, cmd_skills, cmd_tools, cmd_watch, cmd_work  # noqa: E402,F401  pylint: disable=wrong-import-position,unused-import

# Running ----------------------------------------------------------------------

def read_json(name):
    text = sys.stdin.read() if name == "-" else Path(name).read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except ValueError as error:
        raise ValueError(f"{'Standard input' if name == '-' else name} is not valid JSON: {error}") from None


def announce(result):
    if result.impact and result.impact["reopened"]:
        print("Needs review now:", ", ".join(result.impact["reopened"]))


def parser():
    top = argparse.ArgumentParser(prog="vt.py", description=__doc__)
    top.add_argument("--version", action="version", version=f"VentureTrail {__version__}")
    top.add_argument("--db", type=Path, default=DATABASE, help="database file (default: %(default)s)")
    top.add_argument("--project", help="short name of the project, when the file holds several")
    top.add_argument("--json", action="store_true", help="print machine-readable results where available")
    top.add_argument("--request", help="a key that makes a repeated write safe")
    build(top)
    return top


def execute(args):
    spec = COMMANDS[args.command]
    if spec["offline"]:
        return spec["run"](argparse.Namespace(args=args))
    if keep.is_starter(args.db):
        done = keep.migrate(args.db)
        print(f"Upgraded {args.db} to the current format. The original is kept at {done['kept']}", file=sys.stderr)
    if spec["writes"]:
        args.db.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    where = args.db if args.db.exists() or spec["writes"] else ":memory:"
    with closing(Ledger(where, args.project)) as ledger:
        return spec["run"](Context(args, ledger))


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        return execute(args) or 0
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 130
    except (ValueError, OSError, sqlite3.Error) as error:
        print(f"VentureTrail: {error}", file=sys.stderr)
        return 1
