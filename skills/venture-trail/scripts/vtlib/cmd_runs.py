"""Ask in plain words, and carry a goal through steps with checks and approvals."""
import json
import re

from . import auto_run, catalog, memory, roles, runners, runs, workflows
from .commands import command, group, option
from .values import require

group("run", "Work on a goal in steps: hand out, check, approve, stop, resume")
group("workflows", "Ready-made plans for common goals")
group("agents", "The roles that steps are handed to")

LIMITS = (("--calls", int, "most model calls (default 12)"), ("--minutes", float, "most minutes for `run auto` (default 30)"), ("--usd", float, "most dollars, for runners that report cost"),
          ("--attempts", int, "most tries for one step (default 3)"), ("--at-once", int, "steps that models work on at the same time (default 2)"))


def limited(run):
    for name, kind, text in LIMITS:
        run = option(name, type=kind, help=text)(run)
    return run


def limits(args):
    return {k: getattr(args, k) for k in ("calls", "minutes", "usd", "attempts", "at_once")}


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
    skills = catalog.load()
    plan = workflows.compile_plan(request, skills, workflows.load(), a.workflow, a.skill)
    if not plan["plan"]:
        near = "".join(f"\n  {g['id'].ljust(30)} {skills[g['id']]['summary']}" for g in plan.get("guesses", ())[:3])
        ctx.say(f"{plan['note']}"+(f"\nLoosely related, these are guesses:{near}" if near else "")+"\nNothing was started.", dict(kind="none", **plan))
        return 1
    calls = sum(not s.get("auto") for s in plan["plan"])
    if a.start:
        result = runs.start(ctx.project, request, plan["plan"], plan["source"], limits(a), dict(limits=plan["limits"], wants=plan["wants"]), a.request)
        runs.work_out(ctx.project, result.record)
        ctx.say(f"Started {result.record}.\n\n{board_text(runs.board(ctx.project, result.record))}", dict(kind="run", run=result.record, plan=plan))
        return None
    out = [f"Plan ({'workflow '+plan['source'] if plan['workflow'] else 'put together from skills'}):", plan_text(plan["plan"])]
    if plan["workflow"] and plan["workflow"].get("because"):
        out.append("Chosen because of these words: "+", ".join(plan["workflow"]["because"]))
    elif plan["skills"]:
        out += [f"{f['id']} matched {', '.join(f['because'])}" for f in plan["skills"][:3]]
    out += [f"Limits found: {'; '.join(l['text'] for l in plan['limits'])}"] if plan["limits"] else []
    out += [f"It would help to know: {'; '.join(plan['inputs'][:5])}"] if plan["inputs"] else []
    out += [f"You get: {'; '.join(plan['outputs'][:5])}"] if plan["outputs"] else []
    out += [plan["note"]] if plan["note"] and not plan["workflow"] else []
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
    out += [f" {SIGNS[i['state']]} {i['key'].ljust(26)} {i['state'].ljust(9)} {i['record'] or ''}{'  '+i['why'] if i['why'] else ''}" for i in view["steps"]]
    unanswered = [o for o in view["objections"] if not o["answer"]]
    out += [f"\nOpen objections: {len(unanswered)}. The strongest: {unanswered[0]['text']}"] if unanswered else []
    out += ["\nDisagreements:\n"+"\n".join(f"- {d}" for d in view["disagreements"])] if view["disagreements"] else []
    u = view["used"]
    out += [f"\nModel calls: {u['calls']} of {view['limits']['calls']}. Reported cost: ${u['usd']:.4f}"+(f", unknown for {u['unknown']}" if u["unknown"] else "")] if u["calls"] else []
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


@option("--yes", action="store_true", help="send it. Without this you only see what would be sent")
@option("--timeout", type=float, default=300, help="seconds for one answer")
@option("--model")
@option("--with", dest="runner", choices=runners.RUNNERS, required=True)
@option("run")
@command("run auto", "Let a model work through the thinking steps. Sends project text to the provider you name", writes=True)
def auto(ctx):
    a = ctx.args
    runs.work_out(ctx.project, a.run)
    plan = auto_run.outlook(ctx.project, a.run)
    if not a.yes:
        out = [f"This would send project text to {runners.goes_to(a.runner)}."]
        out += [f"- {s['key']} ({roles.ROLES[s['role']]['name']}): about {s['characters']} characters" for s in plan["now"]] or ["No step can be sent now."]
        out += [f"Then up to {plan['later']} more steps as results come in."] if plan["later"] else []
        out += [f"Left for you or your coding assistant: {', '.join(plan['by_hand'])}"] if plan["by_hand"] else []
        out.append(f"At most {plan['calls_left']} more calls and {plan['minutes']:g} minutes. To see the exact text: run next {a.run}\nNothing was sent. To send it, add --yes")
        ctx.say("\n".join(out), dict(plan, to=runners.goes_to(a.runner), sent=False))
        return None
    result = auto_run.drive(ctx.project, a.run, a.runner, a.model, a.timeout, tell=(lambda text: None) if a.json else lambda text: print(text, flush=True))
    ctx.say(f"\nEnded: {result['why']}\n\n{board_text(result['view'])}", result)
    return 0 if result["view"]["state"] in ("finished", "needs a person") else 1


@command("workflows list", "List ready-made plans", offline=True)
def workflow_list(ctx):
    found = workflows.load()
    print(json.dumps(list(found.values()), indent=2, ensure_ascii=False) if ctx.args.json else "\n".join(f"{k.ljust(26)} {w['summary']}" for k, w in found.items()) or "None installed")


@option("workflow")
@command("workflows show", "Show the steps of a plan", offline=True)
def workflow_show(ctx):
    w = workflows.get(ctx.args.workflow)
    print(json.dumps(w, indent=2, ensure_ascii=False) if ctx.args.json else f"{w['name']}\n{w['summary']}\n\nUse when: {'; '.join(w['use_when'])}\nNot when: {'; '.join(w['not_when'])}\n"
          f"Needs: {'; '.join(w['inputs'])}\nGives: {'; '.join(w['outputs'])}\n\n{plan_text(w['steps'])}")


@command("workflows check", "Check every plan for missing steps, loops and unsafe order", offline=True)
def workflow_check(ctx):
    skills, found = catalog.load(everything=True), workflows.load()
    wrong = {k: workflows.problems(w, skills) for k, w in found.items()}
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
