"""What the browser can ask for around work, skills, memory and connections. Same shape as api.py."""
import sys
from pathlib import Path

from . import api_live, catalog, choose, finance, github, guides, keep, memory, research, roles, router, routines, runners, runs, stages, views, workflows
from .engine import title
from .values import require


def base(project):
    return project.base or "."


# Asking and working in steps ---------------------------------------------------------

def plan(project, query):
    """Read a request. Answers from memory when it asks for something recorded, otherwise shows a plan. Changes nothing."""
    from .cmd_runs import asks_memory  # pylint: disable=import-outside-toplevel
    request, picked = query.get("q", "").strip(), [s for s in query.get("skill", "").split(",") if s]
    require(request, "Say what you want to achieve")
    if not picked and not query.get("workflow") and query.get("work") != "yes" and asks_memory(request):
        found = memory.recall(project, request, memory.shared_records(project.ledger))
        if found["lines"]:
            return dict(found, kind="answer")
    skills = catalog.load(base(project))
    made = workflows.compile_plan(request, skills, workflows.load(base(project)), query.get("workflow"), picked)
    runner, model = (None, None) if picked or query.get("workflow") else choose.default_model()
    return dict(seen(made, skills), helper=dict(name=f"{runner} {model or ''}".strip(), to=runners.goes_to(runner)) if runner else None)


def seen(made, skills):
    names = {f["id"]: skills[f["id"]]["summary"] for f in [*made["skills"], *(made.get("guesses") or ())] if f["id"] in skills}
    return dict(made, kind="plan" if made["plan"] else "none", names=names, steps=described(made["plan"]))


def pick(project, body):
    """Let the model that a person named in VENTURETRAIL_ROUTER choose the skills. Sends the request and the short list of skills, records nothing."""
    runner, model = choose.default_model()
    require(runner, "No model is set for this. Start VentureTrail with VENTURETRAIL_ROUTER, for example claude:haiku")
    skills, flows = catalog.load(base(project)), workflows.load(base(project))
    found = choose.choose(body["q"].strip(), skills, flows, base=base(project), runner=runner, model=model)
    return seen(workflows.compile_plan(body["q"], skills, flows, found=found), skills)


def described(steps):
    order = {key: n for n, wave in enumerate(workflows.waves(steps), 1) for key in wave} if steps else {}
    return [dict(key=s["key"], do=s["do"], who="Worked out here" if s.get("auto") else roles.ROLES[s["role"]]["name"], skill=s.get("skill"), gate=bool(s.get("gate")),
                 effect=s.get("effect"), needs=s.get("needs", []), order=order[s["key"]]) for s in steps]


def begin(project, body):
    """Record a plan as a run and do the steps that need no model."""
    skills = catalog.load(base(project))
    made = workflows.compile_plan(body["goal"], skills, workflows.load(base(project)), body.get("workflow"), body.get("skills") or [])
    require(made["plan"], "There is no plan for this yet. Choose a skill or a ready-made plan")
    result = runs.start(project, body["goal"], made["plan"], made["source"], body.get("limits"), dict(limits=made["limits"], wants=made["wants"]), body.get("request"))
    runs.work_out(project, result.record)
    return dict(run=result.record)


def work(project, query):
    """All runs and what they wait for."""
    rows = project.rows()
    states = project.states(rows)
    found = [runs.board(project, k, rows, states) for k in views.live(rows, "run")]
    return dict(waiting=runs.attention(project, rows, states), runs=[dict(run=v["run"], goal=v["goal"], state=v["state"], stopped=v["stopped"], ready=v["ready"], total=len(v["steps"]),
                                                                       done=sum(i["state"] in ("done", "skipped") for i in v["steps"])) for v in found][::-1])


def run(project, query):
    rows = project.rows()
    states = project.states(rows)
    view = runs.board(project, query["id"], rows, states)
    done, plan_ = runs.steps_of(rows, query["id"]), {s["key"]: s for s in rows[query["id"]]["data"]["steps"]}
    for item in view["steps"]:
        row, step = done.get(item["key"]), plan_[item["key"]]
        item.update(who="Worked out here" if item["auto"] else roles.ROLES[item["role"]]["name"], skill=step.get("skill"), result=row and row["data"].get("result"),
                    code=project.content(row["record"], rows) if row and row["data"]["phase"] == "done" else None)
    return dict(view, suggested=runs.proposals(project, query["id"]), council=api_live.council_of(project, query["id"], rows))


def packet(project, query):
    return dict(text=runs.packet(project, query["run"], query["step"]), fields=roles.shape(runs.step_of(project.get(query["run"]), query["step"])["role"]))


def paper(project, query):
    return dict(text=runs.report(project, query["run"]))


def step(project, body):
    """Move one step along, or stop the run."""
    key, name, what = body["run"], body.get("step"), body["what"]
    by, why = body.get("by") or "operator", (body.get("why") or "").strip()
    if what == "begin":
        runs.begin(project, key, name, by)
    elif what == "finish":
        try:
            answer = runners.read_answer(body["answer"])
        except runners.Failed as error:
            raise ValueError(str(error)) from None
        runs.finish(project, key, name, answer, by, request=body.get("request"))
    elif what == "release":
        runs.release(project, key, name, why or "It was handed out and never came back", by)
    elif what == "skip":
        runs.skip(project, key, name, why, by)
    elif what == "settle":
        runs.settle(project, key, name, body["happened"] is True, why, by)
    else:
        require(what == "stop", "No such action")
        runs.stop(project, key, why)
    if what != "stop":
        runs.work_out(project, key)
    return dict(run=key)


def decide(project, body):
    """A person's ruling on the result of one step, exactly as it was shown."""
    row = runs.steps_of(project.rows(), body["run"]).get(body["step"])
    require(row and row["data"]["phase"] == "done", "This step has no result to decide on")
    project.review(row["record"], body["reviewer"], body["verdict"], body["note"], body["code"], body.get("request"))
    runs.work_out(project, body["run"])
    return dict(run=body["run"])


def keep_(project, body):
    """Add the tasks and lessons a person ticked."""
    wanted, made = body["chosen"], []
    offered = {p["id"]: p for p in runs.proposals(project, body["run"])}
    require(isinstance(wanted, list) and all(isinstance(w, str) and w in offered for w in wanted), "These suggestions have changed. Reload the page and choose again")
    for p in (offered[w] for w in dict.fromkeys(wanted)):
        made.append(project.add(p["type"], p["data"], [{"from": p["step"], "field": "result"}], reason=f"Kept from {body['run']}").record)
    return dict(records=made)


# Skills ------------------------------------------------------------------------------

SHOWN = ("id", "name", "category", "summary", "enabled")


def skills(project, query):
    entries = catalog.load(base(project), everything=True)
    found, words = list(entries.values()), query.get("q", "").strip()
    if words:
        found = [entries[f["id"]] for f in router.Index(entries).search(words, 24)]
    elif query.get("category"):
        found = [e for e in found if e["category"] == query["category"]]
    counts = {c: sum(e["category"] == c for e in entries.values()) for c in catalog.CATEGORIES}
    return dict(total=len(entries), off=catalog.choices(base(project))["off"], categories=[dict(id=c, name=n, count=counts[c]) for c, n in catalog.CATEGORIES.items() if counts[c]],
                skills=[{k: e.get(k) for k in SHOWN} for e in found] if words or query.get("category") else [])


def skill(project, query):
    entry = catalog.get(query["id"], base(project))
    folder = Path(entry.pop("folder"))
    return dict(entry, text=(folder/"SKILL.md").read_text(encoding="utf-8"), others=[f for f in catalog.files(folder) if f not in ("SKILL.md", "skill.json")],
                category_name=catalog.CATEGORIES.get(entry["category"], entry["category"]))


def switch(project, body):
    return dict(off=sorted(catalog.switch([body["name"]], body["on"] is True, base(project))))


def flows(project, query):
    """Ready-made plans and the roles that work on them."""
    return dict(workflows=[dict({k: w[k] for k in ("id", "name", "summary", "use_when", "not_when", "inputs", "outputs")}, steps=described(w["steps"])) for w in workflows.load(base(project)).values()],
                roles=[dict(id=r["id"], name=r["name"], job=r["job"], sees=r["sees"], may=r["may"], gives=roles.shape(k)) for k, r in roles.ROLES.items()])


# Memory and evidence -------------------------------------------------------------------

KEPT = ("lesson", "preference", "constraint", "event", "meeting", "person", "company", "product")


def known(project, query):
    rows, day = project.rows(), project.ledger.today()
    states = project.states(rows)
    return dict(facts=memory.fact_lines(rows, states, day), conflicts=memory.conflicts(rows, states, day), duplicates=memory.duplicates(rows), restatements=memory.restatements(rows),
                kept=[dict(record=k, type=r["type"], title=title(r), label=memory.label(rows, states, k, day), state=states[k]["state"]) for t in KEPT for k, r in views.live(rows, t).items()])


def recall(project, query):
    require(query.get("q", "").strip(), "Ask a question")
    return memory.recall(project, query["q"], memory.shared_records(project.ledger))


def remember(project, body):
    kind, data = memory.reading(body["text"], body.get("kind") or None, body.get("origin") or "stated", body.get("since") or None, body.get("applies_to") or None,
                                project.ledger.today().isoformat())
    return dict(record=project.add(kind, data, reason=f"Remember a {kind}", request=body.get("request")).record, kind=kind)


def pair(project, body):
    """Say whether two people, companies or products are one."""
    rows, (one, other) = project.rows(), (body["record"], body["other"])
    for key in (one, other):
        require(project.get(key, rows)["type"] in memory.ENTITIES, f"{key} is not a person, company or product")
    if body["same"] is True:
        first, target = memory.canonical(rows, one), memory.canonical(rows, other)
        require(first != target, f"{one} and {other} are one already")
        project.update(first, {"same_as": target}, f"{one} is the same as {other}", request=body.get("request"))
    else:
        project.update(one, {"different_from": sorted({*(rows[one]["data"].get("different_from") or []), other})}, f"{one} is not {other}", request=body.get("request"))
    return dict(record=one)


def audit(project, query):
    rows = project.rows()
    return dict(claims=research.audit(rows, project.states(rows), project.ledger.today()), sources=research.bibliography(rows))


def aims(project, query):
    """Goals, tasks, limits and open questions."""
    rows = project.rows()
    states = project.states(rows)
    return {t: [dict(record=k, state=states[k]["state"], title=title(r), **{f: v for f, v in r["data"].items() if f not in ("title", "state")}) for k, r in views.live(rows, t).items()]
            for t in ("goal", "task", "constraint", "question")}


# Figures -------------------------------------------------------------------------------

def formulas(project, query):
    return {k: dict(purpose=f["purpose"], text=f["text"], optional=f["optional"], example=finance.EXAMPLES[k]) for k, f in finance.FORMULAS.items() if k in finance.EXAMPLES}


def calculate(project, body):
    """The result, without saving it. `add` saves it as a calculation."""
    require(body["formula"] in finance.EXAMPLES, "No such formula here")
    return finance.calculate(body["formula"], body["inputs"])


# Connections and care --------------------------------------------------------------------

def links(project, query):
    rows, today = project.rows() if project.ledger.projects() else {}, project.ledger.today()
    ready = runners.available()
    return dict(models=[dict(name=k, ready=ok, to=runners.goes_to(k)) for k, ok in ready.items()],
                repositories=[dict(record=k, title=title(r), observed=r["data"]["observed"]) for k, r in views.live(rows, "dataset").items() if str(r["data"]["ref"]).startswith("https://github.com/")],
                routines=[dict(record=k, **{f: r["data"].get(f) for f in ("title", "work", "every", "weekday", "status", "last")}, due=routines.is_due(r, today)) for k, r in views.live(rows, "routine").items()],
                work=routines.WORK, days=routines.DAYS, folder=str(routines.FOLDER),
                schedule=routines.setup(Path(base(project)).resolve(), Path(sys.argv[0]).resolve(), project.ledger.path))


def health(project, query):
    counts = keep.verify(project.ledger)
    wrong = catalog.validate(base(project), quick=True)
    return dict(checks=[dict(check="Project file", ok=True, detail=f"{counts['revisions']} revisions in {counts['projects']} project(s) are intact"),
                        dict(check="Skills", ok=not wrong, detail="; ".join(f"{k}: {v[0]}" for k, v in list(wrong.items())[:5]) or f"{len(catalog.load(base(project), everything=True))} skills are complete and unchanged"),
                        dict(check="Guides", ok=True, detail=guides.audit())])


def routine(project, body):
    """Add, pause or resume a routine, or write the reports that are due."""
    if body["what"] == "run":
        return dict(written=routines.run_due(project, base(project)))
    if body["what"] == "add":
        every = body["every"]
        made = project.add("routine", dict(title=body["title"], work=body["work"], every=every, weekday=(body.get("weekday") or "monday") if every == "week" else None,
                                           begins=project.ledger.today().isoformat(), status="active"), request=body.get("request"))
        return dict(record=made.record)
    require(body["what"] in ("pause", "resume"), "No such action")
    project.update(body["id"], dict(status="paused" if body["what"] == "pause" else "active"), f"{body['what'].capitalize()} {body['id']}")
    return dict(record=body["id"])


def issues(project, body):
    """Read issues from GitHub. The only call here that leaves this computer, and only when a person asks for it."""
    record, change, complete = github.sync(project, body["repository"], preview=body.get("save") is not True)
    return dict(record=record, changed=change is not None, complete=complete, reopened=change.impact["reopened"] if change and change.impact else [], saved=body.get("save") is True)


def onboard(project, body):
    """The first things worth writing down. Every answer is optional."""
    made = []
    for field, kind, extra in (("goal", "goal", dict(status="active")), ("limit", "constraint", dict(kind="other")), ("question", "question", dict(status="open"))):
        text = (body.get(field) or "").strip()
        if text:
            made.append(project.add(kind, {("question" if kind == "question" else "statement"): text, **extra}).record)
    require(made, "Fill in at least one")
    return dict(records=made, next=stages.suggest(project.ledger.project()["path"], project.rows(), project.states())[1])


READS = dict(plan=plan, work=work, run=run, packet=packet, paper=paper, skills=skills, skill=skill, flows=flows, known=known, recall=recall, audit=audit, aims=aims, formulas=formulas,
             links=links, health=health)
WRITES = dict(begin=begin, pick=pick, step=step, decide=decide, keep=keep_, switch=switch, remember=remember, pair=pair, calculate=calculate, routine=routine, github=issues, onboard=onboard)
