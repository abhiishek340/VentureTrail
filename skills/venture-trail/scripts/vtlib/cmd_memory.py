"""Commands for what the project knows: remember, recall, people, facts, sharing and erasing."""
from . import memory
from .commands import command, option
from .values import require


@option("--link", action="append", default=[], metavar="LINK", help="evidence for it, such as supports:SRC-1")
@option("--origin", choices=("stated", "observed", "external", "inferred", "predicted"), default="stated", help="how it is known (default: stated)")
@option("--since", metavar="DATE", help="for a fact: when it became true")
@option("--applies-to", metavar="TEXT", help="for a lesson: when it matters")
@option("--kind", choices=("fact", "lesson", "preference", "event", "constraint", "goal"), help="default: worked out from the text")
@option("text", nargs="+", help='a statement, or for a fact: "Subject | attribute | value"')
@command("remember", "Keep a fact, lesson, preference, goal, limit or event", writes=True)
def remember(ctx):
    from .cli import done, parse_link
    a = ctx.args
    kind, data = memory.reading(" ".join(a.text), a.kind, a.origin, a.since, a.applies_to, ctx.ledger.today().isoformat())
    done(ctx, ctx.project.add(kind, data, [parse_link(t) for t in a.link], reason=f"Remember a {kind}", request=a.request), f"Remembered as a {kind}:")
    rows = ctx.ledger.rows()
    for clash in memory.conflicts(rows, ctx.project.states(rows), ctx.ledger.today()) if kind == "fact" and not a.json else ():
        print("These cannot both hold:", clash["text"])


@option("question", nargs="+")
@command("recall", "Ask what was decided, why, what changed, what depends on something, or what was learned")
def recall(ctx):
    shared = memory.shared_records(ctx.ledger) if ctx.ledger.project() else ()
    answer = memory.recall(ctx.project, " ".join(ctx.args.question), shared)
    ctx.say("\n".join(answer["lines"]+answer["gaps"]), answer)


@command("facts", "Show what is known, since when, and what has been replaced")
def facts(ctx):
    rows, states = ctx.now()
    lines = memory.fact_lines(rows, states, ctx.ledger.today())
    out = []
    for line in lines:
        out.append(f"{line['subject']} · {line['attribute']}"+(f" ({line['unit']})" if line["unit"] else ""))
        for v in line["values"]:
            when = f"{v['since'] or 'no date'} to {v['until']}" if v["until"] else f"since {v['since']}" if v["since"] else "no date"
            out.append(f"   {v['value']}  {when}  {v['phase']}  {v['record']} {memory.LABELS[v['origin']].casefold()}")
    ctx.say("\n".join(out) or "No facts yet. Example: remember \"Acme | plan | Pro\" --since 2026-01-05", lines)


@command("conflicts", "List facts that cannot both hold and records that may be duplicates")
def conflicts(ctx):
    rows, states = ctx.now()
    clash, same, near = memory.conflicts(rows, states, ctx.ledger.today()), memory.duplicates(rows), memory.restatements(rows)
    out = [c["text"] for c in clash]
    out += [f"{d['names'][0]} ({d['records'][0]}) and {d['names'][1]} ({d['records'][1]}) may be the same. {d['why']}.\n"
            f"   If so: same {d['records'][1]} {d['records'][0]}. If not: different {d['records'][0]} {d['records'][1]}" for d in same]
    out += [f"{' and '.join(n['records'])} say almost the same thing" for n in near]
    ctx.say("\n".join(out) or "No conflicts and no likely duplicates.", dict(conflicts=clash, duplicates=same, restatements=near))


@option("other", help="the record to keep, such as PER-1")
@option("record", help="the record that is the same, such as PER-2")
@command("same", "Treat two people, companies or products as one. Can be undone", writes=True)
def same(ctx):
    from .cli import done
    a, rows = ctx.args, ctx.ledger.rows()
    ctx.project.get(a.record, rows)
    target = memory.canonical(rows, ctx.project.get(a.other, rows)["record"])
    require(rows[a.record]["type"] in memory.ENTITIES, f"{a.record} is not a person, company or product")
    require(target != memory.canonical(rows, a.record), f"{a.record} and {a.other} are one already")
    done(ctx, ctx.project.update(memory.canonical(rows, a.record), {"same_as": target}, f"{a.record} is the same as {a.other}", request=a.request), "Joined")


@option("other")
@option("record")
@command("different", "Remember that two similar records are not the same", writes=True)
def different(ctx):
    from .cli import done
    a, rows = ctx.args, ctx.ledger.rows()
    ctx.project.get(a.other, rows)
    known = ctx.project.get(a.record, rows)["data"].get("different_from") or []
    require(rows[a.record]["type"] in memory.ENTITIES, f"{a.record} is not a person, company or product")
    done(ctx, ctx.project.update(a.record, {"different_from": sorted({*known, a.other})}, f"{a.record} is not {a.other}", request=a.request), "Noted")


@option("--reason", required=True)
@option("record")
@command("share", "Let the other projects in this file read one record", writes=True)
def share(ctx):
    from .cli import done
    done(ctx, ctx.project.share(ctx.args.record, ctx.args.reason, ctx.args.request), "Shared")


@option("--reason", required=True)
@option("record")
@command("unshare", "Stop sharing a record", writes=True)
def unshare(ctx):
    from .cli import done
    done(ctx, ctx.project.unshare(ctx.args.record, ctx.args.reason, ctx.args.request), "No longer shared")


@option("--confirm", metavar="CODE", help="erase it for good, using the code from the preview")
@option("record")
@command("erase", "Remove a record's content for good. `withdraw` keeps it in the history", writes=True)
def erase(ctx):
    a = ctx.args
    if a.confirm:
        plan = memory.erase(ctx.ledger, a.record, a.confirm)
        ctx.say(f"Erased {plan['revisions']} revision(s) of {a.record}. This cannot be undone.", plan)
        return
    plan = memory.erase_plan(ctx.ledger, a.record)
    out = [f"This removes the content of {a.record} from all {plan['revisions']} revision(s) for good. It cannot be undone.",
           "Records that used it will need review: "+(", ".join(plan["used_by"]) or "none")]
    out += [f"First erase {', '.join(plan['copies'])}, even if withdrawn: they took values from it."] if plan["copies"] else []
    out += [f"These repeat its number or wording and stay as they are: {', '.join(plan['mentioned'])}. Read them, and correct or erase them if needed."] if plan["mentioned"] else []
    out += [f"What these steps say about it is erased too: {', '.join(plan['steps'])}."] if plan["steps"] else []
    out += [f"These were made from such steps and may reword it: {', '.join(plan['later'])}. Read them, and erase them if needed."] if plan["later"] else []
    out += ["VentureTrail cannot reach: "+"; ".join(plan["beyond"])+".", f"\nNothing is erased yet. To go on: erase {a.record} --confirm {plan['code']}"]
    ctx.say("\n".join(out), plan)
