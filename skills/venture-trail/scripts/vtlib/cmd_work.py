"""Everyday commands: setting up, reviewing, researching, comparing, verifying and connecting."""
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from . import __version__, catalog, github, guides, keep, mcp, memory, reports, research, routines, runners, runs, stages, views, workflows
from .commands import command, group, option
from .values import date, require

group("routine", "Reports that are due every day, week or month. You decide what calls them")
group("integrations", "Read from other places. Nothing is ever written there")


# Starting ---------------------------------------------------------------------------

@option("--path", choices=stages.PATHS, default="new-idea", help="where you are starting from")
@option("name")
@command("init", "Create a project in this folder and say what to do first", writes=True)
def init(ctx):
    project = ctx.ledger.create_project(ctx.args.name, ctx.args.path)
    ctx.ledger.wanted = project["slug"]
    from .cli import program  # pylint: disable=import-outside-toplevel
    goal, limit, unknown = FIRST[project["path"]]
    ctx.say(f"Created {project['name']} in {ctx.args.db}\n\nFirst say what you want to reach, what limits you and what you do not know. For example:\n"
            f"  {program()} onboard --goal \"{goal}\" --limit \"{limit}\" --unknown \"{unknown}\"\n"
            f"Then ask for what you need:\n  {program()} ask \"your question or goal\"\nTo see it in the browser:\n  {program()} serve", project)


FIRST = {"new-idea": ("Three paying customers by June", "Two evenings a week", "What they use today and what it costs them"),
         "existing": ("Bring support requests down by a third", "No new hire this year", "Which requests come up most"),
         "question": ("Decide on the new price before March", "Keep current customers on their plan", "How many would leave")}
QUESTIONS = (("goal", "What do you want to reach, and by when?"), ("constraint", "What limits you (money, time, people)?"), ("fact", "What do you already know from real conversations or numbers?"),
             ("question", "What do you most need to find out?"))


@option("--unknown", action="append", default=[], metavar="TEXT", help="something you need to find out")
@option("--limit", action="append", default=[], metavar="TEXT", help="a limit on money, time or people")
@option("--goal", action="append", default=[], metavar="TEXT")
@command("onboard", "Record goals, limits and open questions, or see what is still missing", writes=True)
def onboard(ctx):
    a, made = ctx.args, []
    for text in a.goal:
        made.append(ctx.project.add("goal", dict(statement=text, status="active")).record)
    for text in a.limit:
        made.append(ctx.project.add("constraint", dict(statement=text, kind="other")).record)
    for text in a.unknown:
        made.append(ctx.project.add("question", dict(question=text, status="open")).record)
    rows = ctx.ledger.rows()
    missing = [q for t, q in QUESTIONS if not views.live(rows, t)]
    ctx.say((f"Recorded {', '.join(made)}.\n" if made else "")+("Still useful to answer:\n"+"\n".join(f"- {q}" for q in missing) if missing else "The basics are recorded. Next: ask \"what you want to achieve\""),
            dict(recorded=made, missing=missing))


@command("doctor", "Check this installation, the project file and which connections are set up", offline=True)
def doctor(ctx):
    checks = []

    def look(name, run):
        try:
            checks.append(dict(check=name, ok=True, detail=run()))
        except (ValueError, OSError, sqlite3.Error, AssertionError) as error:
            checks.append(dict(check=name, ok=False, detail=str(error)))

    def database():
        if not ctx.args.db.exists():
            return f"No project file at {ctx.args.db} yet. Create one with: init NAME"
        from .store import Ledger  # pylint: disable=import-outside-toplevel
        ledger = Ledger(ctx.args.db)
        try:
            found = keep.verify(ledger)
        finally:
            ledger.close()
        return f"{found['revisions']} revisions in {found['projects']} project(s) are intact"

    def skills():
        found = catalog.load(everything=True)
        wrong = catalog.validate()
        require(not wrong, "; ".join(f"{k}: {v[0]}" for k, v in list(wrong.items())[:3]))
        return f"{len(found)} skills and {len(workflows.load())} workflows are sound"
    look("Python", lambda: f"{platform.python_version()} with SQLite {sqlite3.sqlite_version}")
    look("Guides", guides.audit)
    look("Project file", database)
    look("Skills", skills)
    look("Free space", lambda: f"{shutil.disk_usage(Path.cwd()).free//10**9} GB")
    optional = dict(runners.available(), git=bool(shutil.which("git")), github_token=bool(os.environ.get("GITHUB_TOKEN")))
    text = "\n".join(f"{'OK  ' if c['ok'] else 'FIX '} {c['check']}: {c['detail']}" for c in checks)
    text += "\n\nOptional: "+", ".join(f"{k.replace('_', ' ')} {'found' if v else 'not set up'}" for k, v in optional.items())+"\nVentureTrail works without any of these."
    print(json.dumps(dict(version=__version__, checks=checks, optional=optional), indent=2) if ctx.args.json else text)
    return 0 if all(c["ok"] for c in checks) else 1


@command("update", "Say how to get a newer version. Changes nothing by itself", offline=True)
def update(ctx):
    print(f"This is VentureTrail {__version__}. It never looks for updates or contacts a server on its own.\n"
          "To update: make a backup (backup FILE), download or pull the new version, and run doctor.\n"
          "Then bring installed copies up to date: install --to FOLDER --update, and skills update --in FOLDER.")


# Reviewing --------------------------------------------------------------------------

@option("--since", metavar="DATE")
@command("weekly", "What changed in the last seven days, what is stuck and what comes next")
def weekly(ctx):
    rows, states = ctx.now()
    day = ctx.ledger.today()
    print(reports.weekly(ctx.ledger, rows, states, day, date(ctx.args.since or views.later(day, -7)), runs.attention(ctx.project, rows, states)))


@command("monthly", "Goals against numbers, decisions, lessons and open questions of the last month")
def monthly(ctx):
    rows, states = ctx.now()
    print(reports.monthly(ctx.ledger, rows, states, ctx.ledger.today()))


@option("record")
@command("explain", "Say in plain words what a record rests on, what rests on it and whether it still holds")
def explain(ctx):
    from .api import record as read  # pylint: disable=import-outside-toplevel
    found = read(ctx.project, dict(id=ctx.args.record))
    out = [f"{found['title']} ({found['record']}, {found['type']})"]
    out.append({"current": "It still holds: nothing it rests on has changed.", "retracted": "It was withdrawn."}.get(found["state"], "It needs another look: "+"; ".join(r["text"] for r in found["reasons"])+"."))
    if found["standing"]:
        out.append(f"Evidence: {found['standing']['verdict']}. For: {', '.join(s['record'] for s in found['standing']['supports']) or 'none'}. "
                   f"Against: {', '.join(s['record'] for s in found['standing']['contradicts']) or 'none'}.")
    below = [t for t in found["trace"] if t["depth"] and not t["repeated"]]
    out.append("It rests on: "+("; ".join(f"{t['title']} ({t['record']})" for t in below) or "nothing that is recorded")+".")
    out.append("If it changes, look again at: "+("; ".join(f"{u['title']} ({u['record']})" for u in found["used_by"]) or "nothing")+".")
    last = found["history"][0]
    out.append(f"Last change on {last['at'][:10]}: {last['reason']}.")
    ctx.say("\n".join(out), found)


@option("--revisit", metavar="DATE", required=True, help="when to look again")
@option("--link", action="append", default=[], help="evidence, for example uses:CLM-1")
@option("--owner", default="me")
@option("--gives-up", required=True, metavar="TEXT", help="what this choice costs you")
@option("--worst", required=True, metavar="TEXT", help="what happens if it is wrong")
@option("--because", required=True, metavar="TEXT")
@option("--verdict", choices=("go", "wait", "stop"), default="go")
@option("--choose", required=True, metavar="OPTION")
@option("--option", action="append", required=True, metavar="OPTION", help="name each option, at least two")
@option("question")
@command("decide", "Record a decision with its alternatives, its price and a day to look again", writes=True)
def decide(ctx):
    from .cli import done, parse_link  # pylint: disable=import-outside-toplevel
    a = ctx.args
    data = dict(question=a.question, options=a.option, choice=a.choose, verdict=a.verdict, rationale=a.because, opportunity_cost=a.gives_up, downside=a.worst, owner=a.owner, revisit=a.revisit)
    done(ctx, ctx.project.add("decision", data, [parse_link(t) for t in a.link], request=a.request), "Decided")


def named(text, what):
    out = {}
    for part in filter(str.strip, text.split(",")):
        name, sep, value = part.rpartition("=")
        require(sep and name.strip(), f"Write {what} as name=number, separated by commas")
        try:
            out[name.strip()] = float(value)
        except ValueError:
            raise ValueError(f"{value.strip()!r} is not a number") from None
    return out


@option("--option", action="append", required=True, metavar="\"NAME: cost=4, speed=2\"", help="scores from 1 (bad) to 5 (good)")
@option("--criteria", required=True, metavar="\"cost=3, speed=1\"", help="what matters, with weights")
@command("compare", "Compare options by weighted criteria and see what would change the winner", offline=True)
def compare(ctx):
    a = ctx.args
    criteria, options = named(a.criteria, "criteria"), {}
    require(criteria and all(w > 0 for w in criteria.values()), "Weights must be above zero")
    for text in a.option:
        name, sep, scores = text.partition(":")
        require(sep and name.strip() and name.strip() not in options, "Write each option once as \"NAME: criterion=score, ...\"")
        options[name.strip()] = named(scores, "scores")
        require(set(options[name.strip()]) == set(criteria), f"{name.strip()} needs a score for exactly: {', '.join(criteria)}")
        require(all(1 <= v <= 5 for v in options[name.strip()].values()), "Scores go from 1 to 5")
    require(len(options) > 1, "Give at least two options")
    found = research.compare(options, criteria)
    text = "\n".join(f"{s['score']:.2f}  {s['option']}" for s in found["scores"])
    text += "\n\n"+("The first two are equal. The scores do not decide this." if found["tie"] else "This would change the winner:\n"+"\n".join(f"- {f}" for f in found["flips"]) if found["flips"]
                    else "The winner stays the same when any one criterion is left out or counts double.")
    text += "\n\nThe scores are judgements. The sum is only as good as they are."
    print(json.dumps(found, indent=2) if a.json else text)


# Evidence and research -----------------------------------------------------------------

@option("--sources", action="store_true", help="list the sources with dates and addresses instead")
@option("record", nargs="?", help="only below this record")
@command("evidence", "How well each claim is supported, how independent its sources are and what is missing")
def evidence(ctx):
    rows, states = ctx.now()
    if ctx.args.record:
        ctx.project.get(ctx.args.record, rows)
    if ctx.args.sources:
        found = research.bibliography(rows, ctx.args.record)
        ctx.say("\n".join(f"{s['record'].ljust(8)} {s['observed'] or 'no date'}  {s['title']} — {s['ref']} ({s['quality']}{'; '+s['limitation'] if s['limitation'] else ''})" for s in found) or "No sources yet.", found)
        return
    from .graph import upstream  # pylint: disable=import-outside-toplevel
    below = upstream(rows, ctx.args.record) | {ctx.args.record} if ctx.args.record else set(rows)
    found = [c for c in research.audit(rows, states, ctx.ledger.today()) if c["claim"] in below]
    ctx.say("\n\n".join(f"{c['statement']} ({c['claim']})\n  {c['verdict']}, from {len(c['origins'])} independent origin(s). For: {', '.join(c['supports']) or 'none'}. Against: {', '.join(c['contradicts']) or 'none'}"+("" if c["state"] == "current" else ", needs review")
                        + "".join(f"\n  - {g}" for g in c["gaps"]) for c in found) or "No claims recorded. Add one with: add claim statement=\"...\" kind=belief", found)


@option("--start", action="store_true", help="record the question and start the research")
@option("question", nargs="+")
@command("research", "Plan research on a question: what is known, what to look for and who checks it", writes=True)
def research_(ctx):
    from .cmd_runs import board_text, plan_text  # pylint: disable=import-outside-toplevel
    question = " ".join(ctx.args.question)
    flow = workflows.get("research-question")
    known = memory.recall(ctx.project, question)["lines"]
    if not ctx.args.start:
        ctx.say("Already recorded:\n"+("\n".join(f"- {l}" for l in known) or "- nothing")+f"\n\nPlan:\n{plan_text(flow['steps'])}\n\nNothing has started. To start: add --start", dict(known=known, plan=flow["steps"]))
        return
    noted = ctx.project.add("question", dict(question=question, status="open")).record
    run = runs.start(ctx.project, question, flow["steps"], flow["id"]).record
    runs.work_out(ctx.project, run)
    ctx.say(f"Noted as {noted}, started {run}.\n\n{board_text(runs.board(ctx.project, run))}", dict(question=noted, run=run))


@option("--suite", help="name of the suite, when a project has several")
@option("--report", type=Path, required=True, help="the JUnit XML or Jest JSON file your command writes")
@option("run", nargs="+", metavar="COMMAND", help="your test command, after --")
@command("verify", "Run your own test command and record its report for the exact revision", writes=True)
def verify(ctx):
    from .cli import done, local_name  # pylint: disable=import-outside-toplevel
    a, before = ctx.args, revision()
    old = a.report.stat().st_mtime_ns if a.report.exists() else None
    start = time.time()
    code = subprocess.run(a.run, check=False, stdout=sys.stderr if a.json else None).returncode
    require(a.report.exists() and a.report.stat().st_mtime_ns != old and a.report.stat().st_mtime >= start-2, f"The command (exit code {code}) did not write {a.report}. Nothing was recorded")
    after = revision()
    require(after == before, "The code changed while the tests ran. Nothing was recorded")
    result = ctx.project.import_receipt(a.report.name, a.report.read_bytes(), before, local_name(a.report), a.request, suite=a.suite)
    data = ctx.ledger.rows()[result.record]["data"]
    require(code == 0 or data["failed"], f"The command failed (exit code {code}) although its report shows no failure. It is recorded as {result.record}; look at the output before relying on it")
    done(ctx, result)
    print(f"{data['passed']} passed, {data['failed']} failed, {data['skipped']} skipped on {before}", file=sys.stderr if a.json else sys.stdout)
    return 1 if data["failed"] else 0


def revision():
    """The commit that is checked out. Uncommitted work is marked, because nobody else can reproduce it."""
    def git(*words):
        return subprocess.run(["git", *words], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, universal_newlines=True).stdout.strip()
    try:
        head, dirt = git("rev-parse", "HEAD"), git("status", "--porcelain", "--untracked-files=no")
    except (OSError, subprocess.CalledProcessError):
        raise ValueError("Tests are recorded for a commit, and this folder has none. Import the report with: receipt FILE --revision NAME") from None
    return head+("-uncommitted" if dirt else "")


@command("evaluate", "Measure this copy: routing, memory and correction checks. Needs the full download", offline=True)
def evaluate(ctx):
    home = Path(__file__).resolve().parents[4]/"evaluation"
    require((home/"routing.py").is_file(), "An installed copy has no evaluation files. In the folder you cloned, run: python3 vt.py evaluate")
    code = 0
    for name in ("routing.py", "memory.py"):
        code = max(code, subprocess.run([sys.executable, str(home/name)], check=False).returncode)
    return code


# Routines ---------------------------------------------------------------------------

@option("--on", choices=routines.DAYS, help="for a weekly one (default: monday)")
@option("--every", choices=("day", "week", "month"), required=True)
@option("--do", dest="work", choices=routines.WORK, required=True)
@option("title")
@command("routine add", "Say which report is due and how often", writes=True)
def routine_add(ctx):
    a = ctx.args
    require(not a.on or a.every == "week", "--on applies to a weekly routine")
    made = ctx.project.add("routine", dict(title=a.title, work=a.work, every=a.every, weekday=a.on or ("monday" if a.every == "week" else None), begins=ctx.ledger.today().isoformat(), status="active"))
    ctx.say(f"Added {made.record}. It is written when you call `routine run`. To see how to do that on a schedule: routine setup", dict(record=made.record))


@command("routine list", "Show the routines, when they last ran and what is due")
def routine_list(ctx):
    rows, today = ctx.ledger.rows(), ctx.ledger.today()
    found = [dict(record=k, **r["data"], due=routines.is_due(r, today)) for k, r in views.live(rows, "routine").items()]
    ctx.say("\n".join(f"{r['record'].ljust(7)} {r['title']} · {routines.WORK[r['work']]} · every {r.get('weekday') or r['every']} · {r['status']} · last {r.get('last') or 'never'}{' · due' if r['due'] else ''}" for r in found)
            or "No routines. Add one with: routine add \"Monday review\" --do weekly --every week", found)


@command("routine run", "Write the reports that are due now", writes=True)
def routine_run(ctx):
    done = routines.run_due(ctx.project)
    ctx.say("\n".join(f"Wrote {d['file']} ({d['title']})" for d in done) or "Nothing is due.", done)


def switch(ctx, status):
    ctx.project.update(ctx.args.routine, dict(status=status), f"{'Pause' if status == 'paused' else 'Resume'} {ctx.args.routine}")
    ctx.say(f"{ctx.args.routine} is {status}.", dict(record=ctx.args.routine, status=status))


@option("routine")
@command("routine pause", "Stop a routine until you resume it", writes=True)
def routine_pause(ctx):
    switch(ctx, "paused")


@option("routine")
@command("routine resume", "Let a paused routine run again", writes=True)
def routine_resume(ctx):
    switch(ctx, "active")


@command("routine setup", "Show the line for your own scheduler. Installs nothing", offline=True)
def routine_setup(ctx):
    print(routines.setup(Path.cwd(), Path(sys.argv[0]).resolve(), ctx.args.db))


# Connections ---------------------------------------------------------------------------

@command("integrations list", "What can be connected, what each one reads and whether it is set up here", offline=True)
def integrations(ctx):
    ready = runners.available()
    found = [dict(name="Files", reads=".txt, .md and .csv, JUnit and Jest reports, JSON exports", status="works offline", use="import FILE --observed DATE"),
             dict(name="GitHub", reads="titles, states and dates of issues and pull requests", status="works for public repositories"+(", and with your token" if os.environ.get("GITHUB_TOKEN") else ""), use="integrations github OWNER/NAME"),
             dict(name="Watch", reads="public feeds, pages, prices, Hacker News, GitHub, Bluesky, Mastodon and arXiv", status="works without a key. Search needs BRAVE_API_KEY or TAVILY_API_KEY", use="watch add KIND TARGET"),
             dict(name="Connections", reads="GitHub, a browser, Jira, mail, notes and more, through servers that others maintain", status="add one first, then accept its tools", use="connect presets"),
             dict(name="MCP", reads="lets an assistant read this project", status="works offline", use="mcp")]
    found += [dict(name=k, reads="nothing. It answers steps of a run", status="found, not tested until you use it" if ok else "not set up", use=f"run auto RUN --with {k}") for k, ok in ready.items()]
    print(json.dumps(found, indent=2) if ctx.args.json else "\n".join(f"{f['name'].ljust(10)} {f['status']}\n{' '*11}Reads: {f['reads']}\n{' '*11}Use: {f['use']}" for f in found))


@option("--yes", action="store_true", help="save it. Without this you only see what would change")
@option("repository", metavar="OWNER/NAME")
@command("integrations github", "Read issues and pull requests into a dataset. Reads only, keeps no names", writes=True)
def github_(ctx):
    a = ctx.args
    record, change, complete = github.sync(ctx.project, a.repository, preview=not a.yes)
    if change is None:
        ctx.say(f"{record} is up to date.", dict(record=record, changed=False))
        return
    again = ", ".join(change.impact["reopened"]) if change.impact else ""
    ctx.say((f"Saved as {record}." if a.yes else "This is a preview. Nothing was saved. To save it, add --yes.")+("" if complete else " Only the newest 1,000 were read.")+(f"\nNeeds review {'now' if a.yes else 'then'}: {again}" if again else ""),
            dict(record=record, changed=True, saved=a.yes, complete=complete, reopened=change.impact["reopened"] if change.impact else []))


@option("--write", action="store_true", help="also allow adding records")
@command("mcp", "Serve this project to an assistant over the Model Context Protocol", writes=True)
def mcp_(ctx):
    mcp.serve(ctx.project, ctx.args.write)
