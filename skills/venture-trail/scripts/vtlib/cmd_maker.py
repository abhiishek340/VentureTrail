"""Commands for everyday helpers: build minutes, sharing text, domains, money, slides, transcripts, notes and more."""
from pathlib import Path
import sys

from .cmd_skills import say
from .commands import command, group, option
from .maker import books, cash, ci, deck, dispute, domain, ingest, loops, media, money, notes, openpost, page, paste, posts, skillwork, thinking, write_new
from .values import require

group("ci", "Find wasted minutes and risks in GitHub Actions")


def grid(rows, heads):
    """Rows as a plain table with aligned columns. Numbers go to the right."""
    rows = [[("" if c is None else f"{c:,}" if isinstance(c, (int, float)) and not isinstance(c, bool) else str(c)) for c in r] for r in rows]
    wide = [max(len(str(r[i])) for r in [heads]+rows) for i in range(len(heads))]
    right = [bool(rows) and all(r[i].replace(",", "").replace(".", "").replace("-", "").isdigit() or not r[i] for r in rows) for i in range(len(heads))]
    return "\n".join("  ".join(c.rjust(w) if n else c.ljust(w) for c, w, n in zip(r, wide, right)).rstrip() for r in [heads]+rows)


def text_of(name):
    """Text from a file, or from what is piped in when the name is -."""
    from .evidence import decode, read_file
    return decode(sys.stdin.buffer.read(2_000_001), "The input")[0] if name == "-" else read_file(name)[0]


@option("folder", nargs="?", default=".", help="the repository, this folder if left out")
@command("ci check", "Check the workflow files of a local repository, without the network", offline=True)
def ci_check(ctx):
    found = ci.check(ctx.args.folder)
    out = [f"{len(found['files'])} workflow files, {len(found['findings'])} findings"]
    for f in found["findings"]:
        out.append(f"\n{f['level'].upper()}  {f['file']}  {f['where']}  [{f['rule']}]\n  {f['what']}\n  Write: "+f["fix"].replace("\n", "\n         "))
    if found["schedules"]:
        out.append("\nSchedules\n"+grid([[s["runs_per_month"], s["cron"], s["file"]] for s in found["schedules"]], ["runs a month", "cron", "file"]))
    say(ctx, "\n".join(out), found)
    return 1 if any(f["level"] == "high" for f in found["findings"]) else 0


@option("--runs", type=int, default=30, help="read at most this many runs (30)")
@option("--days", type=int, default=30, help="look back this many days (30)")
@option("repository", help="owner/name")
@command("ci audit", "Measure build minutes of a GitHub repository. Reads api.github.com through the signed-in gh program", offline=True)
def ci_audit(ctx):
    a = ci.audit(ctx.args.repository, ctx.args.days, ctx.args.runs)
    part = "" if a["runs_read"] == a["runs_in_period"] else f" Only the newest {a['runs_read']} of {a['runs_in_period']} runs were read, so this is not a monthly total."
    out = [f"{a['repository']}: {a['minutes']:,} counted minutes in {a['runs_read']} runs, {a['lost_to_rounding']:,} of them from rounding each job up"
           + (f", {a['macos_minutes']:,} on macOS" if a["macos_minutes"] else "")+"."+part, "Public repositories do not pay for standard runners. Seconds below are averages; setup is judged by step names.", "",
           grid([[j["billed"], j["jobs"], j["queue"], j["setup"], j["work"], j["failed"], j["name"][:60], ",".join(j["runners"])[:40]] for j in a["jobs"][:25]],
                ["minutes", "jobs", "queue s", "setup s", "work s", "failed", "workflow / job", "runner"])]
    say(ctx, "\n".join(out), a)


@option("run", help="the number in the address of the run page")
@option("repository", help="owner/name")
@command("ci steps", "Show how long each step of one run took. Reads api.github.com through gh", offline=True)
def ci_steps(ctx):
    rows = ci.steps(ctx.args.repository, ctx.args.run)
    say(ctx, "\n".join(f"{j['job']} ({j['result']})\n"+"\n".join(f"  {s['seconds']:6}s  {s['name']}" for s in j["steps"]) for j in rows), rows)


@option("--days", type=int, default=60)
@option("owner", help="a GitHub user or organisation")
@command("ci repos", "Show which public repositories of an owner use build minutes. Reads api.github.com through gh", offline=True)
def ci_repos(ctx):
    rows = ci.inventory(ctx.args.owner, ctx.args.days)
    say(ctx, grid([[r["runs"], "private" if r["private"] else "public", r["repository"]] for r in rows], ["runs", "kind", "repository"]) if rows else "No runs in this period.", rows)


group("paste", "Check and prepare text before you share it")


@option("file", help="a text file, or - for what is piped in")
@command("paste check", "Find secrets and private data in a text", offline=True)
def paste_check(ctx):
    found = [{k: v for k, v in f.items() if k not in ("start", "end")} for f in paste.find(text_of(ctx.args.file))]
    say(ctx, "\n".join(f"line {f['line']}: {f['level']}: {f['kind']} {f['shown']}" for f in found) or "Nothing found that matches a known pattern. Read it once more yourself.", found)
    return 1 if any(f["level"] != "private" for f in found) else 0


@option("--allow", action="append", default=[], metavar="KIND", help="do not stop for this kind, for example \"long random value\"")
@option("--redact", action="store_true", help="replace secrets and private data")
@option("--to", default="plain", choices=sorted(paste.PLACES), help="where it will be pasted")
@option("file", help="a text file, or - for what is piped in")
@command("paste for", "Tidy a text and write it for Slack, GitHub, mail and other places. Only prints it", offline=True)
def paste_for(ctx):
    made = paste.prepare(text_of(ctx.args.file), ctx.args.to, ctx.args.redact, ctx.args.allow)
    if ctx.args.json:
        return say(ctx, "", made)
    print(made["text"], end="")
    for line in made["notes"]+([] if made["removed"] else [f"Private: line {f['line']}: {f['kind']} {f['shown']}" for f in made["found"]]):
        print("Note: "+line, file=sys.stderr)


group("domain", "Look for a free domain name")


def show_domains(ctx, rows):
    say(ctx, grid([[r["state"], r["name"], r.get("expires"), r["why"]] for r in rows], ["state", "name", "expires", "why"])
        + "\n\nNothing was bought or reserved. Search the trademark register before you settle on a name.", rows)


@option("names", nargs="+", help="such as example.com")
@command("domain check", "Ask the registries whether names are taken. Contacts data.iana.org and the registry of each ending", offline=True)
def domain_check(ctx):
    show_domains(ctx, domain.check(ctx.args.names))


@option("--check", action="store_true", help="also ask the registries, for the first 40")
@option("--with", dest="more", action="append", default=[], metavar="WORD", help="another word to pair it with")
@option("--ending", action="append", default=[], help="such as com or dev; repeat for more")
@option("words", nargs="+")
@command("domain ideas", "Make name variants from one or two words. No network unless you add --check", offline=True)
def domain_ideas(ctx):
    names = domain.variants(ctx.args.words, ctx.args.ending or ["com"], ctx.args.more)
    if ctx.args.check:
        return show_domains(ctx, domain.check(names[:domain.MOST]))
    say(ctx, "\n".join(names), names)


group("money", "Work out loans, a home, a large purchase and savings")
group("cash", "Close a month from bank exports and forecast company cash")


def lines(record, names=None):
    return "\n".join(f"{(names or {}).get(k, k.replace('_', ' ')).ljust(28)} {v:,}" if isinstance(v, (int, float)) and not isinstance(v, bool) else f"{(names or {}).get(k, k.replace('_', ' ')).ljust(28)} {'-' if v is None else v}"
                     for k, v in record.items() if not isinstance(v, (list, dict)))


def notes_of(found):
    return "".join(f"\nNote: {n}" for n in found.get("notes", ()))


@option("--extra", type=float, default=0, help="paid on top each month")
@option("--years", type=int, required=True)
@option("--rate", type=float, required=True, help="yearly, in percent")
@option("--amount", type=float, required=True)
@command("money loan", "Monthly payment, interest and yearly schedule of a loan", offline=True)
def money_loan(ctx):
    a = ctx.args
    found = money.loan(a.amount, a.rate, a.years, a.extra)
    say(ctx, lines(found)+"\n\n"+grid([[y["year"], y["interest"], y["repaid"], y["owed"]] for y in found["years"]], ["year", "interest", "repaid", "still owed"]), found)


@option("--costs", type=float, required=True, help="what the change costs")
@option("--new-years", type=int, required=True)
@option("--new-rate", type=float, required=True)
@option("--months-left", type=int, required=True)
@option("--rate", type=float, required=True, help="the rate now")
@option("--owed", type=float, required=True)
@command("money refinance", "Compare a new loan with the one you have", offline=True)
def money_refinance(ctx):
    a = ctx.args
    found = money.refinance(a.owed, a.rate, a.months_left, a.new_rate, a.new_years, a.costs)
    say(ctx, lines(found)+notes_of(found), found)


@option("--goal", type=float)
@option("--years", type=int, required=True)
@option("--rate", type=float, required=True, help="yearly return in percent, your own guess")
@option("--monthly", type=float, default=0)
@option("--start", type=float, default=0)
@command("money saving", "What regular saving grows to", offline=True)
def money_saving(ctx):
    a = ctx.args
    found = money.saving(a.start, a.monthly, a.rate, a.years, a.goal)
    say(ctx, lines(found)+"\n\n"+grid([[y["year"], y["paid_in"], y["value"]] for y in found["years"]], ["year", "paid in", "value"]), found)


@option("--lease-upfront", type=float, default=0)
@option("--lease-month", type=float)
@option("--loan-rate", type=float)
@option("--loan-down", type=float)
@option("--other-return", type=float, default=0, help="what the money would earn elsewhere, yearly percent")
@option("--resale", type=float, default=0, help="what you can sell it for at the end")
@option("--years", type=int, required=True)
@option("--price", type=float, required=True)
@command("money purchase", "Pay at once, borrow or lease: compare the cost", offline=True)
def money_purchase(ctx):
    a = ctx.args
    found = money.purchase(a.price, a.years, a.resale, a.other_return, a.loan_down, a.loan_rate, a.lease_month, a.lease_upfront)
    say(ctx, grid([[w["way"], w["first"], w["monthly"], w["cost"]] for w in found["ways"]], ["way", "at the start", "a month", f"cost after {a.years} years"])+notes_of(found), found)


@option("file", help="a JSON file with price, down, rate_pct, years and more")
@command("money home", "Costs, returns and stress cases of buying a home, from a JSON file", offline=True)
def money_home(ctx):
    found = money.home(json_of(ctx.args.file))
    heads = ["case", "net a month"]+(["against elsewhere"] if any("difference_then" in c for c in found["stress"]) else [])+["worse by", ""]
    rows = [[c["case"], c["net_month"]]+([c["difference_then"]] if len(heads) == 5 else [])+[c["worse_by"], "changes the answer" if c["flips"] else ""] for c in found["stress"]]
    say(ctx, lines(found["figures"])+"\n\nIf one thing goes worse, the largest effect first\n"+grid(rows, heads)+"\n"+notes_of(found), found)


def json_of(name):
    import json
    try:
        return json.loads(text_of(name))
    except json.JSONDecodeError as error:
        raise ValueError(f"{name} is not valid JSON: {error}") from None


def pairs(items, what, turn=str):
    out = {}
    for item in items:
        key, found, value = item.partition("=")
        require(found and key.strip() and value.strip(), f"Write {what} as NAME=VALUE")
        out[key.strip()] = turn(value)
    return out


@option("--partners", type=int, help="how many owners should have been paid this month")
@option("--rules", help="a JSON file: each category with words that belong to it")
@option("--dates", choices=["mdy", "dmy"], help="how dates such as 03/04/2026 are written")
@option("--column", action="append", default=[], metavar="FIELD=NAME", help="which column holds date, amount, description, account, category, kind, currency, status or id")
@option("--card", action="append", default=[], metavar="ACCOUNT", help="a card or loan account: not cash")
@option("--opening", action="append", default=[], metavar="ACCOUNT=AMOUNT", help="the balance before the first line")
@option("--balance", action="append", default=[], metavar="ACCOUNT=AMOUNT", help="the bank's balance after the last line")
@option("--month", help="such as 2026-03, the last one if left out")
@option("file", help="a CSV export from your bank")
@command("cash close", "Month ends that agree with the bank to the cent, with categories and usual mistakes", offline=True)
def cash_close(ctx):
    a = ctx.args
    rows, notes, currency = cash.read(text_of(a.file), pairs(a.column, "--column"), a.dates)
    rules = json_of(a.rules) if a.rules else None
    require(rules is None or isinstance(rules, dict) and all(isinstance(v, list) and all(isinstance(w, str) for w in v) for v in rules.values()), "The rules are an object: each category with a list of words")
    found = dict(cash.close(rows, pairs(a.balance, "--balance", cash.amount), pairs(a.opening, "--opening", cash.amount), a.card, rules, a.month, a.partners), notes=notes, currency=currency)
    this = next(m for m in found["months"] if m["month"] == found["month"])
    parts = [f"Every account agrees with the bank to the cent{' (' + currency + ')' if currency else ''}.", grid([[m["month"], m["start"], m["money_in"], m["money_out"], m["change"], m["end"]] for m in found["months"]], ["month", "start", "in", "out", "change", "end"]),
             f"Costs in {found['month']}\n"+grid([[c, v] for c, v in this["categories"].items()], ["category", "amount"])]
    if found["drift"]:
        parts.append("Not as in the three months before\n"+grid([[d["category"], d["usual"], d["now"], d["change"]] for d in found["drift"]], ["category", "usual", "now", "change"]))
    if found["review"]:
        parts.append(f"Please sort these {len(found['review'])} lines yourself. They count as `other` until then\n"+grid([[r["line"], r["date"], r["amount"], r["description"][:50], r["why"]] for r in found["review"][:40]], ["line", "date", "amount", "text", "why"]))
    if found["traps"]:
        parts.append("Check\n"+"\n".join("- "+t for t in found["traps"]))
    say(ctx, "\n\n".join(parts)+notes_of(found), found)


@option("file", help="a JSON file with cash, revenue, expenses and optional scenarios")
@command("cash forecast", "Project company cash month by month, with scenarios, against a floor", offline=True)
def cash_forecast(ctx):
    found = cash.forecast(json_of(ctx.args.file))
    parts = [grid([[s["scenario"], s["lowest"], s["lowest_month"], s["end"], s["first_breach"] or "none"] for s in found["scenarios"]], ["scenario", "lowest cash", "in month", "at the end", "first breach"])]
    parts += [s["scenario"]+"\n"+grid([[m[k] for k in ("month", "start", "revenue", "expenses", "end", "low", "state")] for m in s["months"]], ["month", "start", "revenue", "expenses", "end", "lowest", "floor"]) for s in found["scenarios"]]
    say(ctx, "\n\n".join(parts)+notes_of(found), found)


group("deck", "Turn a Markdown outline into slides")


def deck_faults(faults):
    return "\n".join(f"{'Slide ' + str(f['slide']) if f['slide'] else 'Deck'}: {f['text']}" for f in faults)


@option("file", help="the outline, a Markdown file")
@command("deck check", "Check an outline for full slides, numbers without a source and empty phrases", offline=True)
def deck_check(ctx):
    facts, slides = deck.parse(text_of(ctx.args.file))
    faults = deck.check(facts, slides)
    say(ctx, f"{len(slides)} slides. "+("Nothing to fix.\n" if not faults else f"{len(faults)} things to look at.\n")+deck_faults(faults), dict(slides=len(slides), findings=faults))
    return 1 if faults else 0


@option("--replace", action="store_true", help="write over an existing file")
@option("--pdf", action="store_true", help="also make a PDF, with the Chrome installed here")
@option("--out", help="the HTML file, beside the outline if left out")
@option("file", help="the outline: `# ` title or section, `## ` slide, then Eyebrow:, Source:, Notes: and ||| between columns")
@command("deck build", "Make one HTML file with all slides, keyboard control, notes and two themes", offline=True)
def deck_build(ctx):
    source = Path(ctx.args.file)
    facts, slides = deck.parse(text_of(ctx.args.file))
    target = Path(ctx.args.out) if ctx.args.out else source.with_suffix(".html")
    paper = target.with_suffix(".pdf")
    require(not ctx.args.pdf or ctx.args.replace or not paper.exists(), f"{paper} exists already. Choose another name, or add --replace")
    write_new(target, deck.render(facts, slides, source.parent), ctx.args.replace)
    faults, pages = deck.check(facts, slides), deck.pdf(target, paper) if ctx.args.pdf else None
    say(ctx, f"Wrote {target} with {len(slides)} slides"+(f", and {paper} with {pages} pages" if pages is not None else "")+".\nKeys: arrows or space to move, N notes, T theme."+("\n\nBefore you present:\n"+deck_faults(faults) if faults else ""),
        dict(html=str(target), pdf=str(paper) if ctx.args.pdf else None, slides=len(slides), pages=pages, findings=faults))


group("media", "Transcripts, important moments and pictures from recordings")
group("book", "Read an EPUB, text or PDF book by chapter")
group("post", "Read one public post from Bluesky, Mastodon or Hacker News")


def keep(ctx, name, text, **details):
    """File a text as evidence in the project."""
    from .cli import done
    from .evidence import import_document
    result, warnings = import_document(ctx.project, name, text.encode(), details, redact_secrets=ctx.args.redact, request=ctx.args.request)
    done(ctx, result)
    for w in warnings:
        print("Check:", w, file=sys.stderr)


def file_name(title, kind):
    import re
    return (re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or kind)+".md"


def recording(ctx):
    """The captions named on the command line: a file, or a web address read through yt-dlp."""
    a = ctx.args
    if a.source.startswith(("https://", "http://")):
        return media.fetch(a.source, a.language)
    text = text_of(a.source)
    return Path(a.source).stem.replace("-", " ").replace("_", " ") if a.source != "-" else "Transcript", text, media.chapters(text_of(a.chapters)) if a.chapters else []


def captions(run):
    for names, settings in ((("--chapters",), dict(help="a text file with lines such as 4:30 Prices")), (("--language",), dict(default="en")), (("source",), dict(help="a .vtt or .srt file, or the https address of a video if yt-dlp is installed"))):
        option(*names, **settings)(run)
    return run


@option("--replace", action="store_true")
@option("--out", help="write it to this file")
@captions
@command("media transcript", "Turn captions into a readable transcript with times", offline=True)
def media_transcript(ctx):
    title, text, named = recording(ctx)
    made = media.transcript(text, title, named)
    if ctx.args.out:
        write_new(ctx.args.out, made["text"], ctx.args.replace)
    say(ctx, f"Wrote {ctx.args.out}: {made['length']}, {made['words']:,} words" if ctx.args.out else made["text"], {k: v for k, v in made.items() if k != "lines"})
    for w in made["warnings"]:
        print("Check:", w, file=sys.stderr)


@option("--word", action="append", default=[], help="look for this instead of the usual words for problems; repeat for more")
@captions
@command("media moments", "Find the moments where something is broken, confusing or should change, and an outline by words", offline=True)
def media_moments(ctx):
    _, text, _ = recording(ctx)
    lines = media.said(media.cues(text))
    found, outline = media.moments(lines, ctx.args.word), media.parts(lines)
    say(ctx, ("\n\n".join(f"{media.clock(m['from'])} to {media.clock(m['to'])}  ({', '.join(m['words'])})\n  {m['text'][:400]}" for m in found) or "None of these words were said.")
        + "\n\nWhat each stretch is about\n"+"\n".join(f"  {p['start'].rjust(7)}  {', '.join(p['words'])}" for p in outline), dict(moments=found, parts=outline))


@option("--most", type=int, default=60, help="at most this many pictures (60)")
@option("--scenes", action="store_true", help="where the picture changes")
@option("--every", type=float, metavar="SECONDS")
@option("--at", metavar="TIMES", help="such as 1:20,4:05")
@option("folder", help="a new folder for the pictures")
@option("video", help="a video file on this computer")
@command("media frames", "Take pictures from a video file. Needs ffmpeg", offline=True)
def media_frames(ctx):
    a = ctx.args
    times = [media.secs(t.strip()) for t in a.at.split(",") if t.strip()] if a.at else None
    made = media.frames(a.video, a.folder, times, a.every, a.scenes, a.most)
    say(ctx, f"{len(made)} pictures in {a.folder}", [str(p) for p in made])


@option("--redact", action="store_true", help="remove text that looks like a credential instead of stopping")
@option("--observed", required=True, metavar="DATE", help="when it was recorded")
@captions
@command("media keep", "File a transcript as evidence in the project", writes=True)
def media_keep(ctx):
    title, text, named = recording(ctx)
    made = media.transcript(text, title, named)
    for w in made["warnings"]:
        print("Check:", w, file=sys.stderr)
    keep(ctx, file_name(title, "transcript"), made["text"], title=title, observed=ctx.args.observed, **(dict(ref=ctx.args.source) if ctx.args.source.startswith("https") else {}))


def chosen(ctx):
    title, author, chapters = books.read(ctx.args.file)
    n = ctx.args.chapter
    require(1 <= n <= len(chapters), f"This book has {len(chapters)} parts. Choose 1 to {len(chapters)}")
    return title, author, *chapters[n-1]


@option("file", help="an .epub, .txt, .md or .pdf file")
@command("book list", "List the chapters of a book and how long each takes to read", offline=True)
def book_list(ctx):
    title, author, chapters = books.read(ctx.args.file)
    rows = [dict(chapter=i, name=n, words=len(t.split()), minutes=max(1, round(len(t.split())/240))) for i, (n, t) in enumerate(chapters, 1)]
    say(ctx, f"{title}{' by ' + author if author else ''}\n"+grid([[r["chapter"], r["words"], r["minutes"], r["name"][:80]] for r in rows], ["no", "words", "minutes", "chapter"]), dict(title=title, author=author, chapters=rows))


@option("chapter", type=int)
@option("file")
@command("book chapter", "Print one chapter", offline=True)
def book_chapter(ctx):
    title, _, name, text = chosen(ctx)
    say(ctx, f"# {name}\n\n{text}", dict(title=title, chapter=name, text=text))


@option("words", nargs="+")
@option("file")
@command("book quote", "Check that a quote is really in the book, and where", offline=True)
def book_quote(ctx):
    found = books.quote(books.read(ctx.args.file)[2], " ".join(ctx.args.words))
    say(ctx, f"Yes, in: {found['chapter']}" if found["found"] else "These words are not in the book."+(f" Closest, in {found['chapter']}: {found['near']}" if found["near"] else ""), found)
    return 0 if found["found"] else 1


@option("--redact", action="store_true", help="remove text that looks like a credential instead of stopping")
@option("--observed", required=True, metavar="DATE", help="when the book was published or you read it")
@option("chapter", type=int)
@option("file")
@command("book keep", "File one chapter as evidence in the project", writes=True)
def book_keep(ctx):
    title, author, name, text = chosen(ctx)
    keep(ctx, file_name(f"{title} {name}", "chapter"), f"# {title}: {name}\n\n{text}\n", title=f"{title}: {name}", observed=ctx.args.observed, ref=f"{title}{', ' + author if author else ''}, {name}")


@option("url", help="the https address of the post")
@command("post read", "Read one public post. Contacts public.api.bsky.app, hn.algolia.com or the Mastodon server in the address", offline=True)
def post_read(ctx):
    found = openpost.read(ctx.args.url)
    say(ctx, openpost.markdown(found), found)


@option("--redact", action="store_true", help="remove text that looks like a credential instead of stopping")
@option("url", help="the https address of the post")
@command("post keep", "Read one public post, from the same places as `post read`, and file it as evidence", writes=True)
def post_keep(ctx):
    found = openpost.read(ctx.args.url)
    require(found["posted_at"], "The post has no date, so it cannot be filed")
    title = f"{found['platform']} post by {found['name'] or found['author']}"
    keep(ctx, file_name(title, "post"), openpost.markdown(found), title=title, kind="web", observed=found["posted_at"][:10], ref=found["url"])


@option("--me", help="your first name as it stands in the text, to tell your promises from those of others")
@option("file", help="a transcript, message or mail as text, or -")
@command("ingest", "Find candidate decisions, promises, wishes, questions and facts in a call or message", offline=True)
def ingest_(ctx):
    found = ingest.extract(text_of(ctx.args.file), ctx.args.me)
    say(ctx, (ingest.outline(found) or "No clear wording was found. Read the text yourself.")+"\n\nThese are candidates found by fixed wording. Check names and meaning before you record any of them.", found)


group("notes", "Exchange project knowledge with a folder of Markdown notes, such as an Obsidian vault")


@option("folder", type=Path, help="your vault, or any existing folder")
@command("notes export", "Write every record as a linked note under FOLDER/VentureTrail. Edited notes are left alone")
def notes_export(ctx):
    found = notes.export(ctx.project, ctx.args.folder)
    ctx.say(f"{len(found['written'])} notes written to {found['folder']}, {found['unchanged']} were up to date."
            + (f"\n{len(found['kept'])} were edited by hand and left alone: {', '.join(found['kept'][:10])}. Bring them in with `notes import`." if found["kept"] else ""), found)


@option("--observed", metavar="DATE", help="the date for new notes that carry none")
@option("--only", action="append", default=[], metavar="NOTE", help="just this note, as named in the preview; repeat for more")
@option("--reason", default="Edited in the notes")
@option("--yes", action="store_true", help="do it. Without this you see what would change")
@option("folder", type=Path)
@command("notes import", "Bring edited notes back as corrections, and new notes as evidence. Shows the effect first", writes=True)
def notes_import(ctx):
    a = ctx.args
    found = notes.apply(ctx.project, a.folder, a.reason, a.observed, a.only) if a.yes else notes.changes(ctx.project, a.folder)
    out = [f"{len(found['done'])} notes brought in." if a.yes else "Nothing is changed yet. Add --yes to do this."] if found["edits"] or found["new"] else ["No edited or new notes."]
    for e in found["edits"]:
        out.append(f"{e['record']} ({e['note']})\n"+"\n".join(f"  {k}: {str(e['before'][k])[:100]!r} becomes {str(v)[:100]!r}" for k, v in sorted(e["fields"].items())))
    out += [f"New: {n['note']}"+("" if n["observed"] or a.observed else " (has no date)") for n in found["new"]]
    out += [f"Needs you: {s['note']}: {s['why']}" for s in found["stuck"]]
    ctx.say("\n".join(out), found)
    return 1 if found["stuck"] else 0


@option("folder", type=Path)
@command("notes check", "Find broken links, orphans, old and unreviewed notes in any folder of Markdown", offline=True)
def notes_check(ctx):
    import datetime as dt
    found = notes.check(ctx.args.folder, dt.date.today())
    kinds = dict.fromkeys(f["kind"] for f in found["findings"])
    say(ctx, f"{found['notes']} notes, {len(found['findings'])} findings"+"".join(f"\n\n{k.capitalize()}\n"+"\n".join(f"  {f['note']}: {f['text']}" for f in found["findings"] if f["kind"] == k) for k in kinds), found)
    return 1 if found["findings"] else 0


group("posts", "Keep and check drafts of posts in this folder. Never publishes")
group("dispute", "Put together evidence for a disputed payment. Never submits")


def today():
    import datetime as dt
    return dt.date.today()


@option("--day", metavar="DATE", help="when you plan to post it")
@option("text", help="the text, or - for what is piped in")
@option("place", choices=sorted(posts.PLACES))
@option("about", help="what it is about, such as the product")
@option("kind", choices=sorted(posts.KINDS), help="ask (buy, sign up), build (work in progress) or teach (something useful)")
@command("posts add", "Keep a draft", offline=True)
def posts_add(ctx):
    a, row = ctx.args, posts.load()
    new = posts.fresh(row, a.kind, a.about, a.place, text_of("-") if a.text == "-" else a.text, a.day)
    posts.save(row+[new])
    faults = posts.look(new)
    say(ctx, f"Kept as post {new['id']}."+"".join(f"\n- {f}" for f in faults), dict(new, findings=faults))


@command("posts list", "Show drafts and posted ones", offline=True)
def posts_list(ctx):
    row = posts.load()
    say(ctx, grid([[p["id"], p.get("day"), p["state"], p["kind"], p["place"], p["about"], p["text"].replace("\n", " ")[:60]] for p in row], ["no", "day", "state", "kind", "place", "about", "text"]) if row else "No posts yet.", row)


@command("posts check", "Check length, links, repeats, spacing and the share of posts that ask", offline=True)
def posts_check(ctx):
    found = posts.check(posts.load(), today())
    say(ctx, "\n".join((f"Post {f['post']}: " if f["post"] else "All: ")+f["text"] for f in found) or "Nothing to fix.", found)
    return 1 if found else 0


@option("--days", type=int, default=7)
@command("posts plan", "Suggest a kind and subject for each coming day", offline=True)
def posts_plan(ctx):
    row = posts.load()
    require(1 <= ctx.args.days <= 60, "Plan 1 to 60 days")
    rest, found = posts.standing(row, today()), posts.plan(row, today(), ctx.args.days)
    say(ctx, grid([[d["day"], d["kind"], d["about"], f"post {d['post']}" if d["post"] else ""] for d in found], ["day", "kind", "about", "draft"])
        + "\n\nLast time each subject asked for something\n"+"\n".join(f"  {s['about']}: {'never' if s['days'] is None else str(s['days'])+' days ago'}{', overdue' if s['overdue'] else ''}" for s in rest), dict(plan=found, subjects=rest))


def one_post(number):
    row = posts.load()
    require(any(p["id"] == number for p in row), f"There is no post {number}")
    return row


@option("day", help="the date you posted it")
@option("post", type=int)
@command("posts posted", "Note that you published a draft yourself", offline=True)
def posts_posted(ctx):
    from .maker import day
    when = day(ctx.args.day).isoformat()
    posts.save([dict(p, state="posted", day=when) if p["id"] == ctx.args.post else p for p in one_post(ctx.args.post)])
    print(f"Post {ctx.args.post} is noted as posted on {when}.")


@option("post", type=int)
@command("posts drop", "Delete a draft from the list", offline=True)
def posts_drop(ctx):
    posts.save([p for p in one_post(ctx.args.post) if p["id"] != ctx.args.post])
    print(f"Post {ctx.args.post} is gone from the list.")


@option("--out", help="write the packet to this new folder")
@option("folder", help="a folder with case.json and files named receipt..., terms..., refund-policy..., activity....csv and so on")
@command("dispute build", "Check the evidence in a folder, order events in time and write a packet for a person to send", offline=True)
def dispute_build(ctx):
    b = dispute.build(ctx.args.folder, today())
    where = dispute.write(b, ctx.args.out) if ctx.args.out else None
    say(ctx, dispute.report(b) if not where else f"Wrote {where}. "+("The needed evidence is there." if b["ready"] else "Needed evidence is missing: "+", ".join(m["kind"] for m in b["missing"] if m["level"] == "needed")+".")+f" {len(b['asks'])} things to decide first. Nothing was submitted.",
        dict(ready=b["ready"], days_left=b["left"], missing=b["missing"], decide=b["asks"], events=len(b["events"]), counts=dict(b["counts"]), folder=str(where) if where else None))
    return 0 if b["ready"] else 1


@option("--least", type=int, default=3, help="how often something has to come back (3)")
@option("--category", help="for the new skill; see `skills list`")
@option("--name", metavar="ID", help="for the new skill, such as weekly-stock-check")
@option("run", nargs="?", help="a finished run to make a skill from. Without it, work that keeps coming back is listed")
@command("skills propose", "Find work that keeps coming back, or draft a skill from a run that worked")
def skills_propose(ctx):
    a = ctx.args
    if not a.run:
        found = skillwork.repeated(ctx.project.rows(), a.least)
        return ctx.say("\n".join(f"{g['times']} times as a {g['kind']}: {g['text']}  ({', '.join(g['records'])})" for g in found) or f"Nothing came back {a.least} times or more.", found)
    require(a.name and a.category, "Give the new skill --name and --category")
    made = skillwork.draft(ctx.project, a.run, a.name, a.category)
    return ctx.say(f"Draft with {made['steps']} steps in {made['folder']}. Edit it, then run `skills score` and `skills validate`."
                   + (f"\nNot in it, because they were not finished: {', '.join(made['left_out'])}." if made["left_out"] else "")
                   + "".join(f"\nMay do this already: {s['id']}: {s['summary']}" for s in made["similar"]), made)


@option("words", nargs="+", help="what the new skill should do")
@command("skills similar", "See whether a skill for this exists before you write one", offline=True)
def skills_similar(ctx):
    found = skillwork.similar(" ".join(ctx.args.words))
    say(ctx, "\n".join(f"{int(s['cover']*100):3}% of your words  {s['id']}: {s['summary']}" for s in found) or "Nothing like it.", found)


@option("place", help="a folder with someone's work, or its licence file")
@command("skills licence", "See whether you may adapt someone's text or code", offline=True)
def skills_licence(ctx):
    found = skillwork.license_of(ctx.args.place)
    say(ctx, f"{found['license'] or 'No licence'}: {found['what']}."+"".join(f"\n  {c}" for c in found["copyright"])+"\nThis reads the text of the licence. It is not legal advice.", found)
    return 0 if found["copy"] == "yes" else 1


@option("folder", help="the folder of a skill, or its SKILL.md")
@command("skills score", "Ten checks on the text of a skill, with the reason for each miss", offline=True)
def skills_score(ctx):
    found = skillwork.score(ctx.args.folder)
    say(ctx, f"{found['points']} of {found['of']}\n"+"\n".join(f"{'yes' if c['ok'] else 'NO '}  {c['check']}"+(f". {c['why']}" if c["why"] else "") for c in found["checks"]), found)
    return 0 if found["points"] == found["of"] else 1


group("loop", "Design work that repeats, with an end and a budget")


@option("--replace", action="store_true")
@option("--out", required=True, help="the JSON file to write")
@option("--every", choices=["hour", "day", "weekday", "week", "month"], help="without it, the work repeats until something is true")
@option("task", help="what one round does")
@option("name")
@command("loop plan", "Start a plan for repeated work. You fill in the open parts", offline=True)
def loop_plan(ctx):
    import json
    a = ctx.args
    plan = loops.suggest(a.name, a.task, a.every)
    write_new(a.out, json.dumps(plan, indent=1, ensure_ascii=False)+"\n", a.replace)
    bad, _, _ = loops.check(plan)
    say(ctx, f"Wrote {a.out}. Fill in:\n"+"\n".join(f"- {b}" for b in bad)+"\nThen run `loop check`.", dict(plan=plan, open=bad))


@option("file", help="the plan, a JSON file")
@command("loop check", "Check that repeated work ends, cannot do things twice, and what it costs a month", offline=True)
def loop_check(ctx):
    bad, notes_, figures = loops.check(json_of(ctx.args.file))
    say(ctx, "\n".join([*(f"Fix: {b}" for b in bad), *(f"Mind: {n}" for n in notes_), *(f"{k.replace('_', ' ')}: {v:,}" for k, v in figures.items())]+([] if bad else ["Ready. Nothing was started."])), dict(ok=not bad, fix=bad, mind=notes_, figures=figures))
    return 1 if bad else 0


@option("--ideas", metavar="FILE", help="check your list of ideas instead: JSON objects with text, sort (now, research, wild, dead), why, chosen, next")
@option("--kind", choices=sorted(thinking.WALLS), help="if you know what kind of wall it is")
@option("wall", nargs="*", help="what blocks you, in a sentence")
@command("unstuck", "Name the kind of wall you face and the ways of thinking that fit it", offline=True)
def unstuck(ctx):
    a = ctx.args
    if a.ideas:
        found = thinking.angles(json_of(a.ideas))
        say(ctx, "\n".join(found["findings"]+([found["verdict"]] if found["verdict"] else [])) or "Ready. Record the choice with `decide` and what came of it with `add outcome`.", found)
        return 0 if found["ok"] else 1
    found = thinking.wall(" ".join(a.wall), a.kind)
    say(ctx, f"Kind of wall: {found['kind']} ({found['meaning']})"+(f", because you wrote: {', '.join(found['because'])}" if found["because"] else "")+(f". It may also be: {', '.join(found['others'])}" if found["others"] else "")
        + "\n\n"+"\n".join(f"{n}. {s['name']}. {s['do']}" for n, s in enumerate(found["steps"], 1))+"\n\nIf this goes stale: "+"; ".join(f"{s['name']}. {s['do']}" for s in found["if_stale"])
        + "\n\nWrite at least 10 ideas that differ in kind before you judge any. Then check them with --ideas.", found)
    return 0


@option("marks", nargs="*", metavar="QUESTION=MARK", help="such as problem=strong; marks are strong, ok, weak and unknown")
@command("idea", "Nine questions about a business idea and a verdict by fixed rules", offline=True)
def idea(ctx):
    if not ctx.args.marks:
        return say(ctx, "\n".join(f"{k.ljust(13)} {v}" for k, v in thinking.ASKED.items())+"\n\nMark each as strong, ok, weak or unknown: idea problem=strong audience=ok ...\nA hope is not strong. Without a sign of it, mark it unknown.", thinking.ASKED)
    found = thinking.verdict({k: v.strip().lower() for k, v in pairs(ctx.args.marks, "each mark").items()})
    return say(ctx, f"{found['verdict'].capitalize()}. {found['why']}."+(f"\nWhat could change this: {', '.join(found['would_change'])}." if found["would_change"] else ""), found)


@command("board", "Sort open tasks by weight and date, and say when too much is going on at once")
def board(ctx):
    found = thinking.board(ctx.project.rows(), ctx.ledger.today(), ctx.ledger.history())
    names = {"do": "Important and soon: do", "plan": "Important, not soon: plan", "hand on": "Soon, not important: hand on or do quickly", "drop?": "Neither: drop?"}
    ctx.say("\n\n".join(f"{names[g]}\n"+"\n".join(f"  {t['record']}  {t['title']}  ({t['owner']}{', due ' + t['due'] if t['due'] else ''})" for t in rows) for g, rows in found["groups"].items() if rows) + ("\n\n"+"\n".join(f"Mind: {n}" for n in found["notes"]) if found["notes"] else "") or "No open tasks.", found)


group("page", "Check a web page")


@option("page", help="an HTML file, or an address, which is then contacted once")
@command("page check", "Find faults in one page: labels, headings, zoom, dead links, focus and themes", offline=True)
def page_check(ctx):
    found = page.check(page.read(ctx.args.page), ctx.args.page)
    say(ctx, "\n".join([f"{f['level'].ljust(6)}  line {f['line']}  {f['rule']}: {f['what']}" for f in found["findings"]] or ["No faults of the kinds this can see."])+"\n\nNot judged: "+". ".join(found["not_judged"])+".", found)
    return 1 if any(f["level"] == "high" for f in found["findings"]) else 0
