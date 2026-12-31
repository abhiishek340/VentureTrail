"""Ask in plain words, and carry a goal through steps with checks and approvals."""
import json
import re
import signal
import sys
import threading
import time
from pathlib import Path

from . import auto_run, background, castmate, catalog, choose, council, memory, roles, runners, runs, workflows
from .commands import command, group, option
from .values import require

group("run", "Work on a goal in steps: hand out, check, approve, stop, resume")
group("workflows", "Ready-made plans for common goals")
group("agents", "The roles that steps are handed to")
group("council", "Put one question to several models and keep where they disagree")
group("castmate", "Hand one text to several model programs at once, read-only")

LIMITS = (("--calls", int, "most model calls (default 12)"), ("--minutes", float, "most minutes for `run auto` (default 30)"), ("--usd", float, "most dollars, for runners that report cost"),
          ("--tokens", int, "most tokens, in and out. A call that reports none keeps its share set aside"), ("--max-steps", int, f"most steps, with those added later (default and most {workflows.MAX_STEPS})"),
          ("--attempts", int, "most tries for one step (default 3)"), ("--at-once", int, "steps that models work on at the same time (default 2)"))


def limited(run):
    for name, kind, text in LIMITS:
        run = option(name, type=kind, help=text)(run)
    return run


def limits(args):
    return dict({k: getattr(args, k) for k in ("calls", "minutes", "usd", "tokens", "attempts", "at_once")}, steps=args.max_steps)


def plan_text(steps):
    out = []
    for n, wave in enumerate(workflows.waves(steps), 1):
        for step in (s for s in steps if s["key"] in wave):
            who = "worked out here" if step.get("auto") else roles.ROLES[step["role"]]["name"]
            marks = "".join((f", with {step['skill']}" if step.get("skill") else "", ", then you approve" if step.get("gate") else "", f", changes something outside: {step['effect']}" if step.get("effect") else ""))
            out.append(f"  {n}. {step['key']}: {step['do']} ({who}{marks})")
    return "\n".join(out)


@limited
@option("--start", action="store_true", help="record the plan as a run")
@option("--offline", action="store_true", help="ask no model, even when VENTURETRAIL_ROUTER names one")
@option("--model", help="the model for --with, for example haiku")
@option("--with", dest="runner", choices=runners.RUNNERS, help="let a model choose the skills. Sends the request and the short list of skills. Default: VENTURETRAIL_ROUTER, for example claude:haiku")
@option("--workflow", metavar="WORKFLOW", help="use this one instead of choosing")
@option("--skill", action="append", default=[], metavar="SKILL", help="use this skill. May be given several times")
@option("wish", nargs="+", metavar="REQUEST")
@command("ask", "Say what you want. Answers from memory, or shows a plan with the skills it would use", writes=True)
def ask(ctx):
    a, request = ctx.args, " ".join(ctx.args.wish)
    if not a.start and not a.workflow and not a.skill and asks_memory(request):
        found = memory.recall(ctx.project, request, memory.shared_records(ctx.ledger))
        if found["lines"]:
            ctx.say("From what is recorded:\n"+"\n".join(f"- {l}" for l in found["lines"]), dict(found, kind="answer"))
            return None
    skills, flows, found = catalog.load(), workflows.load(), None
    runner, model = choose.asked_for(a.runner, a.model, a.offline)
    if not a.workflow and not a.skill:
        found = choose.choose(request, skills, flows, near=None if a.offline else choose.embed.chosen(None), runner=runner, model=model, tell=lambda text: print(text, file=sys.stderr))
    plan = workflows.compile_plan(request, skills, flows, a.workflow, a.skill, found)
    if not plan["plan"]:
        near = "".join(f"\n  {g['id'].ljust(30)} {skills[g['id']]['summary']}" for g in plan.get("guesses", ())[:3])
        flow = plan.get("near")
        near += f"\n  {flow['id'].ljust(30)} {flows[flow['id']]['summary']} (a ready-made plan: add --workflow {flow['id']})" if flow else ""
        ctx.say(f"{plan['note']}"+(f"\nLoosely related, these are guesses:{near}" if near else "")+"\nNothing was started.", dict(kind="none", **plan))
        return 1
    calls = sum(not s.get("auto") for s in plan["plan"])
    if a.start:
        result = runs.start(ctx.project, request, plan["plan"], plan["source"], limits(a), dict(limits=plan["limits"], wants=plan["wants"]), a.request)
        runs.work_out(ctx.project, result.record)
        ctx.say(f"Started {result.record}.\n\n{board_text(runs.board(ctx.project, result.record))}", dict(kind="run", run=result.record, plan=plan))
        return None
    out = [f"Plan ({'workflow '+plan['source'] if plan['workflow'] else 'put together from skills'}):", plan_text(plan["plan"])]
    if plan["workflow"] and plan["workflow"].get("reason"):
        out.append(f"Chosen because: {plan['workflow']['reason']}")
    elif plan["workflow"] and plan["workflow"].get("because"):
        out.append("Chosen because of these words: "+", ".join(plan["workflow"]["because"]))
    elif plan["skills"]:
        out += [f"{f['id']}: {f['reason']}" if f.get("reason") else f"{f['id']} matched {', '.join(f['because'])}" for f in plan["skills"][:3]]
    out += [f"Limits found: {'; '.join(l['text'] for l in plan['limits'])}"] if plan["limits"] else []
    out += [f"It would help to know: {'; '.join(plan['inputs'][:5])}"] if plan["inputs"] else []
    out += [f"You get: {'; '.join(plan['outputs'][:5])}"] if plan["outputs"] else []
    out += [plan["note"]] if plan["note"] and not plan["workflow"] else []
    out += [choose.spent(plan)] if plan.get("usage") else []
    out.append(f"Effort: {calls} step(s) of thinking. Nothing has started. To start: add --start")
    ctx.say("\n".join(out), dict(kind="plan", **plan))
    return None


def asks_memory(request):
    text = request.casefold()
    return any(re.search(pattern, text) for kind, pattern in memory.KINDS if kind != "decided") or bool(re.search(r"\b(?:did|have|had|has) (?:we|i|you)\b.*\b(?:decide|decided|choose|chosen|agree|agreed|say|said)\b", text)) \
        or bool(re.search(r"^(?:what|which|who|when)\b.*\b(?:did|was|were|do) (?:we|i|our)\b", text))


SIGNS = {"done": "✓", "skipped": "–", "ready": "→", "again": "↻", "approve": "?", "started": "…", "waiting": " ", "failed": "!", "rejected": "!", "unknown": "?"}


def board_text(view):
    out = [f"{view['run']} · {view['goal']}", f"{view['state']}"+(f": {view['stopped']}" if view["stopped"] else "")]
    out += [f" {SIGNS[i['state']]} {i['key'].ljust(26)} {i['state'].ljust(9)} {i['record'] or ''}{'  '+i['why'] if i['why'] else ''}{'  taken over from '+i['reused'] if i.get('reused') else ''}" for i in view["steps"]]
    unanswered = [o for o in view["objections"] if not o["answer"]]
    out += [f"\nOpen objections: {len(unanswered)}. The strongest: {unanswered[0]['text']}"] if unanswered else []
    out += ["\nDisagreements:\n"+"\n".join(f"- {d}" for d in view["disagreements"])] if view["disagreements"] else []
    u = view["used"]
    out += [f"\nModel calls: {u['calls']} of {view['limits']['calls']}. Reported cost: ${u['usd']:.4f}"+(f", unknown for {u['unknown']}" if u["unknown"] else "")] if u["calls"] else []
    t = view["tokens"]
    out += [f"Tokens: {t['known']}"+(f" of {view['limits']['tokens']:g}" if view["limits"].get("tokens") else "")+(f", unknown for {t['unknown']}" if t["unknown"] else "")] if u["calls"] else []
    out += [f"\nMore steps are proposed ({len(view['proposals'])}). Read them: run extend {view['run']}"] if view["proposals"] else []
    if view["ready"]:
        out.append(f"\nNext: run next {view['run']}")
    return "\n".join(out)


@command("run list", "List the runs of this project")
def list_(ctx):
    rows = ctx.ledger.rows()
    states = ctx.project.states(rows)
    found = [runs.board(ctx.project, k, rows, states) for k, r in rows.items() if r["type"] == "run" and r["op"] != "retract"]
    ctx.say("\n".join(f"{v['run'].ljust(8)} {v['state'].ljust(15)} {sum(i['state'] in ('done', 'skipped') for i in v['steps'])}/{len(v['steps'])}  {v['goal']}" for v in found)
            or "No runs yet. Begin with: ask \"what you want\"", found)


@option("run")
@command("run show", "Show where each step of a run stands")
def show(ctx):
    view = runs.board(ctx.project, ctx.args.run)
    ctx.say(board_text(view), view)


@option("run")
@command("run report", "Print the results of a run as a document, answer first")
def report(ctx):
    print(runs.report(ctx.project, ctx.args.run))


@option("--all", action="store_true", help="every step that can start now, for working in parallel")
@option("--by", default="assistant", help="who works on it")
@option("step", nargs="?")
@option("run")
@command("run next", "Hand out the next step: prints what the role needs and marks it as started", writes=True)
def next_(ctx):
    a = ctx.args
    runs.work_out(ctx.project, a.run)
    view = runs.board(ctx.project, a.run)
    keys = [a.step] if a.step else view["ready"] if a.all else view["ready"][:1]
    if not keys:
        ctx.say(f"Nothing can start now.\n\n{board_text(view)}", dict(view, packets={}))
        return
    packets = {}
    for key in keys:
        runs.begin(ctx.project, a.run, key, a.by)
        packets[key] = runs.packet(ctx.project, a.run, key)
    ctx.say("\n".join(f"{text}\nWhen finished: run done {a.run} {key} ANSWER.json (or - to read it from standard input)\n" for key, text in packets.items()), dict(run=a.run, packets=packets))


@option("--by", default="assistant")
@option("file", help="the answer as JSON, or - for standard input")
@option("step")
@option("run")
@command("run done", "Check an answer against what the role has to deliver, and record it", writes=True)
def done_(ctx):
    from .cli import read_json
    a = ctx.args
    result = runs.finish(ctx.project, a.run, a.step, read_json(a.file), a.by, request=a.request)
    runs.work_out(ctx.project, a.run)
    view = runs.board(ctx.project, a.run)
    ctx.say(f"Recorded as {result.record}.\n\n{board_text(view)}", view)


@option("--by", default="assistant")
@option("--why", required=True)
@option("step")
@option("run")
@command("run failed", "Say that a step did not work, so it can be tried again", writes=True)
def failed(ctx):
    a = ctx.args
    runs.fail(ctx.project, a.run, a.step, a.why, a.by)
    view = runs.board(ctx.project, a.run)
    ctx.say(board_text(view), view)


@option("--why", default="It was handed out and never came back")
@option("step")
@option("run")
@command("run release", "Free a step that was handed out and never came back", writes=True)
def release(ctx):
    a = ctx.args
    runs.release(ctx.project, a.run, a.step, a.why, "operator")
    view = runs.board(ctx.project, a.run)
    ctx.say(board_text(view), view)


@option("--reject", action="store_true")
@option("--code", help="the version code shown with the result")
@option("--note", default="")
@option("--by", help="your name")
@option("step")
@option("run")
@command("run approve", "Read a result and decide on it. Without --code it only shows the result", writes=True)
def approve(ctx):
    a, rows = ctx.args, ctx.ledger.rows()
    ctx.project.get(a.run, rows)
    row = runs.steps_of(rows, a.run).get(a.step)
    require(row and row["data"]["phase"] == "done", f"{a.step} has no result to decide on")
    code = ctx.project.content(row["record"], rows)
    if not a.code:
        ctx.say("\n".join(runs.tell(k, v) for k, v in row["data"]["result"].items())+f"\nVersion code: {code}\nA person who has read this can approve it with:\n"
                f"  run approve {a.run} {a.step} --by NAME --note \"...\" --code {code}\nTo turn it down, add --reject.", dict(record=row["record"], result=row["data"]["result"], code=code))
        return
    require(a.by and a.note.strip(), "Give --by with your name and --note with your reason")
    ctx.project.review(row["record"], a.by, "rejected" if a.reject else "approved", a.note, a.code, a.request)
    runs.work_out(ctx.project, a.run)
    view = runs.board(ctx.project, a.run)
    ctx.say(board_text(view), view)


@option("--note", required=True, help="how you know")
@option("--happened", choices=("yes", "no"), required=True)
@option("step")
@option("run")
@command("run settle", "Say whether an interrupted outside action really happened", writes=True)
def settle(ctx):
    a = ctx.args
    runs.settle(ctx.project, a.run, a.step, a.happened == "yes", a.note, "operator")
    view = runs.board(ctx.project, a.run)
    ctx.say(board_text(view), view)


@option("--why", required=True)
@option("step")
@option("run")
@command("run skip", "Leave a step out, with a reason", writes=True)
def skip(ctx):
    a = ctx.args
    runs.skip(ctx.project, a.run, a.step, a.why, "operator")
    view = runs.board(ctx.project, a.run)
    ctx.say(board_text(view), view)


@option("--why", default="Stopped by a person")
@option("run")
@command("run stop", "Stop a run. A `run auto` in another window ends within a second or two", writes=True)
def stop(ctx):
    runs.stop(ctx.project, ctx.args.run, ctx.args.why)
    ctx.say(f"{ctx.args.run} is stopped. Results so far are kept.", dict(run=ctx.args.run, stopped=ctx.args.why))


@option("--add", action="store_true", help="add them. Without this they are only shown")
@option("run")
@command("run keep", "Turn suggested tasks and lessons of a run into records", writes=True)
def keep(ctx):
    a = ctx.args
    found = runs.proposals(ctx.project, a.run)
    text = "\n".join(f"- {p['type']}: {p['data'].get('title') or p['data'].get('statement')}" for p in found) or "This run suggests nothing new."
    if a.add:
        found = [dict(p, record=ctx.project.add(p["type"], p["data"], [{"from": p["step"], "field": "result"}], reason=f"Kept from {a.run}").record) for p in found]
    ctx.say(text+("" if a.add or not found else "\n\nNothing was added yet. To add these, repeat with --add"), found)


SPEC = "RUNNER[:MODEL]"


def per_step(given):
    out = {}
    for item in given or ():
        key, sign, spec = item.partition("=")
        require(sign and key and spec, f"Write --step as KEY={SPEC}, such as numbers=claude:haiku")
        runners.parse(spec)
        out[key] = spec
    return out


@option("--yes", action="store_true", help="send it. Without this you only see what would be sent")
@option("--background", action="store_true", help="go on after this window closes (macOS and Linux). See: run watch, run cancel")
@option("--planner", metavar=SPEC, help="ask this model once, at the end, whether steps are missing. They only join if you accept them")
@option("--fallback", action="append", default=[], metavar=SPEC, help="use this one when another is busy or fails. May be given several times")
@option("--step", action="append", dest="steps", metavar=f"KEY={SPEC}", help="use this one for one step. May be given several times")
@option("--reviewer", metavar=SPEC, help="use this one for steps that check the work of others")
@option("--timeout", type=float, default=300, help="seconds for one answer")
@option("--model")
@option("--with", dest="runner", metavar=SPEC, required=True, help=f"one of {', '.join(runners.RUNNERS)}, with a model if you like, such as claude:haiku")
@option("run")
@command("run auto", "Let a model work through the thinking steps. Sends project text to the provider you name", writes=True)
def auto(ctx):
    a = ctx.args
    runner, model = runners.parse(a.runner)
    require(not (model and a.model), "Name the model once, either after the colon or with --model")
    model = model or a.model
    named = dict(reviewer=a.reviewer, per_step=per_step(a.steps), fallback=a.fallback, planner=a.planner)
    choice = auto_run.Choice(f"{runner}:{model}" if model else runner, **named)
    runs.work_out(ctx.project, a.run)
    plan = auto_run.outlook(ctx.project, a.run, choice)
    if not a.yes:
        out = [f"This would send project text to {', and '.join(plan['to']) or runners.goes_to(runner)}."]
        out += [f"- {s['key']} ({roles.ROLES[s['role']]['name']}, {runners.label(s['by'])}): about {s['characters']} characters" for s in plan["now"]] or ["No step can be sent now."]
        out += [f"Then up to {plan['later']} more steps as results come in."] if plan["later"] else []
        out += [f"Left for you or your coding assistant: {', '.join(plan['by_hand'])}"] if plan["by_hand"] else []
        out.append(f"At most {plan['calls_left']} more calls and {plan['minutes']:g} minutes. To see the exact text: run next {a.run}\nNothing was sent. To send it, add --yes")
        ctx.say("\n".join(out), dict(plan, to=', and '.join(plan['to']) or runners.goes_to(runner), sent=False))
        return None
    if a.background:
        found = background.start(ctx.project, a.run, dict(named, runner=runner, model=model, timeout=a.timeout))
        ctx.say(f"{a.run} goes on in the background (process {found['pid']}). You can close this window.\nSee it: run watch {a.run}\nEnd it: run cancel {a.run}\nLog: {found['log']}", found)
        return None
    return interruptible(lambda: work_on(ctx, runner, model, named))


def work_on(ctx, runner, model, named):
    a = ctx.args
    result = auto_run.drive(ctx.project, a.run, runner, model, a.timeout, tell=(lambda text: None) if a.json else lambda text: print(text, flush=True), **named)
    ctx.say(f"\nEnded: {result['why']}\n\n{board_text(result['view'])}", result)
    return 0 if result["view"]["state"] in ("finished", "needs a person") else 1


@option("--once", action="store_true", help="show it once and end")
@option("run")
@command("run watch", "Follow the work on a run. Closing this does not end the work")
def watch(ctx):
    a = ctx.args
    found = background.look(ctx.project, a.run)
    if a.json or a.once or not found["working"]:
        ctx.say(f"{worker_text(found)}\n\n{board_text(runs.board(ctx.project, a.run))}"+("\n\nLast lines of the log:\n"+"\n".join(found["lines"]) if found["lines"] else ""), dict(found, view=runs.board(ctx.project, a.run)))
        return
    print(worker_text(found)+"\nCtrl+C ends this view, not the work.\n\n"+"\n".join(found["lines"]), flush=True)
    log, warned = Path(found["log"]), False
    seen = log.stat().st_size if log.exists() else 0
    while found["working"]:
        time.sleep(.5)
        found = background.look(ctx.project, a.run)
        size = log.stat().st_size if log.exists() else 0
        if size != seen:
            print("\n".join(background.tail(log, seen if size > seen else 0)), flush=True)
            seen = size
        if (found["quiet"] or 0) > background.SILENT and not warned:
            print(worker_text(found), flush=True)
            warned = True
    print("\n"+worker_text(found)+"\n\n"+board_text(runs.board(ctx.project, a.run)))


def worker_text(found):
    if found["working"]:
        silent = f". No sign of life for {found['quiet']:.0f} seconds, so it may hang" if (found["quiet"] or 0) > background.SILENT else ""
        return f"Being worked on {'in the background' if found['kind'] == 'background' else 'in another window'}, process {found['pid']}, since {found['begun'][:16]}{silent}"
    if found["crashed"]:
        return f"Nobody is working on it. The last worker died without ending. To clean up: run cancel {found['run']}. To go on: run auto {found['run']} --with ..."
    return "Nobody is working on it"+(f". The last work ended {found['ended'][:16]}" if found.get("ended") else "")


@option("run")
@command("run cancel", "End the work on a run, also in the background. The run can go on later", writes=True)
def cancel(ctx):
    found = background.cancel(ctx.project, ctx.args.run)
    ctx.say(f"{found['said']}."+(f" Given back: {', '.join(found['freed'])}." if found["freed"] else "")+f"\n\n{board_text(runs.board(ctx.project, ctx.args.run))}", found)


@option("run")
@command("run saved", "List the saved states of a run. Each finished step is one")
def saved(ctx):
    found = runs.saved(ctx.project, ctx.args.run)
    ctx.say("\n".join(f"{str(p['revision']).rjust(6)}  {p['at'][:16]}  {p['step'].ljust(26)} {p['record'].ljust(8)} {p['now']}, by {p['by']}" for p in found)+f"\n\nTo try another way from one of them: run fork {ctx.args.run} --at STEP"
            if found else "No step is finished yet.", found)


@option("--at", required=True, metavar="STEP", help="the step after which the copy begins, or a number from `run saved`")
@option("run")
@command("run fork", "Start a new run from a saved state of another. The original stays as it is", writes=True)
def fork(ctx):
    found = runs.fork(ctx.project, ctx.args.run, ctx.args.at, ctx.args.request)
    runs.work_out(ctx.project, found["run"])
    out = [f"Started {found['run']} from {found['source']} as it was after {found['at']}. Taken over: {', '.join(found['reused']) or 'nothing'}."]
    out += [f"Not taken over: {k}. {why}." for k, why in found["left_out"].items()]
    out += [f"Careful: {found['source']} already did or tried {', '.join(found['effects'])}. Decide whether that should happen a second time."] if found["effects"] else []
    out.append("Approvals were not taken over.")
    ctx.say("\n".join(out)+f"\n\n{board_text(runs.board(ctx.project, found['run']))}", found)


@option("--by", default="operator", help="who decides or proposes")
@option("--yes", action="store_true", help="send it. Without this you only see what would be sent")
@option("--with", dest="runner", metavar=SPEC, help="ask this model whether steps are missing")
@option("--why", default="", help="with --propose: what is missing without these steps")
@option("--propose", metavar="FILE", help="propose the steps in this JSON file, or - for standard input")
@option("--reject", metavar="CODE")
@option("--accept", metavar="CODE", help="let the proposed steps join the run")
@option("run")
@command("run extend", "Read, make, accept or turn down proposals for more steps", writes=True)
def extend(ctx):
    from .cli import read_json
    a, project = ctx.args, ctx.project
    require(sum(bool(x) for x in (a.accept, a.reject, a.propose, a.runner)) <= 1, "Use one of --accept, --reject, --propose and --with at a time")
    if a.accept or a.reject:
        runs.decide(project, a.run, a.accept or a.reject, bool(a.accept), a.by)
        view = runs.board(project, a.run)
        ctx.say(board_text(view), view)
        return
    if a.propose:
        code = runs.propose(project, a.run, read_json(a.propose), a.why, a.by)
        ctx.say(f"Proposed. To let these steps join: run extend {a.run} --accept {code}", dict(code=code))
        return
    if a.runner:
        runner, model = runners.parse(a.runner)
        if not a.yes:
            ctx.say(f"This would send the goal and results of {a.run} to {runners.goes_to(runner)}. Nothing was sent. To send it, add --yes", dict(to=runners.goes_to(runner), sent=False))
            return
        auto_run.drive(project, a.run, runner, model, planner=a.runner, plan_only=True, tell=(lambda text: None) if a.json else lambda text: print(text, flush=True))
    found = runs.board(project, a.run)["proposals"]
    ctx.say("\n\n".join(f"Proposal {p['code']} by {p['by']}: {p['why']}\n"+"\n".join(f"  {s['key']}: {s['do']} ({roles.ROLES[s['role']]['name']}, after {', '.join(s['needs']) or 'nothing'})" for s in p["steps"])
                          + f"\nTo accept: run extend {a.run} --accept {p['code']}\nTo turn down: run extend {a.run} --reject {p['code']}" for p in found) or "No open proposals.", found)


# Several models -----------------------------------------------------------------------

@limited
@option("--yes", action="store_true", help="send it. Without this you only see who would be asked")
@option("--timeout", type=float, default=300, help="seconds for one answer")
@option("--fallback", action="append", default=[], metavar=SPEC, help="use this one when another is busy or fails")
@option("--chair", metavar=SPEC, help="who writes the summary (default: the first model)")
@option("--as", dest="views", metavar="VIEWS", default="", help=f"sides to look from, with commas: {', '.join(council.VIEWS)}")
@option("--with", dest="runner", metavar="MODELS", required=True, help="the models, with commas, such as claude:haiku,codex")
@option("question", nargs="+", metavar="QUESTION")
@command("council ask", "Ask several models: alone first, then about each other's points, then a summary that keeps the disputes", writes=True)
def council_ask(ctx):
    a, question = ctx.args, " ".join(ctx.args.question)
    specs, views = ([x.strip() for x in v.split(",") if x.strip()] for v in (a.runner, a.views))
    steps = council.plan(specs, views, a.chair)
    if not a.yes:
        to = list(dict.fromkeys(runners.goes_to(runners.parse(s)[0]) for s in [*(s["with"] for s in steps), *a.fallback]))
        out = [f"This would send the question and matching records to {', and '.join(to)}."]
        out += [f"- {s['seat']['letter']}: {council.VIEWS[s['seat']['view']]['name']}, {runners.label(s['with'])}" for s in steps if s["role"] == "council-opening"]
        out.append(f"{len(steps)} calls: each answers alone, each answers the others, one summary by {runners.label(steps[-1]['with'])}. Nothing was sent. To send it, add --yes")
        ctx.say("\n".join(out), dict(steps=steps, to=to, sent=False))
        return None
    return interruptible(lambda: council_work(ctx, question, specs, views, steps))


def council_work(ctx, question, specs, views, steps):
    a = ctx.args
    run = council.convene(ctx.project, question, specs, views, a.chair, limits(a), a.request)
    runner, model = runners.parse(specs[0])
    print(f"{run}: {len(steps)} calls", file=sys.stderr, flush=True)
    result = auto_run.drive(ctx.project, run, runner, model, a.timeout, tell=(lambda text: None) if a.json else lambda text: print(text, flush=True), fallback=a.fallback)
    state = result["view"]["state"]
    ctx.say(f"\n{council.report(ctx.project, run)}"+("" if state == "finished" else f"\nEnded early: {result['why']}\nTo go on: run auto {run} --with {specs[0]} --yes"), dict(council.outcome(ctx.project, run), state=state, why=result["why"], used=result["view"]["used"]))
    return 0 if state == "finished" else 1


@option("run")
@command("council show", "Print what a council agreed on, what stays disputed and the minority view")
def council_show(ctx):
    found = council.outcome(ctx.project, ctx.args.run)
    ctx.say(council.report(ctx.project, ctx.args.run), found)


@command("council views", "List the sides a council can look from, with their questions", offline=True)
def council_views(ctx):
    print(json.dumps(council.VIEWS, indent=2) if ctx.args.json else "\n\n".join(f"{k}: {v['name']}\n"+"\n".join(f"  - {q}" for q in v["asks"])+f"\n  Evidence: {v['basis']}" for k, v in council.VIEWS.items())
          + "\n\nThese are sides to look from. None stands for a real person.")


@command("castmate list", "List the model programs and models that can be asked, and which are installed", offline=True)
def castmate_list(ctx):
    reg = castmate.load_registry()
    rows = castmate.listed(reg)
    if ctx.args.json:
        print(json.dumps({"castmates": rows, "groups": reg["groups"], "tools": sorted(reg["tools"])}, indent=2))
        return
    print("\n".join(f"{r['castmate'].ljust(18)} {r['note'].ljust(42)} {'installed' if r['installed'] else 'missing'} read-only:{r['readOnly']}{'' if r['verified'] else ' unverified'}" for r in rows)
          + "\n\nGroups:\n"+"\n".join(f"  {name.ljust(10)} {', '.join(members)}" for name, members in reg["groups"].items())
          + "\n\nAny tool also works alone or as tool:model[@effort]: "+", ".join(sorted(reg["tools"]))+f"\nYour own go in {castmate.config_file()}")


@option("castmates", nargs="+", metavar="CASTMATE")
@command("castmate test", "Ask each one for the word OK, to see whether it is installed and signed in", offline=True)
def castmate_test(ctx):
    return interruptible(lambda: probe_all(ctx.args.castmates))


def probe_all(names):
    found = castmate.probe(castmate.load_registry(), ",".join(names))
    print("\n".join(f"{'ok  ' if fine else 'FAIL'} {label}{' (' if fine else ': '}{text}{')' if fine else ''}" for label, fine, text in found))
    return 0 if all(fine for _, fine, _ in found) else 1


@option("--yes", action="store_true", help="send it. Without this you only see who would be asked")
@option("--out", metavar="FOLDER", help="a new folder for the answers (default: one in .venturetrail/castmate)")
@option("--cwd", metavar="FOLDER", help="let them read this folder. Everything in it can reach the provider")
@option("--timeout", type=float, help="seconds for each (default 540)")
@option("--file", required=True, help="the text to send, or - for standard input")
@option("--with", dest="castmates", required=True, metavar="CASTMATES", help="names from `castmate list`, with commas, or tool:model[@effort]")
@command("castmate run", "Hand one text to several model programs at once. They cannot change files", offline=True)
def castmate_run(ctx):
    return interruptible(lambda: castmate_send(ctx.args))


def castmate_send(a):
    reg = castmate.load_registry()
    chosen = castmate.expand(a.castmates, reg)
    if not a.yes:
        print(f"This would send {a.file} to {', and '.join(castmate.sends_to(reg, chosen))}"+(f", and let them read {a.cwd}" if a.cwd else "")+". Nothing was sent. To send it, add --yes")
        print("".join(f"Note: {w}\n" for w in castmate.warnings(reg, chosen, bool(a.cwd))), end="")
        return 0
    try:
        prompt = Path(a.file).read_text(encoding="utf-8") if a.file != "-" else sys.stdin.read()
    except (OSError, UnicodeDecodeError) as error:
        raise ValueError(f"Cannot read {a.file}: {error}") from None
    for text in castmate.warnings(reg, chosen, bool(a.cwd)):
        print(f"castmate: note: {text}", file=sys.stderr)
    require(a.timeout is None or a.timeout > 0, "--timeout must be above zero")
    manifest = castmate.run(reg, a.castmates, prompt, a.timeout, a.cwd, a.out)
    print(json.dumps(manifest, indent=2) if a.json else "\n".join(f"{r['status'].ljust(8)} {r['label'].ljust(20)} {r.get('durationS', '-')}s  {r.get('outputFile') or r.get('error') or ''}"+(f"\n         hint: {r['hint']}" if r.get("hint") else "")
                                                                   for r in manifest["castmates"])+f"\n\nAnswers: {manifest['outDir']}\nTo show them to a run: castmate keep {manifest['outDir']} --run RUN")
    if manifest["aborted"]:
        raise KeyboardInterrupt
    return 0 if any(r["status"] == "success" for r in manifest["castmates"]) else 1


def interruptible(work):
    """Treat a closing terminal like Ctrl+C, so that no model program is left running. Ends with the usual code for the signal."""
    got = [signal.SIGINT]

    def react(number, _):
        got[0] = number
        raise KeyboardInterrupt
    here = threading.current_thread() is threading.main_thread()
    before = {s: signal.signal(s, react) for s in (getattr(signal, n, None) for n in ("SIGTERM", "SIGHUP")) if s} if here else {}
    try:
        return work()
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 128+int(got[0])
    finally:
        for number, old in before.items():
            signal.signal(number, old)


@option("--run", required=True, dest="run_")
@option("folder", help="the folder that `castmate run` named")
@command("castmate keep", "Record the answers as opinions of models and show them to the steps of a run", writes=True)
def castmate_keep(ctx):
    found = castmate.keep(ctx.project, ctx.args.run_, ctx.args.folder)
    ctx.say(f"Recorded: {', '.join(found['kept']) or 'nothing'}. Steps of {found['run']} that see what is recorded will see them, marked as opinions."+"".join(f"\nLeft out {k}: {why}" for k, why in found["skipped"].items()), found)


@command("workflows list", "List ready-made plans", offline=True)
def workflow_list(ctx):
    found = workflows.load()
    print(json.dumps(list(found.values()), indent=2, ensure_ascii=False) if ctx.args.json else "\n".join(f"{k.ljust(26)} {w['summary']}" for k, w in found.items()) or "None installed")


@option("workflow")
@command("workflows show", "Show the steps of a plan", offline=True)
def workflow_show(ctx):
    w = workflows.get(ctx.args.workflow)
    print(json.dumps(w, indent=2, ensure_ascii=False) if ctx.args.json else f"{w['name']}\n{w['summary']}\n\nUse when: {'; '.join(w['use_when'])}\nNot when: {'; '.join(w['not_when'])}\n"
          f"Needs: {'; '.join(w['inputs'])}\nGives: {'; '.join(w['outputs'])}\n\n{plan_text(workflows.expand(w['steps'], workflows.load(), (w['id'],)))}")


@command("workflows check", "Check every plan for missing steps, loops and unsafe order", offline=True)
def workflow_check(ctx):
    skills, found = catalog.load(everything=True), workflows.load()
    wrong = {k: workflows.problems(w, skills, found) for k, w in found.items()}
    wrong = {k: p for k, p in wrong.items() if p}
    print(json.dumps(wrong) if ctx.args.json else "\n".join(f"{k}: {'; '.join(p)}" for k, p in wrong.items()) or f"{len(found)} workflows checked, no problems")
    return 1 if wrong else 0


@option("role", nargs="?")
@command("agents list", "List the roles, or what one of them sees, may do and must deliver", offline=True)
def agents(ctx):
    a = ctx.args
    if a.role:
        who = roles.contract(a.role)
        print(json.dumps(who, indent=2) if a.json else f"{who['name']}\n{who['job']}\n\nSees: {', '.join(who['sees'])}\nMay: {', '.join(who['may']).replace('_', ' ') or 'only think and write'}\n"
              "Must deliver:\n"+"\n".join(f"  {k}: {v}" for k, v in roles.shape(a.role).items()))
        return
    print(json.dumps(list(roles.ROLES.values()), indent=2) if a.json else "\n".join(f"{k.ljust(22)} {r['job']}" for k, r in roles.ROLES.items())
          + "\n\nThese are contracts for one step each. They are played by you, your assistant or a model you name. No role stands for a real person.")


@command("agents runners", "Show which models can be used from here", offline=True)
def list_runners(ctx):
    found = runners.available()
    print(json.dumps(found) if ctx.args.json else "\n".join(f"{k.ljust(10)} {('found' if ok else 'not set up').ljust(11)} sends to {runners.goes_to(k)}" for k, ok in found.items())
          + "\n\nFound means the program or key is present. Whether the account works shows on the first call.")
