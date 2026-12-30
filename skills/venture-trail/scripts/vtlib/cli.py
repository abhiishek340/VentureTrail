"""Command line. Reading never creates files. Corrections are previewed first."""
import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from . import engine, guides, keep, stages
from .guides import pretty
from .store import Ledger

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
        spec["options"].insert(0, (names, settings))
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
