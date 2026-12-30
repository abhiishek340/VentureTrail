"""Let models work through a run, a few steps at a time, within limits that are checked before every call."""
import datetime as dt
import queue
import threading
import time

from . import roles, runners, runs


def outlook(project, run):
    """What would be sent for the steps that are ready now, without sending anything."""
    view = runs.board(project, run)
    by = {i["key"]: i for i in view["steps"]}
    out = [dict(key=k, role=by[k]["role"], characters=len(runs.packet(project, run, k, inline=True))) for k in view["ready"] if by[k]["role"] and not by[k]["effect"] and answerable(by[k]["role"])]
    left = [i for i in view["steps"] if i["state"] not in ("done", "skipped", "approve") and i["role"] and not i["effect"] and answerable(i["role"])]
    hands = [i["key"] for i in view["steps"] if i["state"] not in ("done", "skipped") and i["role"] and (i["effect"] or not answerable(i["role"]))]
    return dict(now=out, later=len(left)-len(out), by_hand=hands, calls_left=max(0, view["limits"]["calls"]-view["used"]["calls"]), minutes=view["limits"]["minutes"])


def answerable(role):
    """A model without tools cannot write files or run tests, so such steps go to a person's assistant."""
    return not {"write_files", "run_commands"} & set(roles.contract(role)["may"])


def drive(project, run, name, model=None, timeout=300, ask=None, tell=lambda text: None):
    """Run ready steps until the run needs a person, finishes, stops or reaches a limit. Returns why it ended.

    Models are called from threads. Only this thread touches the database, so every step is saved before the next begins.
    """
    ask = ask or runners.RUNNERS[name]
    limits = runs.board(project, run)["limits"]
    results, active, halt, end = queue.Queue(), {}, threading.Event(), time.monotonic()+60*limits["minutes"]
    by, why = f"{name}{' '+model if model else ''}", None

    def work(key, text, usd):
        try:
            reply = ask(text, model=model, timeout=timeout, usd=usd, stop=halt)
            try:
                results.put((key, runners.read_answer(reply.text), reply.usage, None))
            except runners.Failed as error:
                results.put((key, None, reply.usage, error))
        except Exception as error:  # pylint: disable=broad-except
            results.put((key, None, getattr(error, "usage", None), error))

    interrupted(project, run, timeout)
    try:
        while True:
            runs.work_out(project, run)
            view = runs.board(project, run)
            if view["stopped"]:
                why = f"stopped: {view['stopped']}"
            elif time.monotonic() > end:
                why = f"the limit of {limits['minutes']:g} minutes was reached"
            elif not why:
                by_key = {i["key"]: i for i in view["steps"]}
                todo = [k for k in view["ready"] if k not in active and not by_key[k]["effect"] and answerable(by_key[k]["role"])]
                for key in todo[:max(0, int(limits["at_once"])-len(active))]:
                    share, reason = allowance(view, len(active))
                    if reason:
                        why = reason
                        break
                    text = runs.packet(project, run, key, inline=True)
                    runs.begin(project, run, key, by, usage=dict(model=by))
                    view["used"]["calls"] += 1
                    view["used"]["unknown"] += 1  # Its share stays set aside until it reports a cost.
                    thread = threading.Thread(target=work, args=(key, text, share), daemon=True)
                    active[key] = thread
                    thread.start()
                    tell(f"{key}: sent {len(text)} characters to {name}")
            if why:
                halt.set()
            if not active:
                break
            try:
                key, answer, usage, error = results.get(timeout=.5)
            except queue.Empty:
                continue
            active.pop(key)
            usage = dict(usage or {}, model=(usage or {}).get("model") or by)
            tell(f"{key}: {save(project, run, key, answer, usage, error, by)}")
            if isinstance(error, runners.Failed) and error.kind in ("missing", "refused"):
                why = why or str(error)
    finally:
        halt.set()
        for thread in active.values():
            thread.join(10)
    view = runs.board(project, run)
    return dict(why=why or view["state"], view=view)


def interrupted(project, run, timeout):
    """A call that should have ended long ago belongs to a run that crashed. Its step may be tried again."""
    now = project.ledger.clock()
    for key, row in runs.steps_of(project.rows(), run).items():
        d = row["data"]
        if d["phase"] == "started" and (d.get("usage") or {}).get("model") and (now-dt.datetime.fromisoformat(row["recorded"])).total_seconds() > timeout+60:
            runs.release(project, run, key, "The program ended before an answer came back", d["by"])


def allowance(view, active):
    """How much one call may cost, and why no further call may start."""
    limits, used = view["limits"], view["used"]
    left = limits["calls"]-used["calls"]
    if left <= 0:
        return None, f"the limit of {limits['calls']:g} model calls was reached"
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
