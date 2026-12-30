"""Is a record still good? The one place that answers, for every command, report and screen.

`assess` is given a snapshot of rows and a day, so a past view is judged by its own day.
"""
from . import evidence, graph, stages
from .values import fingerprint


def assess(rows, day, base=None):
    """State and reasons for each record. `base` is the folder that imported file paths are relative to."""
    def causes(row):
        return expiry(row, day)+changed_file(row, base)+outdated_review(row, rows)+mislabelled(row, rows)
    return graph.evaluate(rows, causes)


def expiry(row, day):
    end = row["data"].get("expires")
    if end and end < day.isoformat():
        return [dict(kind="expired", source=row["record"], text=f"Expired on {end}. Check it again.")]
    return []


def changed_file(row, base):
    problem = base is not None and evidence.file_problem(row, base)
    return [dict(kind="file", source=row["record"], text=problem)] if problem else []


def outdated_review(row, rows):
    target = row["data"].get("target") if row["type"] == "approval" else None
    if target is None or rows[target]["op"] == "retract" or version(rows, target) == row["data"]["content"]:
        return []
    return [dict(kind="reviewed", source=target, text=f"This review was for an earlier version of {target} or its evidence")]


def mislabelled(row, rows):
    """Data called pre-registered although the method it was judged by came later."""
    plan = rows.get("experiment" if row["record"] == "result" else row["data"].get("experiment", ""))
    if row["computed"].get("timing") != "pre-registered" or not plan:
        return []
    if stages.timing(plan["computed"], row["data"]["observed"]) != "retrospective":
        return []
    return [dict(kind="timing", source=plan["record"], text=f"This was called pre-registered, but the method in {plan['record']} "
                                                            f"was last changed on {plan['computed']['registered']}")]


def version(rows, record):
    """A code for a record's content and for every field read on the way down to its evidence.

    Confirming a record against changed evidence keeps its text but gives a new code, so an
    approval given for the old evidence does not carry over.
    """
    row = rows[record]
    below = graph.upstream(rows, record) | {record}
    read = sorted((key, i["from"], i["field"], i["print"]) for key in below for i in rows[key].get("inputs", ())
                  if not i.get("added"))
    return fingerprint(dict(data=row["data"], computed=row["computed"], read=[list(r) for r in read]))[:8]
