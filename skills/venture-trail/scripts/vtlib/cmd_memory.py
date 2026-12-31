"""Commands for what the project knows: remember, recall, people, facts, sharing and erasing."""
import sys

from . import embed, engine, insight, meaning, memory, runners
from .commands import command, group, option
from .values import date, require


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


# Search by meaning ------------------------------------------------------------------------

group("memory", "Connections, contradictions, origins, upkeep and context for a question")


def provider(ctx, name):
    """The provider a person named. None when its place needs consent that was not given, after saying what would go where."""
    choice = embed.chosen(name)
    require(choice, "Name a provider, such as --meaning model2vec, or set VENTURETRAIL_EMBED")
    found = meaning.pending(ctx.ledger, ctx.ledger.rows(), choice)
    if not found["here"] and not ctx.args.send:
        ctx.say(f"This would send the words of your question and the text of {found['records']} record(s), about {found['characters']} characters, to {found['to']}.\n"
                "Contact details and anything that looks like a key are left out. Nothing was sent. To send it, add --send", dict(found, sent=False))
        return None
    if not found["known"] and choice[0] in embed.LOCAL:
        print(f"{':'.join(choice)} runs on this computer. The model is downloaded once from huggingface.co, if it is not here yet.", file=sys.stderr)
    return choice


def by_meaning(ctx, words, name, limit=20, types=None, day=None):
    """Hits of the joined search, or None when nothing may be sent. The command `search --meaning` uses this too."""
    choice = provider(ctx, name)
    if choice is None:
        return None
    rows, states = ctx.project.past(day) if day else ctx.now()
    return meaning.find(ctx.ledger, rows, states, words, choice, limit, day or ctx.ledger.today(), types)


def looked_up(ctx, words, limit, types=None):
    """Hits with the provider a person named, or else with the word search."""
    if ctx.args.meaning is not None:
        return by_meaning(ctx, words, ctx.args.meaning, limit, types)
    return memory.find(*ctx.now(), words, limit, types, ctx.ledger.today())


def vectors_of(ctx):
    """Vectors of all records when a provider was named. The second value is False when nothing may be sent."""
    if ctx.args.meaning is None:
        return None, True
    choice = provider(ctx, ctx.args.meaning)
    return (meaning.index(ctx.ledger, ctx.ledger.rows(), choice), True) if choice else (None, False)


def with_meaning(run):
    run = option("--send", action="store_true", help="agree to send text to a provider that is not on this computer")(run)
    return option("--meaning", nargs="?", const="", metavar="PROVIDER", help="also compare meaning: model2vec, fastembed, ollama or openai. Without a name, VENTURETRAIL_EMBED")(run)


@option("--forget", action="store_true", help="delete them. They are made again when needed")
@command("memory vectors", "Show which vectors are kept for search by meaning, or delete them")
def vectors(ctx):
    project = ctx.ledger.project()
    require(project, "There is no project here yet")
    if ctx.args.forget:
        gone = meaning.forget(ctx.ledger.path, project["id"], None)
        ctx.say(f"Deleted {gone} vector(s).", dict(deleted=gone))
        return
    found = meaning.kept(ctx.ledger.path, project["id"])
    ctx.say("\n".join(f"{f['model']}: {f['vectors']} vector(s) of {f['records']} record(s){', texts were sent to '+f['away'] if f['away'] else ', made on this computer'}" for f in found)
            or "No vectors are kept.", dict(file=str(meaning.beside(ctx.ledger.path)), kept=found))


# Connections ------------------------------------------------------------------------------

def day_of(ctx):
    return date(ctx.args.as_of) if ctx.args.as_of else None


def at(ctx):
    return ctx.project.past(day_of(ctx)) if ctx.args.as_of else ctx.now()


@option("--as-of", metavar="DATE", help="as it was recorded and in force on that day")
@option("--steps", type=int, default=6, help="how far to look (default: 6)")
@option("other", help="a record or a name")
@option("one", help="a record or a name, such as PER-1 or \"Acme\"")
@command("memory path", "How two records, people or companies are connected")
def path(ctx):
    a, (rows, states) = ctx.args, at(ctx)
    require(1 <= a.steps <= 12, "Look 1 to 12 steps far")
    one, other = insight.pick(rows, a.one), insight.pick(rows, a.other)
    ways = insight.paths(rows, states, one, other, day_of(ctx) or ctx.ledger.today(), a.steps)
    ctx.say("\n\n".join("\n".join(insight.sentence(rows, e) for e in way) for way in ways) or f"No connection between {one} and {other} within {a.steps} steps.", ways)


@option("--as-of", metavar="DATE", help="as it was recorded and in force on that day")
@option("--steps", type=int, default=1, help="how far to look (default: 1)")
@option("record", help="a record or a name")
@command("memory near", "What a record is connected to, within some steps")
def near(ctx):
    a, (rows, states) = ctx.args, at(ctx)
    require(1 <= a.steps <= 6, "Look 1 to 6 steps far")
    found = insight.around(rows, states, insight.pick(rows, a.record), a.steps, day_of(ctx) or ctx.ledger.today())
    ctx.say("\n".join("   "*(f["distance"]-1)+insight.sentence(rows, f["edge"]) for f in found) or "Nothing is connected to it.", found)


@with_meaning
@command("memory suggest", "Connections that seem to be missing. Nothing is stored until you accept one")
def suggest(ctx):
    built, may = vectors_of(ctx)
    if may:
        rows, states = ctx.now()
        found = insight.suggestions(rows, states, built)
        ctx.say("\n".join(f"{insight.sentence(rows, s)}\n   {s['why']}. To accept: memory link {s['one']} {s['other']} --how \"{s['how']}\"   To refuse: memory refuse {s['one']} {s['other']}" for s in found)
                or "No suggestions.", found)


@option("--until", metavar="DATE")
@option("--since", metavar="DATE")
@option("--how", required=True, metavar="TEXT", help="how the first is connected to the second, such as \"competes with\"")
@option("other")
@option("one")
@command("memory link", "Accept or add a connection between two records", writes=True)
def link(ctx):
    from .cli import done  # pylint: disable=import-outside-toplevel
    a, rows = ctx.args, ctx.ledger.rows()
    done(ctx, insight.link(ctx.project, insight.pick(rows, a.one), insight.pick(rows, a.other), a.how, a.since, a.until, a.request), "Connected")


@option("--contradiction", action="store_true", help="these two do not contradict each other")
@option("other")
@option("one")
@command("memory refuse", "Remember that a suggested connection, or a suspected contradiction, is wrong", writes=True)
def refuse(ctx):
    from .cli import done  # pylint: disable=import-outside-toplevel
    a, rows = ctx.args, ctx.ledger.rows()
    done(ctx, insight.refuse(ctx.project, insight.pick(rows, a.one), insight.pick(rows, a.other), a.contradiction, a.request), "Noted")


# Contradictions and origins ---------------------------------------------------------------------

def clash_text(found):
    out = []
    for c in found:
        out.append(f"{' and '.join(c['records'])} may not both hold: {'; '.join(c['why'])}")
        out += [f"   {s['record']}: “{s['text']}” ({', '.join(filter(None, [s['date'] or 'no date', s['label'], 'from '+', '.join(s['origins']) if s['origins'] else 'no source named']))})" for s in c["sides"]]
        out += [f"   {c['by']} thinks: {c['opinion']['verdict']}. {c['opinion']['why']}"] if "opinion" in c else []
    return "\n".join(out)


@option("--model", help="which model the judge uses")
@option("--judge", choices=runners.RUNNERS, help="also ask a model for its opinion. Needs --send")
@with_meaning
@command("memory contradictions", "Find statements that may not both hold, beyond equal facts. Decides nothing")
def contradictions(ctx):
    built, may = vectors_of(ctx)
    if not may:
        return
    rows, states = ctx.now()
    found, note = insight.contradictions(rows, states, ctx.ledger.today(), built), ""
    if ctx.args.judge and found:
        some = found[:20]
        if ctx.args.send:
            found = insight.judge(some, ctx.args.judge, ctx.args.model)+found[20:]
        else:
            note = f"\n\nTo ask for an opinion, about {len(insight.judge_prompt(some))} characters go to {runners.goes_to(ctx.args.judge)}. Nothing was sent. To send it, add --send"
    text = clash_text(found) or "Nothing found. That does not prove there is none."
    ctx.say(text+("\n\nIf two of them can both hold: memory refuse A B --contradiction. If one is wrong, correct or withdraw it." if found else "")+note, found)


@option("record", help="a record or a name")
@command("memory sources", "Follow a statement back to its first sources, and see which of them are really one")
def sources(ctx):
    rows, states = ctx.now()
    key = insight.pick(rows, ctx.args.record)
    found = insight.lineage(rows, states, key)
    out = [f"{engine.title(rows[key])} ({key})"]
    out += [f"- {o['title']} ({o['record']}, {o['date'] or 'no date'}{', '+o['ref'] if o['ref'] else ''}{', simulated: no evidence' if o['simulated'] else ''}{', needs review' if o['state'] != 'current' else ''})\n   by way of {' → '.join(o['way'])}"
            for o in found["origins"]]
    out += [f"{' and '.join(s['records'])} are not independent. {s['why']}." for s in found["shared"]]
    out.append(f"{len(found['origins'])} first source(s), {found['independent']} independent." if found["origins"] else "No source is recorded for it.")
    ctx.say("\n".join(out), found)


# Upkeep ---------------------------------------------------------------------------------------

@with_meaning
@command("memory upkeep", "What is stale, unsupported, repeated, unconnected, expired or contradictory, and how to repair it")
def upkeep(ctx):
    built, may = vectors_of(ctx)
    if not may:
        return
    rows, states = ctx.now()
    found = insight.upkeep(rows, states, ctx.ledger.today(), built)
    parts = [("Needs another look", [f"{s['record']} {s['title']}: {'; '.join(s['why'])}" for s in found["stale"]]),
             ("Without support", [f"{s['record']} {s['title']} ({s['verdict']})" for s in found["unsupported"]]),
             ("Say the same", [" and ".join(d["records"]) for d in found["duplicates"]]),
             ("Used by nothing", [f"{o['record']} {o['title']}" for o in found["orphaned"]]),
             ("Expired facts", [f"{e['record']} {e['title']}, on {e['expires']}" for e in found["expired"]]),
             ("Cannot both hold", found["conflicts"]),
             ("May not both hold", [clash_text([c]) for c in found["contradictions"]]),
             ("Repairs. Each shows its effect first, and can be undone", [f"{p['do']}\n   {p['why']}" for p in found["proposals"]])]
    ctx.say("\n\n".join(f"{name}:\n"+"\n".join(f"- {i}" for i in items) for name, items in parts if items) or "Nothing needs care.", found)


@option("--confirm", metavar="CODE", help="apply it, using the code from the preview")
@option("keep", help="the record that stays")
@option("drop", help="the record that repeats it and is withdrawn")
@command("memory merge", "Join two records that say the same. Shows the effect first", writes=True)
def merge(ctx):
    from .cli import preview_or_apply  # pylint: disable=import-outside-toplevel
    a, rows = ctx.args, ctx.ledger.rows()
    if not a.confirm and not a.json and {a.drop, a.keep} <= set(rows):
        print(f"{a.drop}: {insight.said(rows[a.drop])}\n{a.keep}: {insight.said(rows[a.keep])}\n")
    preview_or_apply(ctx, lambda **o: insight.merge(ctx.project, a.drop, a.keep, **o))


@option("--confirm", metavar="CODE", help="apply it, using the code from the preview")
@option("record", help="a fact, such as FCT-1")
@command("memory close", "End an expired fact on the day it expired. Shows the effect first", writes=True)
def close(ctx):
    from .cli import preview_or_apply  # pylint: disable=import-outside-toplevel
    preview_or_apply(ctx, lambda **o: insight.close(ctx.project, ctx.args.record, **o))


# For a question ----------------------------------------------------------------------------------

@with_meaning
@option("--budget", type=int, default=2000, metavar="TOKENS", help="estimated size at most (default: 2000)")
@option("question", nargs="+")
@command("memory context", "Quotes from the records that matter for a question, within a budget, with what was left out")
def context(ctx):
    question = " ".join(ctx.args.question)
    found = looked_up(ctx, question, 40)
    if found is None:
        return
    rows, states = ctx.now()
    day = ctx.ledger.today()
    answer = insight.context(rows, states, question, found, ctx.args.budget, day, insight.contradictions(rows, states, day, limit=200, only=[h["record"] for h in found]))
    ctx.say(answer["text"], answer)


@with_meaning
@option("question", nargs="+")
@command("memory decisions", "Earlier decisions like a new question: reasons, what came of them and what has changed since")
def decisions(ctx):
    question = " ".join(ctx.args.question)
    found = looked_up(ctx, question, 5, ("decision", "decide"))
    if found is None:
        return
    rows, states = ctx.now()
    past = insight.earlier(rows, states, found, ctx.ledger.today())
    out = []
    for d in past:
        out.append(f"{d['date']}: {d['question']} → {d['choice']} ({d['record']}, {d['verdict']}){'  Only some words match' if d['weak'] else ''}\n   Because: {d['why']}"+(f"\n   Not chosen: {'; '.join(d['not_chosen'])}" if d["not_chosen"] else ""))
        out += [f"   What came of it ({o['record']}, {o['observed']}): expected {o['expected']}, got {o['actual']} ({o['result'].replace('_', ' ')})\n   Lesson: {o['lesson']}" for o in d["outcomes"]] or ["   No outcome is recorded."]
        out.append("   Changed since: "+"; ".join(d["changed"]) if d["changed"] else f"   The evidence it names has not changed: {', '.join(d['evidence'])}" if d["evidence"] else "   It names no evidence, so nothing can be said about changes.")
    ctx.say("\n".join(out) or "No earlier decision is like this.", past)
