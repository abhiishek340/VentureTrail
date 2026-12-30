"""Command line. Reading never creates files. Corrections are previewed first."""
import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from . import engine, guides, keep, model, reports, stages, views
from .guides import pretty
from .store import Ledger
from .values import date, require

DATABASE = Path(".venturetrail/project.db")


class Context:
    """The open project and how to print results."""

    def __init__(self, args, ledger):
        self.args, self.ledger = args, ledger
        self.project = engine.Project(ledger, base=Path.cwd())

    def say(self, text, data=None):
        print(pretty(data) if self.args.json and data is not None else text)


COMMANDS = {}


def command(name, summary, writes=False, offline=False):
    """Register a subcommand. `offline` commands never open a database."""
    def register(run):
        COMMANDS[name] = dict(run=run, help=summary, writes=writes, offline=offline, options=[])
        return run
    return register


def option(*names, **settings):
    def attach(run):
        spec = next(c for c in COMMANDS.values() if c["run"] is run)
        spec["options"].append((names, settings))
        return run
    return attach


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
    print(stages.next_step(ctx.args.step, ctx.ledger.rows()))


@option("step", **STAGE)
@command("template", "Print an empty record for a stage")
def template(ctx):
    print(pretty(stages.template(ctx.args.step, ctx.ledger.rows())))


@option("step", **STAGE)
@command("prompt", "Print the prompt for a stage with its inputs and guides")
def prompt(ctx):
    guides.audit()
    print(guides.prompt(ctx.args.step, ctx.ledger.rows()))


@option("file", help="JSON file, or - for standard input")
@command("save", "Save a completed stage record", writes=True)
def save(ctx):
    item = read_json(ctx.args.file)
    result = ctx.project.record_stage(item, request=ctx.args.request)
    print("Recorded revision", ctx.ledger.rows()[item["step"]]["id"])
    announce(result)


@command("report", "Print the stage-by-stage report")
def report(ctx):
    print(guides.report(ctx.ledger.rows()))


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
            f"Next: python3 vt.py {prefix}today", project)


@command("projects", "List the projects in this file")
def projects(ctx):
    found = ctx.ledger.projects()
    ctx.say("\n".join(f"{p['slug'].ljust(24)} {p['path'].ljust(10)} {p['name']}" for p in found) or
            "No projects yet. Start one with: python3 vt.py new \"My idea\"", found)


@command("today", "Show what needs a decision now")
def today(ctx):
    project = ctx.ledger.project()
    if not project:
        ctx.say("Nothing is recorded yet. Start with: python3 vt.py new \"My idea\"\n"
                "To look around first: python3 demo.py", dict(project=None, items=[], next=None))
        return
    rows, day = ctx.ledger.rows(), ctx.ledger.today()
    states = ctx.project.states(rows)
    items = views.today(rows, states, day)
    where, advice = stages.suggest(project["path"], rows, states)
    lines = [f"{project['name']} · {day}", ""]
    lines += [f"{n}. {i['title']} ({i['record']})\n   {i['why']}.\n   → {i['action']}" for n, i in enumerate(items, 1)]
    lines += [] if items else ["Nothing is waiting for a decision."]
    lines += ["", f"Next step: {where+'. ' if where else ''}{advice}"]
    ctx.say("\n".join(lines), dict(project=project, items=items, next=dict(record=where, advice=advice)))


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


@option("--as-of", metavar="DATE", help="only what was recorded by this day")
@option("words", nargs="+")
@command("search", "Search all recorded text")
def search(ctx):
    rows = ctx.ledger.rows(date(ctx.args.as_of) if ctx.args.as_of else None)
    hits = views.search(rows, ctx.project.states(rows), " ".join(ctx.args.words))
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
    top.add_argument("--db", type=Path, default=DATABASE, help="database file (default: %(default)s)")
    top.add_argument("--project", help="short name of the project, when the file holds several")
    top.add_argument("--json", action="store_true", help="print machine-readable results where available")
    top.add_argument("--request", help="a key that makes a repeated write safe")
    sub = top.add_subparsers(dest="cmd", required=True, metavar="COMMAND")
    for name, spec in COMMANDS.items():
        part = sub.add_parser(name, help=spec["help"], description=spec["help"])
        for names, settings in spec["options"]:
            part.add_argument(*names, **settings)
    return top


def execute(args):
    spec = COMMANDS[args.cmd]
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
    except (ValueError, OSError, sqlite3.Error) as error:
        print(f"VentureTrail: {error}", file=sys.stderr)
        return 1
