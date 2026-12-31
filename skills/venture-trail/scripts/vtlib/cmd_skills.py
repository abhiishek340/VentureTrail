"""Commands for the skill catalog and for choosing skills from a request."""
import sys
from pathlib import Path

from . import catalog, choose, router, runners
from .choose import brief
from .commands import command, group, option
from .values import require

group("skills", "Find, check, switch, copy and write skills")


def say(ctx, text, data):
    from .guides import pretty
    print(pretty(data) if ctx.args.json else text)


def short(entry):
    return f"{entry['id'].ljust(34)} {entry['summary']}"+("" if entry.get("enabled", True) else "  [off]")


@option("--brief", action="store_true", help="every skill on one short line, for an assistant to choose from")
@option("--all", action="store_true", help="also those that are switched off")
@option("category", nargs="?", help="only one category")
@command("skills list", "List categories, or the skills of one", offline=True)
def list_(ctx):
    entries = catalog.load(everything=ctx.args.all)
    if ctx.args.brief:
        print(brief(entries))
        return
    if ctx.args.category:
        require(ctx.args.category in catalog.CATEGORIES, f"No category {ctx.args.category!r}. Run `skills list` to see them")
        found = [e for e in entries.values() if e["category"] == ctx.args.category]
        say(ctx, "\n".join(map(short, found)) or "No skills in this category", found)
        return
    counts = {c: sum(e["category"] == c for e in entries.values()) for c in catalog.CATEGORIES}
    say(ctx, "\n".join(f"{c.ljust(26)} {str(n).rjust(3)}  {catalog.CATEGORIES[c]}" for c, n in counts.items() if n)
        + f"\n\n{len(entries)} skills. See one category with: skills list CATEGORY", dict(total=len(entries), categories=counts))


@option("words", nargs="+")
@command("skills search", "Find skills by words", offline=True)
def search(ctx):
    entries = catalog.load()
    found = [dict(f, summary=entries[f["id"]]["summary"]) for f in router.Index(entries).search(" ".join(ctx.args.words), 12)]
    say(ctx, "\n".join(f"{f['id'].ljust(34)} {f['summary']}" for f in found) or "No skill matches these words.", found)


@option("--full", action="store_true", help="print the instructions as well")
@option("skill")
@command("skills inspect", "Show what a skill needs, does and produces, and where it came from", offline=True)
def inspect(ctx):
    entry = catalog.get(ctx.args.skill)
    out = [f"{entry['name']} ({entry['id']} {entry['version']}, {catalog.CATEGORIES.get(entry['category'], entry['category'])})", entry["summary"]]
    for field, name in (("use_when", "Use when"), ("not_when", "Not when"), ("inputs", "Needs"), ("optional", "Helpful"), ("outputs", "Gives"),
                        ("permissions", "Has to be allowed to"), ("caveats", "Mind"), ("related", "Related")):
        if entry.get(field):
            out.append(f"\n{name}:\n"+"\n".join(f"  - {str(v).replace('_', ' ') if field == 'permissions' else v}" for v in entry[field]))
    if entry.get("source"):
        out.append(f"\nFrom {entry['source']['repo']} at {entry['source']['commit'][:12]}, {entry['source']['license']}, {entry['source']['copyright']}")
    out.append(f"\nFiles: {entry['folder']}")
    if ctx.args.full:
        out.append("\n"+(Path(entry["folder"])/"SKILL.md").read_text(encoding="utf-8"))
    say(ctx, "\n".join(out), entry)


def why(found, entry):
    """The reasons for one candidate, in a few short lines."""
    lines = [entry["summary"]]
    if found.get("reason"):
        lines.append(f"the model says: {found['reason']}")
    if found.get("because"):
        lines.append(f"words: {', '.join(found['because'])}")
    if found.get("concepts"):
        lines.append("about: "+", ".join(f"{concept} ({text})" for concept, text in list(found["concepts"].items())[:4]))
    if found.get("like"):
        lines.append(f"close to: \"{found['like']}\"")
    if "meaning" in found:
        lines.append(f"similar in meaning: {found['meaning']:.2f}")
    if found.get("part", "whole request") != "whole request":
        lines.append(f"for the part: {found['part']}")
    return f"{found['id'].ljust(34)} {lines[0]}"+"".join(f"\n{' '*35}{line}" for line in lines[1:])


@option("--offline", action="store_true", help="ask no model, even when VENTURETRAIL_ROUTER names one")
@option("--embed", metavar="PROVIDER", help="also compare meaning with vectors: model2vec or fastembed on this computer, ollama or openai. Default: VENTURETRAIL_EMBED")
@option("--model", help="the model for --with, for example haiku")
@option("--with", dest="runner", choices=runners.RUNNERS, help="let a model choose. Sends the request and the short list of skills. Default: VENTURETRAIL_ROUTER, for example claude:haiku")
@option("request", nargs="+")
@command("skills recommend", "Choose skills for a request in plain words, and say why", offline=True)
def recommend(ctx):
    args, entries = ctx.args, catalog.load()
    runner, model = choose.asked_for(args.runner, args.model, args.offline)
    found = choose.choose(" ".join(args.request), entries, near=None if args.offline else choose.embed.chosen(args.embed), runner=runner, model=model, tell=lambda text: print(text, file=sys.stderr))
    out = [why(f, entries[f["id"]]) for f in found["skills"]]
    if found.get("guesses"):
        out.append("Less likely:" if out else "Not sure. These are guesses:")
        out += [why(f, entries[f["id"]]) for f in found["guesses"]]
    if found["note"]:
        out.append(found["note"])
    if found.get("missing"):
        out.append("It would help to know: "+"; ".join(found["missing"]))
    if found.get("usage"):
        out.append(choose.spent(found))
    say(ctx, "\n".join(out), found)


@option("--erase", metavar="NUMBER", help="erase one by its number in the list, or: all")
@option("--list", action="store_true", help="show what was said so far in this folder")
@option("--wrong", action="append", default=[], metavar="SKILL", help="a skill that did not fit. Can be given again")
@option("--right", action="append", default=[], metavar="SKILL", help="the skill that fits. Can be given again")
@option("request", nargs="*")
@command("skills feedback", "Say which skill was right or wrong for a request. Kept only in this folder, and used for similar requests", offline=True)
def feedback(ctx):
    args = ctx.args
    require(bool(args.request)+args.list+bool(args.erase) == 1, "Give a request with --right or --wrong, or use --list, or --erase NUMBER")
    if args.list:
        rows = choose.feedback()
        say(ctx, "\n".join(f"{n}. {r['request']}\n   "+", ".join([f"right: {k}" for k in r.get("right", ())]+[f"wrong: {k}" for k in r.get("wrong", ())]) for n, r in enumerate(rows, 1)) or "Nothing was said yet.", rows)
    elif args.erase:
        gone = choose.forget(args.erase)
        say(ctx, f"Erased {gone}.", dict(erased=gone))
    else:
        row = choose.learn(" ".join(args.request), args.right, args.wrong, catalog.load())
        say(ctx, f"Noted in {choose.FEEDBACK}. Similar requests now lean this way.", row)


@option("skill", nargs="*", help="default: all")
@command("skills validate", "Check skills for missing parts, broken links, clashes and changed files", offline=True)
def validate(ctx):
    found = catalog.validate(only=ctx.args.skill or None)
    checked = len(ctx.args.skill or catalog.load(everything=True))
    say(ctx, "\n".join(f"{k}\n"+"\n".join(f"  - {p}" for p in v) for k, v in found.items()) or f"{checked} skills checked, no problems", found)
    return 1 if found else 0


@option("names", nargs="+", metavar="SKILL_OR_CATEGORY")
@command("skills enable", "Offer a skill or category again in this folder", offline=True)
def enable(ctx):
    off = catalog.switch(ctx.args.names, True)
    say(ctx, f"On: {', '.join(ctx.args.names)}. Still off: {', '.join(off) or 'none'}", dict(off=off))


@option("names", nargs="+", metavar="SKILL_OR_CATEGORY")
@command("skills disable", "Stop offering a skill or category in this folder", offline=True)
def disable(ctx):
    off = catalog.switch(ctx.args.names, False)
    say(ctx, f"Off in this folder: {', '.join(off)}", dict(off=off))


@option("skill", nargs="*", help="default: all")
@command("skills test", "Check that example requests lead to each skill, and that its files are sound", offline=True)
def test(ctx):
    entries = catalog.load(everything=True)
    names = ctx.args.skill or list(entries)
    found = catalog.validate(only=names)
    cases = []
    for name in names:
        entry = catalog.get(name)
        cases += [dict(ask=ask, want=[name]) for ask in entry["asks"]]
    result = router.score(cases, entries)
    say(ctx, f"{len(names)} skills, {len(cases)} example requests: {result['third']:.0%} lead to the skill among the first three, {result['first']:.0%} as the first.\n"
        + "\n".join(f"  {m['want'][0]}: \"{m['ask']}\" led to {', '.join(m['got']) or 'nothing'}" for m in result["misses"][:20])
        + "".join(f"\n{k}: {'; '.join(v)}" for k, v in found.items()), dict(result, problems=found))
    return 1 if found or (ctx.args.skill and result["misses"]) else 0


@option("--summary", required=True, help="one sentence: what the person gets")
@option("--category", required=True, metavar="CATEGORY")
@option("skill", help="lower-case words joined by hyphens")
@command("skills create", "Start a skill of your own in this folder", offline=True)
def create(ctx):
    folder = catalog.create(ctx.args.skill, ctx.args.category, ctx.args.summary)
    say(ctx, f"Started {folder}\nFill in SKILL.md and skill.json, then run: skills test {ctx.args.skill}\nIt is already found by `skills search` in this folder.", dict(folder=str(folder)))


@option("--to", type=Path, required=True, metavar="FOLDER", help=".claude/skills or .agents/skills, for example")
@option("names", nargs="+", metavar="SKILL_OR_CATEGORY")
@command("skills add", "Copy skills, or one whole category, into an assistant's skills folder", offline=True)
def add(ctx):
    done = catalog.copy_to(ctx.args.names, ctx.args.to)
    say(ctx, f"Copied {len(done['copied'])}: {', '.join(done['copied']) or 'none'}"
        + (f"\nLeft alone, because they were edited or not copied by VentureTrail: {', '.join(done['kept'])}" if done["kept"] else ""), done)


@option("--in", dest="folder", type=Path, required=True, metavar="FOLDER", help="the folder given to `skills add`")
@command("skills update", "Bring copied skills up to date with this catalog. Edited ones are left alone", offline=True)
def update(ctx):
    done = catalog.refresh(ctx.args.folder)
    say(ctx, f"Updated: {', '.join(done['copied']) or 'none'}. Already current: {len(done['current'])}."
        + (f" Edited, left alone: {', '.join(done['kept'])}" if done["kept"] else ""), done)


@option("--from", dest="folder", type=Path, required=True, metavar="FOLDER")
@option("names", nargs="*", metavar="SKILL", help="default: all that were copied")
@command("skills drop", "Remove copied skills from an assistant's folder. Edited ones stay", offline=True)
def drop(ctx):
    done = catalog.take_away(ctx.args.names, ctx.args.folder)
    say(ctx, f"Removed: {', '.join(done['removed']) or 'none'}."+(f" Edited, so they stay: {', '.join(done['kept'])}" if done["kept"] else ""), done)
