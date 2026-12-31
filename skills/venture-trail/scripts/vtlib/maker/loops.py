"""Design work that repeats: when it runs, what stops it, and what keeps two runs from doing the same thing twice. Plans only, runs nothing.

The three patterns, the stop rules and the waiting times come from makerskills:
  Repository: https://github.com/coreyhaines31/makerskills  Commit: d1ca17e61d017b2c68570e7b5261546efcda88d2
  File: skills/loopify/SKILL.md
  MIT License. Copyright (c) 2026 Corey Haines. The full text is in licenses/makerskills/LICENSE.
Changed for VentureTrail: a plan is a small JSON file that can be checked.
"""
import re

from .ci import runs_per_month, smallest_gap
from ..values import is_number, is_text, require

NEEDED = {"name": "a short name", "task": "what one round does", "pattern": "schedule, adaptive or until", "stop": "what ends it", "once": "how a second round notices that the work is done already", "output": "where the result goes", "check": "how you see that a round worked"}
MORE = {"cron", "zone", "wait_seconds", "cost_each", "minutes_each", "acts_outside", "approval", "log"}
STOP = {"rounds", "until", "hours", "failures", "end"}
SHAPE = {"schedule": "runs at fixed times (cron)", "adaptive": "decides after each round how long to wait (wait_seconds)", "until": "repeats until something is true (stop.until)"}


def suggest(name, task, every=None):
    """A plan to fill in, with careful values where a value can be known."""
    require(is_text(name) and is_text(task), "Give a name and what one round does")
    crons = {"hour": "17 * * * *", "day": "17 8 * * *", "weekday": "17 8 * * 1-5", "week": "17 9 * * 1", "month": "17 9 1 * *"}
    require(every is None or every in crons, f"Use one of: {', '.join(crons)}")
    plan = dict(name=name, task=task, pattern="schedule" if every else "until", stop=dict(failures=3, rounds=50 if every else 10), once="", output="", check="", log="")
    plan.update(dict(cron=crons[every], zone="") if every else dict(wait_seconds=1200))
    return plan


def check(plan):
    """(faults, notes, figures). A plan with faults should not run."""
    require(isinstance(plan, dict), "A plan is an object with names and values")
    bad, notes, figures = [f"Unknown: {k}" for k in sorted(set(plan)-set(NEEDED)-MORE)], [], {}
    bad += [f"Still open: {k} ({v})" for k, v in NEEDED.items() if not plan.get(k)]
    shape, stop, wait = plan.get("pattern"), plan.get("stop") or {}, plan.get("wait_seconds")
    if shape and shape not in SHAPE:
        bad.append(f"The pattern is one of: {', '.join(f'{k} ({v})' for k, v in SHAPE.items())}")
    if not isinstance(stop, dict) or set(stop)-STOP:
        bad.append(f"stop may have: {', '.join(sorted(STOP))}")
        stop = {}
    for k in ("rounds", "hours", "failures"):
        if k in stop and not (is_number(stop[k]) and stop[k] > 0):
            bad.append(f"stop.{k} is a number above 0")
            stop = {x: v for x, v in stop.items() if x != k}
    if not stop.get("failures"):
        bad.append("Nothing stops it when it keeps failing. Add stop.failures, usually 3")
    elif stop["failures"] > 5:
        notes.append(f"It stops only after {stop['failures']} failures in a row. 3 is usual")
    if not (stop.get("rounds") or stop.get("hours") or stop.get("end")):
        bad.append("It never ends by itself. Add stop.rounds, stop.hours or stop.end (a date)")
    if shape == "until" and not stop.get("until"):
        bad.append("Say in stop.until what has to be true")
    month = None
    if shape == "schedule":
        try:
            month = runs_per_month(str(plan.get("cron") or ""))
        except ValueError as error:
            bad.append(f"cron: {error}")
        if not plan.get("zone"):
            notes.append("No time zone is given. Fixed times move when clocks change")
    elif shape in SHAPE:
        if not is_number(wait) or wait < 60:
            bad.append("Give wait_seconds, 60 or more")
        else:
            month = 30.4*86400/wait
            if 270 < wait < 1200:
                notes.append("If a model does the work: its memory of the text fades after about five minutes, so wait up to 270 seconds or at least 1200")
    if month:
        # What the plan can do at most, so that the budget is known before the first round.
        limits = [month]+([stop["rounds"]] if stop.get("rounds") else [])+([month*stop["hours"]/(30.4*24)] if stop.get("hours") else [])
        rounds = max(1, round(min(limits)))
        figures = dict(rounds_a_month=rounds)
        for field, name in (("minutes_each", "minutes_a_month"), ("cost_each", "cost_a_month")):
            if is_number(plan.get(field)):
                figures[name] = round(plan[field]*rounds, 2)
        if is_number(plan.get("minutes_each")) and shape == "schedule" and plan["minutes_each"] > (smallest_gap(plan["cron"]) or 10**9):
            bad.append("One round takes longer than the time to the next, so rounds overlap")
        if not is_number(plan.get("cost_each")):
            notes.append("cost_each is not given, so the budget is unknown")
    if plan.get("acts_outside") and not plan.get("approval"):
        bad.append("It acts outside this computer. Name in `approval` who agrees to that, and when")
    if is_text(plan.get("once")) and re.fullmatch(r"(?i)\W*(?:none|no|n/?a|not needed|todo|tbd)\W*", plan["once"]):
        bad.append("Two rounds could do the same work twice. Say in `once` how a round notices what is done, such as a marker file or a key for each item")
    if not plan.get("log"):
        notes.append("Say in `log` where each round leaves a line, so a silent failure is seen")
    return bad, notes, figures
