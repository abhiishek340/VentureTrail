"""Let models work through a run, a few steps at a time, within limits that are checked before every call."""
import contextlib
import datetime as dt
import json
import queue
import random
import threading
import time

from . import background, roles, runners, runs

WAIT, LONGEST = 2, 60   # Seconds before a busy runner is asked again: 2, 4, 8 and so on, up to the longest.


def outlook(project, run, choice=None):
    """What would be sent for the steps that are ready now, without sending anything."""
    view = runs.board(project, run)
    by = {i["key"]: i for i in view["steps"]}
    out = [dict(key=k, role=by[k]["role"], characters=len(runs.packet(project, run, k, inline=True))) for k in view["ready"] if by[k]["role"] and not by[k]["effect"] and answerable(by[k]["role"])]
    left = [i for i in view["steps"] if i["state"] not in ("done", "skipped", "approve") and i["role"] and not i["effect"] and answerable(i["role"])]
    hands = [i["key"] for i in view["steps"] if i["state"] not in ("done", "skipped") and i["role"] and (i["effect"] or not answerable(i["role"]))]
    found = dict(now=out, later=len(left)-len(out), by_hand=hands, calls_left=max(0, view["limits"]["calls"]-view["used"]["calls"]), minutes=view["limits"]["minutes"])
    if choice:
        plan = {s["key"]: s for s in project.get(run)["data"]["steps"]}
        for step in out:
            step["by"] = choice.candidates(plan[step["key"]], plan, runs.steps_of(project.rows(), run))[0]
        found["to"] = list(dict.fromkeys(runners.goes_to(runners.parse(s)[0]) for s in choice.everyone([plan[i["key"]] for i in left])))
    return found


class Choice:
    """Which runner and model does which step, and who takes over when one does not answer."""

    def __init__(self, main, reviewer=None, per_step=None, fallback=(), planner=None):
        self.main, self.reviewer, self.per_step, self.fallback, self.planner = main, reviewer, dict(per_step or {}), list(fallback or ()), planner
        for spec in filter(None, [main, reviewer, planner, *self.per_step.values(), *self.fallback]):
            runners.parse(spec)
        self.gone, self.busy = {}, {}   # Runners that cannot be used at all, and (free again at, failures in a row).
        self.not_for = {}               # Runners that gave up on one step, with the reason.

    def everyone(self, steps):
        """Every runner that could receive text of these steps."""
        named = [self.per_step.get(s["key"]) or s.get("with") or (self.reviewer if s["role"] in roles.REVIEWERS else None) or self.main for s in steps]
        return list(dict.fromkeys(filter(None, [*named, *([self.main, self.reviewer] if any(s["role"] in roles.REVIEWERS for s in steps) else []), *self.fallback, self.planner])))

    def candidates(self, step, plan, done):
        """Runners for a step, best first. A reviewer is never the one who wrote the work, as long as somebody else was named."""
        reviewing = step["role"] in roles.REVIEWERS
        first = self.per_step.get(step["key"]) or step.get("with") or (self.reviewer if reviewing else None) or self.main
        line = list(dict.fromkeys([first, *self.fallback]))
        if not reviewing:
            return line
        authors = {done[k]["data"]["by"] for k in runs.upstream(list(plan.values()), step["key"]) if k in done and plan[k].get("role") and plan[k]["role"] not in roles.REVIEWERS}
        others = [s for s in dict.fromkeys(filter(None, [first, self.reviewer, *self.fallback, self.main, *self.per_step.values()])) if runners.label(s) not in authors]
        return others or line

    def pick(self, key, line):
        """(runner, None), (None, seconds to wait) or (None, why nobody is left)."""
        left = [s for s in line if s not in self.gone and s not in self.not_for.get(key, {})]
        if not left:
            return None, next((w for w in (self.not_for.get(key, {}).get(s) or self.gone.get(s) for s in line) if w), "no runner is left")
        now = time.monotonic()
        free = [s for s in left if self.busy.get(s, (0, 0))[0] <= now]
        return (free[0], None) if free else (None, min(self.busy[s][0] for s in left)-now)

    def learn(self, key, spec, error):
        """Remember how a call went. Only a busy provider, a broken connection and a timeout are worth waiting for."""
        kind = error.kind if isinstance(error, runners.Failed) else None
        if kind in runners.PASSING:
            times = self.busy.get(spec, (0, 0))[1]+1
            self.busy[spec] = (time.monotonic()+min(LONGEST, WAIT*2**(times-1))*random.uniform(1, 1.25), times)
        elif kind in ("missing", "refused"):
            self.gone[spec] = str(error)
        elif kind in ("exit", "length") or (error and kind is None):
            self.not_for.setdefault(key, {})[spec] = str(error)
        else:
            self.busy.pop(spec, None)


def answerable(role):
    """A model without tools cannot write files or run tests, so such steps go to a person's assistant."""
    return not {"write_files", "run_commands"} & set(roles.contract(role)["may"])


PLAN = "+plan"   # Stands for the planner among the keys of running calls. No step can be called that.


def drive(project, run, name, model=None, timeout=300, ask=None, tell=lambda text: None, reviewer=None, per_step=None, fallback=(), planner=None, stop=None, held=None, plan_only=False):
    """Run ready steps until the run needs a person, finishes, stops or reaches a limit. Returns why it ended.

    Models are called from threads. Only this thread touches the database, so every step is saved before the next begins.
    `reviewer`, `per_step`, `fallback` and `planner` name runners like `claude:haiku`. `stop` ends the work from outside.
    """
    choice = Choice(f"{name}:{model}" if model else name, reviewer, per_step, fallback, planner)
    known = {s["key"] for s in project.get(run)["data"]["steps"]}
    runs.require(set(choice.per_step) <= known, f"{run} has no step {', '.join(sorted(set(choice.per_step)-known))}. Its steps are: {', '.join(sorted(known))}")
    with background.hold(project, run, **(held or {})) as mine:
        return _drive(project, run, choice, timeout, ask, tell, stop or threading.Event(), mine, plan_only)


def _drive(project, run, choice, timeout, ask, tell, stop, mine, plan_only):
    limits = runs.board(project, run)["limits"]
    results, active, halt, end = queue.Queue(), {}, background.Halt(mine), time.monotonic()+60*limits["minutes"]
    why, full, stuck, progress, number = None, None, {}, plan_only, None

    def work(key, text, usd, spec):
        try:
            runner, model = runners.parse(spec)
            reply = (ask or runners.RUNNERS[runner])(text, model=model, timeout=timeout, usd=usd, stop=halt)
            try:
                results.put((key, runners.read_answer(reply.text), reply.usage, None))
            except runners.Failed as error:
                results.put((key, None, reply.usage, error))
        except Exception as error:  # pylint: disable=broad-except
            results.put((key, None, getattr(error, "usage", None), error))

    def send(key, text, share, spec):
        thread = threading.Thread(target=work, args=(key, text, share, spec), daemon=True)
        active[key] = (thread, spec)
        thread.start()
        tell(f"{'planner' if key == PLAN else key}: sent {len(text)} characters to {runners.label(spec)}")

    interrupted(project, run, timeout)
    try:
        while True:
            runs.work_out(project, run)
            view = runs.board(project, run)
            pause = None
            if view["stopped"]:
                why = f"stopped: {view['stopped']}"
            elif stop.is_set() or mine.cancelled():
                why = "cancelled. The run can go on later"
            elif time.monotonic() > end:
                why = f"the limit of {limits['minutes']:g} minutes was reached"
            elif not why and not full:
                plan, done = {s["key"]: s for s in project.get(run)["data"]["steps"]}, runs.steps_of(project.rows(), run)
                by_key = {i["key"]: i for i in view["steps"]}
                todo = [] if plan_only else [k for k in view["ready"] if k not in active and not by_key[k]["effect"] and answerable(by_key[k]["role"])]
                stuck = {}
                for key in todo:
                    if len(active) >= int(limits["at_once"]):
                        break
                    spec, left = choice.pick(key, choice.candidates(plan[key], plan, done))
                    if not spec and isinstance(left, str):
                        stuck[key] = left
                        continue
                    if not spec:
                        pause = left if pause is None else min(pause, left)
                        continue
                    text = runs.packet(project, run, key, inline=True)
                    share, full = allowance(view, len(active), len(text))
                    if full:  # Nothing more is sent. Calls that are paid for already may still come back.
                        break
                    runs.begin(project, run, key, runners.label(spec), usage=dict(model=runners.label(spec)))
                    count(view)
                    send(key, text, share, spec)
                if not active and pause is None and not full and progress and choice.planner:
                    progress, full, number = False, *ask_planner(project, run, view, choice.planner, send)
                    pause = None if active else pause
            if why:
                halt.set()
            if not active:
                if why or full or pause is None:
                    break
                stop.wait(min(max(pause, .01), .5))
                continue
            try:
                key, answer, usage, error = results.get(timeout=.5)
            except queue.Empty:
                continue
            _, spec = active.pop(key)
            by = runners.label(spec)
            usage = dict(usage or {}, model=(usage or {}).get("model") or by)
            choice.learn(key, spec, error)
            if key == PLAN:
                tell(f"planner: {take_proposal(project, run, answer, usage, error, by, number)}")
                continue
            said = save(project, run, key, answer, usage, error, by)
            progress = progress or said == "done"
            tell(f"{key}: {said}")
            if spec in choice.busy:
                tell(f"{by} is asked again after {max(0, choice.busy[spec][0]-time.monotonic()):.0f} seconds")
    finally:
        halt.set()
        for thread, _ in active.values():
            thread.join(10)
        for key in active:  # Only after an interruption, such as Ctrl+C. The step is given back at once.
            with contextlib.suppress(Exception):
                runs.release(project, run, key, "The program ended before an answer came back", runners.label(active[key][1]))
    view = runs.board(project, run)
    gone = "; ".join(f"{k}: {v}" for k, v in stuck.items())
    return dict(why=why or full or gone or view["state"], view=view)


def count(view):
    """Set a call's share aside until it reports what it used."""
    view["used"]["calls"] += 1
    view["used"]["unknown"] += 1
    view["tokens"]["unknown"] += 1


# More steps from a planner ----------------------------------------------------------------

def ask_planner(project, run, view, spec, send):
    """Ask once whether steps are missing. Returns (why it was not asked, number of the call)."""
    row = project.get(run)
    room = runs.most_steps(row)-len(view["steps"])
    if view["proposals"] or room <= 0:  # A person has to look at the last idea first.
        return None, None
    text = planner_packet(project, run, view, room)
    share, full = allowance(view, 0, len(text))
    if full:
        return full, None
    number = runs.note_call(project, run, "plan", runners.label(spec))
    send(PLAN, text, share, spec)
    return None, number


def planner_packet(project, run, view, room):
    done = runs.steps_of(project.rows(), run)
    out = ["# Say whether this work needs more steps", runs.UNSAFE, f"## Goal\n\n{view['goal']}", "## Steps so far"]
    for i in view["steps"]:
        result = done[i["key"]]["data"].get("result") if i["key"] in done and done[i["key"]]["data"]["phase"] == "done" else None
        out.append(f"### {i['key']} ({i['role'] or 'worked out from the records'}, {i['state']})\n\n{i['do']}"+(f"\n\n```json\n{runs.clip(json.dumps(result, ensure_ascii=False), 2500)}\n```" if result else ""))
    out.append("## Roles\n\n"+"\n".join(f"- {k}: {r['job']}" for k, r in roles.ROLES.items() if answerable(k)))
    out.append(f"## Answer\n\nPropose a step only if the results show a gap that would change the outcome. Most work needs none. You may add at most {min(room, 5)}. A person decides whether they join.\n\n"
               'One JSON object with exactly these fields:\n\n- why: which gap in which result makes them necessary, or why nothing is missing\n'
               '- steps: a list, empty if nothing is missing, of {"key": "lower-case-words", "role": "one of the roles above", "do": "one sentence", "needs": ["keys of steps whose results it uses"]}. Existing steps cannot be changed.')
    return "\n\n".join(out)+"\n"


def take_proposal(project, run, answer, usage, error, by, number):
    runs.note_call(project, run, "plan", by, usage, number)
    if error:
        return f"no answer ({error})"
    try:
        if not answer.get("steps"):
            return f"nothing to add ({str(answer.get('why') or 'no reason given')[:200]})"
        runs.require(isinstance(answer["steps"], list) and len(answer["steps"]) <= 5, "At most five steps can be proposed at once")
        runs.require(all(isinstance(s, dict) and set(s) <= {"key", "role", "do", "needs"} for s in answer["steps"]), "A planner may only give key, role, do and needs")
        code = runs.propose(project, run, answer["steps"], str(answer.get("why") or ""), by)
        return f"proposes {len(answer['steps'])} more step(s). Read them with: run extend {run}. Code: {code}"
    except Exception as problem:  # pylint: disable=broad-except
        return f"its proposal was not usable ({problem})"


def interrupted(project, run, timeout):
    """A call that should have ended long ago belongs to a run that crashed. Its step may be tried again."""
    now = project.ledger.clock()
    for key, row in runs.steps_of(project.rows(), run).items():
        d = row["data"]
        if d["phase"] == "started" and (d.get("usage") or {}).get("model") and (now-dt.datetime.fromisoformat(row["recorded"])).total_seconds() > timeout+60:
            runs.release(project, run, key, "The program ended before an answer came back", d["by"])


def allowance(view, active, characters=0):
    """How much one call may cost, and why no further call may start."""
    limits, used = view["limits"], view["used"]
    left = limits["calls"]-used["calls"]
    if left <= 0:
        return None, f"the limit of {limits['calls']:g} model calls was reached"
    if limits.get("tokens"):
        # A runner cannot be told to stop at a number of tokens, so the text to be sent has to fit, and one answer can go over.
        free = limits["tokens"]-view["tokens"]["known"]-view["tokens"]["unknown"]*limits["tokens"]/limits["calls"]
        if free <= max(characters/4, limits["tokens"]/limits["calls"]*.05):
            return None, f"the limit of {limits['tokens']:g} tokens was reached"
    if not limits.get("usd"):
        return None, None
    per_call = limits["usd"]/limits["calls"]
    # Calls whose cost is unknown, and those still running, keep their full share set aside.
    free = limits["usd"]-used["usd"]-used["unknown"]*per_call
    return (min(per_call, free), None) if free > per_call*.05 else (None, f"the limit of ${limits['usd']:g} was reached")


def save(project, run, key, answer, usage, error, by):
    if error:
        if runs.halted(project.rows(), run):
            return "stopped"
        if isinstance(error, runners.Failed) and error.kind == "stopped":
            runs.release(project, run, key, "Ended before an answer came back", by)
            return "given back"
        runs.fail(project, run, key, str(error), by, usage)
        return f"no result ({error})"
    try:
        runs.finish(project, run, key, answer, by, usage)
        return "done"
    except Exception as problem:  # pylint: disable=broad-except
        # Whatever a model sent, the run goes on and the attempt is recorded as failed.
        if runs.halted(project.rows(), run):
            return "stopped"
        runs.fail(project, run, key, str(problem), by, usage)
        return f"not accepted ({problem})"
