"""Commands for watching public places. Every request starts with a command a person gave, here or in their own scheduler."""
import datetime as dt
import sys
from pathlib import Path

from . import fetchers, runners, watch
from .commands import command, group, option
from .values import date, require

group("watch", "Follow public sources, see what is new and which records it may touch. Needs a network, and runs only when called")


def web_for(args, requests=60):
    return fetchers.Web(requests=getattr(args, "max_requests", None) or requests, seconds=60*(getattr(args, "max_minutes", None) or 5))


@option("--about", action="append", default=[], metavar="RECORD", help="a record this source is about, such as CMP-1")
@option("--ignore", action="append", default=[], metavar="TEXT", help="for a page: leave out lines that hold this text")
@option("--provider", choices=fetchers.PROVIDERS, help="for a search: who to ask. Needs its key in the environment and may cost money")
@option("--shorts", action="store_true", help="for YouTube: also list short videos")
@option("--least", type=int, metavar="N", help="for Hacker News, Bluesky and Mastodon: at least this many points or likes")
@option("--what", choices=("releases", "commits", "issues"), help="for GitHub (default: releases)")
@option("--every", choices=watch.EVERY, default="day")
@option("--name", help="a short name to show")
@option("--focus", metavar="TEXT", help='what you want from it and what not: "pricing, churn. Not: hiring"')
@option("target", help="; ".join(f"{k}: {v}" for k, v in fetchers.PLACES.items()))
@option("kind", choices=fetchers.KINDS, metavar="KIND", help=", ".join(fetchers.KINDS))
@command("watch add", "Add a source after reading it once. One that cannot be read is not added", writes=True)
def add(ctx):
    a = ctx.args
    fits = dict(what=("github",), least=("hn", "bluesky", "mastodon"), shorts=("youtube",), provider=("search",), ignore=watch.CHANGES)
    for name, kinds in fits.items():
        require(not getattr(a, name) or a.kind in kinds, f"--{name} is for: {', '.join(kinds)}")
    require(a.least is None or a.least >= 0, "--least cannot be negative")
    with watch.Box(ctx.ledger, writes=True) as box:
        key, newest, note = watch.add(box, web_for(a, 12), a.kind, a.target, a.name, a.focus, a.every, a.about, what=a.what, least=a.least, shorts=a.shorts or None, provider=a.provider, ignore=a.ignore)
    lines = [f"Added {key}. It could be read"+(". The newest now:" if newest else ".")]
    lines += [f"  {(i['published'] or 'no date')[:10]}  {i['title']}" for i in newest]
    lines += [f"  {note}"] if note else []
    ctx.say("\n".join(lines+["To read it: watch run"]), dict(id=key, newest=newest, note=note))


@option("text", nargs="*")
@command("watch focus", "Show or set what matters across all sources", writes=True)
def focus(ctx):
    with watch.Box(ctx.ledger, writes=bool(ctx.args.text)) as box:
        if ctx.args.text:
            box.set_focus(" ".join(ctx.args.text))
        found = box.focus()
    ctx.say(f"Focus: {found}" if found else 'No focus yet. Example: watch focus "booking software for cafes, no-shows. Not: hiring"', dict(focus=found))


@command("watch list", "Show the watched sources")
def list_(ctx):
    with watch.Box(ctx.ledger) as box:
        now = box.now()
        found = [dict({k: v for k, v in s.items() if k != "state"}, due=watch.is_due(s, now), last_ok=s["state"].get("last_ok"), error=s["state"].get("error")) for s in box.sources().values()]
    ctx.say("\n".join(f"{s['id']}\n    {s['target']} · every {s['every']} · last read {(s['last_ok'] or 'never')[:16]}{' · paused' if s['paused'] else ' · due' if s['due'] else ''}"
                      +(f"\n    focus: {s['focus']}" if s["focus"] else "")+(f"\n    last error: {s['error']}" if s["error"] else "") for s in found)
            or "Nothing is watched. Add something with: watch add feed ADDRESS --focus \"what you want from it\"", found)


@option("source")
@command("watch pause", "Leave a source out until you resume it", writes=True)
def pause(ctx):
    with watch.Box(ctx.ledger, writes=True) as box:
        watch.pause(box, ctx.args.source, True)
    ctx.say(f"{ctx.args.source} is paused.", dict(id=ctx.args.source, paused=True))


@option("source")
@command("watch resume", "Read a paused source again", writes=True)
def resume(ctx):
    with watch.Box(ctx.ledger, writes=True) as box:
        watch.pause(box, ctx.args.source, False)
    ctx.say(f"{ctx.args.source} is read again.", dict(id=ctx.args.source, paused=False))


@option("--forget", action="store_true", help="also delete its past items. Digest files and records you kept stay")
@option("source")
@command("watch remove", "Stop watching a source", writes=True)
def remove(ctx):
    with watch.Box(ctx.ledger, writes=True) as box:
        gone = watch.remove(box, ctx.args.source, ctx.args.forget)
    ctx.say(f"Removed {ctx.args.source}."+(f" {gone} past items were deleted." if ctx.args.forget else " Its past items stay in the archive."), dict(id=ctx.args.source, forgotten=gone))


@option("--usd", type=float, metavar="N", help="with --score-with claude: the most this may cost")
@option("--model", help="with --score-with: which model")
@option("--score-with", choices=runners.RUNNERS, metavar="NAME", help=f"let a model score the new items: {', '.join(runners.RUNNERS)}. Sends titles, excerpts, your focus and the titles of open records")
@option("--max-items", type=int, default=watch.CAP, metavar="N", help="new items per source (default: %(default)s). The rest waits")
@option("--max-minutes", type=float, metavar="N", help="default: 5")
@option("--max-requests", type=int, metavar="N", help="default: 60")
@option("--dry-run", action="store_true", help="read the sources and show what is new, but save nothing")
@option("--all", action="store_true", help="also those that are not due")
@option("source", nargs="*", help="only these, due or not")
@command("watch run", "Read the sources that are due and write one digest", writes=True)
def run(ctx):
    a = ctx.args
    require(a.max_items > 0 and (a.max_requests is None or a.max_requests > 0) and (a.max_minutes is None or a.max_minutes > 0), "Limits must be more than zero")
    require(not (a.dry_run and a.score_with), "A dry run does not ask a model")
    require(not (a.model or a.usd) or a.score_with, "--model and --usd belong to --score-with")
    with watch.Box(ctx.ledger, writes=True) as box:
        require(box.sources(), "Nothing is watched. Add something with: watch add feed ADDRESS")
        made = watch.run(box, web_for(a), a.source, a.all, a.dry_run, a.max_items)
        late = watch.write_digests(box, ctx.project) if not made else []
        if not made:
            ctx.say("Nothing is due. To read everything now: watch run --all"+"".join(f"\nWrote {p}" for p in late), dict(due=0, files=[str(p) for p in late]))
            return
        told = None
        if a.score_with:
            if not a.json:
                print(f"Sending the new items to {runners.goes_to(a.score_with)}", file=sys.stderr)
            told = watch.judge(box, made, a.score_with, a.model, a.usd)
        files = [] if a.dry_run else [str(p) for p in watch.write_digests(box, ctx.project)]
        found = made["found"] if a.dry_run else box.items("run=?", made["n"])
        listed = sorted((i for i in found if not i.get("same_as") and i["score"] >= watch.SHOWN), key=lambda i: (-i["score"], i["n"]))
        failed = {k: r for k, r in made["sources"].items() if r["status"] != "ok"}
        out = [f"{len(made['sources'])-len(failed)} of {len(made['sources'])} sources read with {made['requests']} requests to {', '.join(made['hosts']) or 'nobody'}. {sum(not i.get('same_as') for i in found)} new, {sum(bool(i.get('same_as')) for i in found)} repeated."]
        out += [f"  {i['n']}. [{i['score']}] {i['title']}\n      {'; '.join(i['reasons'])}" for i in listed[:10]]
        out += [f"  and {len(listed)-10} more in the digest"] if len(listed) > 10 else []
        out += [f"  {k}: {r['note']}" for k, r in failed.items()]
        out += [told] if told else []
        out += ["Dry run: nothing was saved, and the numbers are not final."] if a.dry_run else [f"Wrote {f}" for f in files]
        ctx.say("\n".join(out), dict(run=None if a.dry_run else made["n"], dry_run=a.dry_run, sources=made["sources"], requests=made["requests"], hosts=made["hosts"], items=found, files=files, model=told))
        return


@option("--find", metavar="WORDS", help="search all past items")
@option("--list", action="store_true", help="list past digests")
@option("which", nargs="?", help="a run number, a day such as 2027-01-31, or week. Default: the latest")
@command("watch digest", "Show a digest, or search the past ones")
def digest(ctx):
    a = ctx.args
    with watch.Box(ctx.ledger) as box:
        runs = box.runs()
        if a.find:
            found = watch.archive(box, a.find)
            ctx.say("\n".join(f"{i['n']}. {i['found'][:10]} [{i['score']}] {i['title']}\n    {i['url']}"+(f" · {i['record']}" if i.get("record") else "") for i in found[:30]) or "No past item holds these words.", found)
            return
        require(runs, "No digest yet. To make one: watch run")
        if a.list:
            ctx.say("\n".join(f"{n}  {r['at'][:16].replace('T', ' ')} UTC  {len(r['items'])} items  {r['file'] or 'not written yet'}" for n, r in runs.items()), list(runs.values()))
            return
        if a.which == "week":
            first = (box.now()-dt.timedelta(days=7)).date().isoformat()
            chosen = [r for r in runs.values() if r["at"][:10] >= first]
        elif a.which and a.which.isdigit():
            chosen = [runs[int(a.which)]] if int(a.which) in runs else []
        elif a.which:
            chosen = [r for r in runs.values() if r["at"][:10] == date(a.which).isoformat()]
        else:
            chosen = [list(runs.values())[-1]]
        require(chosen, "There is no digest for that. `watch digest --list` shows them")
        ctx.say("\n".join(watch.digest(box, ctx.project, r) for r in chosen).rstrip(), [dict(r, items=box.items("run=?", r["n"])) for r in chosen])


@option("--offline", action="store_true", help="do not open the page to check the words")
@option("--quote", metavar="TEXT", help="with one item: the exact words to keep")
@option("--contradicts", action="append", default=[], metavar="RECORD", help="with one item: a claim, assumption or fact that it speaks against")
@option("--supports", action="append", default=[], metavar="RECORD", help="with one item: a claim, assumption or fact that it speaks for")
@option("item", nargs="+", type=int, metavar="NUMBER")
@command("watch promote", "Keep items as source records. They count for or against a claim only if you say so", writes=True)
def promote(ctx):
    a = ctx.args
    require(len(a.item) == 1 or not (a.supports or a.contradicts or a.quote), "Give one item at a time with --supports, --contradicts or --quote")
    made, web = [], web_for(a, 20)
    with watch.Box(ctx.ledger, writes=True) as box:
        for n in dict.fromkeys(a.item):
            box.item(n)
        for n in dict.fromkeys(a.item):
            made.append(watch.promote(box, ctx.project, web, n, a.supports, a.contradicts, a.quote, a.offline))
    ctx.say("\n".join(f"Item {m['item']} is now {m['record']}. {m['limitation']}"+(f"\n  Linked to {', '.join(m['linked'])}" if m["linked"] else f"\n  Not linked to anything. To say what it shows: correct CLM-1 --link supports:{m['record']} --reason \"...\"")
                      +(f"\n  Needs review now: {', '.join(m['reopened'])}" if m["reopened"] else "") for m in made), made)


@option("--days", type=int, default=14, help="items of the last days (default: %(default)s)")
@option("item", nargs="*", type=int, metavar="NUMBER")
@command("watch suggest", "Which records recent items may touch, and which decisions may need another look. Changes nothing")
def suggest(ctx):
    a = ctx.args
    with watch.Box(ctx.ledger) as box:
        since = watch.stamp(box.now()-dt.timedelta(days=a.days))
        items = [box.item(n) for n in a.item] or [i for i in box.items() if not i.get("same_as") and i["score"] >= watch.SHOWN and i["found"] >= since]
        found = watch.suggest(ctx.project, items, box.sources())
    out = []
    for i in found["items"]:
        out += [f"{i['n']}. {i['title']}"]+[f"    {r['record']} ({r['type']}) {r['title']}\n        {r['why']}" for r in i["records"]]
    out += ["", "Decisions that may need another look:"]+[f"    {d['record']} {d['title']}\n        {d['why']}" for d in found["decisions"]] if found["decisions"] else []
    out += ["", "Matched by words, so this can be wrong. Nothing was changed. To use an item: watch promote NUMBER --supports CLM-1 (or --contradicts)"] if out else []
    ctx.say("\n".join(out).strip() or "No recent item seems to touch a record.", found)


@option("--limit", type=int, default=20, help="at most this many, the longest unchecked first (default: %(default)s)")
@option("record", nargs="*")
@command("watch verify", "Check whether the quoted words of web sources still stand at their address", writes=True)
def verify(ctx):
    a = ctx.args
    require(a.limit > 0, "--limit must be more than zero")
    with watch.Box(ctx.ledger, writes=True) as box:
        found, left = watch.verify(box, ctx.project, web_for(a, 80), a.record, a.limit)
    ctx.say("\n".join(f"{f['record'].ljust(8)} {f['state'].ljust(12)} {f['title']}"+(f"\n{' '*22}{f['why']}" if f["why"] else "")+(f"\n{' '*22}used by {', '.join(f['used_by'])}" if f["used_by"] and f["state"] != "found" else "") for f in found)
            +(f"\n{left} more were not checked." if left and not a.record else "") if found else "No source has both a web address and quoted text.", found)


@option("--all", action="store_true", help="also what is still fresh")
@command("watch freshness", "How old the evidence is for its kind, and what is getting old")
def freshness(ctx):
    with watch.Box(ctx.ledger) as box:
        found = watch.freshness(ctx.ledger.rows(), ctx.ledger.today(), box.checks())
    shown = [f for f in found if ctx.args.all or f["state"] != "fresh" or f["quote"] in ("changed", "gone")]
    ctx.say("\n".join(f"{f['record'].ljust(8)} {f['state'].ljust(12)} {f['days']} days, {f['kind']} is looked at again after {f['limit']} · {f['title']}"+(f" · quote {f['quote']}" if f["quote"] else "")+(f" · used by {', '.join(f['used_by'])}" if f["used_by"] else "")
                      for f in shown) or f"All {len(found)} dated pieces of evidence are fresh for their kind.", found)


@option("--test", action="store_true", help="also read every source once, without saving")
@command("watch doctor", "Show how each source is doing, its last success and its last error")
def doctor(ctx):
    with watch.Box(ctx.ledger) as box:
        found, sources = watch.doctor(box), box.sources()
        web = web_for(ctx.args)
        for f in found if ctx.args.test else ():
            _, error = watch.look(web, sources[f["id"]], {}, watch.stamp(box.now()-dt.timedelta(days=watch.FIRST_DAYS)))
            f["test"] = str(error) if error else "could be read"
    out = []
    for f in found:
        out.append(f"{f['id']}  {f['status']} · last success {(f['last_ok'] or 'never')[:16]} · {f['items_30_days']} items and {f['kept_30_days']} kept in 30 days")
        out += [f"    last error: {f['error']}"] if f["error"] else []
        out += [f"    not asked again before {f['not_before'][:16]} UTC"] if f["not_before"] else []
        out += [f"    now: {f['test']}"] if "test" in f else []
        out += [f"    {t}" for t in f["advice"]]
    ctx.say("\n".join(out) or "Nothing is watched.", found)


@option("--system", choices=("launchd", "cron", "windows"), help="default: this computer's")
@option("--at", default="07:00", metavar="HH:MM")
@command("watch schedule", "Show the entry for your own scheduler. Installs nothing")
def schedule(ctx):
    a = ctx.args
    with watch.Box(ctx.ledger) as box:
        print(watch.schedule(Path.cwd(), Path(sys.argv[0]).resolve(), Path(a.db).resolve(), box.slug, a.at, a.system))
