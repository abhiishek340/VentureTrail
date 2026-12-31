"""Commands for the scripts that came with the imported skills."""
import argparse
import hashlib
from concurrent.futures import ThreadPoolExecutor

from . import evidence, tooling
from .commands import command, group, option
from .cmd_skills import say
from .values import require

group("tools", "Run the calculators and checkers that came with the skills")


@option("words", nargs="*", help="only tools of this skill, or with these words")
@command("tools list", "List them with what is known about each", offline=True)
def list_(ctx):
    wanted = [w.casefold() for w in ctx.args.words]
    found = [t for t in tooling.scripts().values() if not t["helper"] and all(w in f"{t['id']} {t['title']} {t['about']} {t['needs']}".casefold() for w in wanted)]
    say(ctx, "\n".join(f"{t['id'].ljust(58)} {t['status'].replace('_', ' ').lower().ljust(23)} {t['about']}" for t in found) or "No tool matches these words.",
        [{k: t[k] for k in ("id", "skill", "title", "about", "needs", "status", "problems")} for t in found])


@option("tool")
@command("tools show", "What one tool needs and gives, with an example to try", offline=True)
def show(ctx):
    t = tooling.get(ctx.args.tool)
    out = [f"{t['title']} ({t['id']})", t["about"], f"Needs: {t['needs']}" if t["needs"] else "", f"State: {tooling.STATUS[t['status']]}", *(f"Mind: {p}" for p in t["problems"])]
    if t["cases"]:
        out += ["", "Example with made-up data:", f"  tools try {t['id']}"]
    out += ["", tooling.run(t, ["--help"])["output"].strip()]
    say(ctx, "\n".join(o for i, o in enumerate(out) if o or i > 3), t)


@option("--case", type=int, default=1, metavar="N")
@option("tool")
@command("tools try", "Run one tool on its made-up example", offline=True)
def try_(ctx):
    t = tooling.get(ctx.args.tool)
    require(1 <= ctx.args.case <= len(t["cases"]), f"{t['id']} has {len(t['cases'])} examples")
    case = t["cases"][ctx.args.case-1]
    result = tooling.run(t, case.get("args", ()), case.get("files"), case.get("stdin"), outside=False)
    say(ctx, f"{case['why']}\n"+"".join(f"\n--- {n}\n{x if isinstance(x, str) else tooling.json.dumps(x, indent=1)}" for n, x in (case.get("files") or {}).items())
        + f"\n--- {t['id']} {' '.join(case.get('args', ()))}\n{result['output']}{result['trouble']}"+"".join(f"\n--- wrote {n}\n{x}" for n, x in result["made"].items()), dict(result, why=case["why"]))


@option("rest", nargs=argparse.REMAINDER, metavar="...", help="options and files for the tool itself, as shown by `tools show`")
@option("tool")
@option("--save", action="store_true", help="keep the result as a source in the project")
@option("--keep", metavar="FOLDER", help="copy files that the tool writes into this folder")
@command("tools run", "Run one tool on your own files. Options for `run` go before the tool's name", writes=False)
def run(ctx):
    t = tooling.get(ctx.args.tool)
    rest = ctx.args.rest[1:] if ctx.args.rest[:1] == ["--"] else ctx.args.rest
    result = tooling.run(t, rest, keep=ctx.args.keep)
    text = result["output"]+(("\n" if result["output"] else "")+result["trouble"] if result["trouble"] else "")
    if ctx.args.save:
        require(ctx.ledger.project(), "There is no project here yet. Start with: init NAME")
        require(result["code"] in (0, 1, 2) and result["output"].strip() and "It stopped with an error" not in result["trouble"], f"There is no result to keep. {text.strip()[-500:]}")
        done = keep_result(ctx.project, t, result)
        text += f"\nKept as {done.record}"
        result["record"] = done.record
    elif result["made"] and not ctx.args.keep:
        text += f"\nIt also wrote {', '.join(result['made'])}. To get them, add --keep FOLDER before the tool's name."
    ctx.say(text, result)
    return result["code"]


def keep_result(project, tool, result):
    """Store a result as a source that says what made it. Its numbers are only as good as the input."""
    text = f"# {tool['title']}\n\nMade by {tool['id']} with: {' '.join(result['args']) or 'no options'}\n\n{result['output'].strip()}\n"
    evidence.guard(text, tool["id"])
    code = hashlib.sha256(text.encode()).hexdigest()
    evidence.refuse_repeat(project, code, tool["id"])
    return project.add("source", dict(title=f"{tool['title']}: result", kind="document", ref=f"tool {tool['id']}", observed=project.ledger.today().isoformat(), quality="reported",
                                      limitation="A calculation. It is as good as the input it was given.", text=text, sha256=code), reason=f"Result of {tool['id']}")


@option("tools", nargs="*", help="default: all")
@command("tools test", "Run every made-up example and compare the results", offline=True)
def test(ctx):
    chosen = [tooling.get(k) for k in ctx.args.tools] or list(tooling.scripts().values())
    with ThreadPoolExecutor(4) as pool:
        found = dict(zip((t["id"] for t in chosen), pool.map(tooling.check, chosen)))
    wrong = {k: [dict(why=c["why"], differs=d) for c, d in v if d] for k, v in found.items()}
    wrong, cases = {k: v for k, v in wrong.items() if v}, sum(map(len, found.values()))
    say(ctx, "\n".join(f"{k}: {w['why']}\n"+"\n".join(f"  - {d}" for d in w["differs"]) for k, v in wrong.items() for w in v)
        + f"\n{len(chosen)} tools, {cases} examples, {sum(map(len, wrong.values()))} differ. {sum(not t['cases'] for t in chosen)} have no example.", dict(tools=len(chosen), cases=cases, wrong=wrong))
    return 1 if wrong else 0
