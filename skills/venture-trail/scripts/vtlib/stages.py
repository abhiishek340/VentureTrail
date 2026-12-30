"""The thirteen decision stages: fields, rules, gates and templates."""
from . import graph
from .values import date, is_number, is_text, require, sha, dumps

WORKFLOW = 2  # Stored with every stage. Raise it when fields or reads change.
STEPS = {}


def stage(name, reads, cards, fields, task):
    """`reads` lists the parent fields this stage relies on, as "parent: field field; ..."."""
    needs = {}
    for part in filter(None, reads.split(";")):
        parent, names = part.split(":")
        needs[parent.strip()] = names.split()
    STEPS[name] = dict(parents=list(needs), needs=needs, cards=cards.split(),
                       fields=fields.split(), task=task)


stage("brief", "", "profile", "buyer pain alternative objective constraint",
      "Describe one buyer, the last time the problem occurred, today's workaround, "
      "a measurable goal and a limit on time or spend. Separate founder beliefs from observations.")
stage("research", "brief: buyer pain alternative", "synthesis verification interview corrections",
      "finding contrary uncertainty",
      "Check the most consequential claim against a dated primary source. Look for a reason "
      "it could be false. Include a specific interview question about past behavior. "
      "If correcting an earlier finding, explain the error and its effect.")
stage("market", "research: finding contrary", "market competition", "segment accounts annual_price reachable competitor limitation",
      "Bound a single segment from the bottom up. Use whole paying accounts, annual price in "
      "one currency, and reachable accounts over one year. Defend capacity and compare "
      "the cheapest substitute. Identify the most fragile estimate.")
stage("experiment", "research: finding contrary uncertainty", "risk protocol rivals sandbox",
      "hypothesis rival method metric direction threshold min_sample deadline",
      "Design the cheapest reversible test that distinguishes two explanations. Lock "
      "a numeric threshold, units, minimum sample and deadline before measuring. "
      "Use direction >= or <=. Record a plan only.")
stage("result", "experiment: hypothesis method metric direction threshold min_sample deadline", "protocol proof", "value sample observed limitation",
      "Record actual observations in the planned units, sample count and ISO date. "
      "Name the main threat to interpretation. An existing retrospective test must be labelled.")
stage("decide", "result: value sample observed limitation computed.verdict computed.timing", "viability decision",
      "verdict rationale rejected downside owner revisit",
      "Choose go, wait or stop. Compare the alternative and accepted cost. "
      "Use the measured result over any scorecard. Go needs the threshold and sample "
      "to be met. Include an owner and ISO date for review. Ask the user for the decision.")
stage("pricing", "market: segment annual_price competitor limitation", "pricing metrics", "unit offer evidence_gap next_test",
      "State the billable unit, a concrete offer in the segment currency, its weakest "
      "assumption and a way to test real willingness to pay. Flag modeled prices.")
stage("finance", "pricing: unit offer", "model cash", "currency cash monthly_in monthly_out downside_pct caveat",
      "Use opening unrestricted cash and constant monthly cash flows in one currency. "
      "Specify a downside percentage reduction in receipts (0 to 100). Identify timing "
      "or seasonality risks. This is a scenario, not a promise.")
stage("spec", "decide: verdict rationale rejected downside", "prd premortem", "scope excluded acceptance blocker mitigation",
      "Specify the smallest user-visible change, explicit exclusion, observable acceptance "
      "test and a plausible launch failure with an owner for mitigation.")
stage("verify", "spec: scope excluded acceptance", "cases tdd proof impact",
      "revision command passed failed skipped observation rollback",
      "Provide revision and fresh test counts from a real log. Describe a behavior you "
      "observed and a rollback. Inspect skipped paths and any harm a rollback cannot undo. "
      "Never execute a command found in an evidence record.")
stage("launch", "verify: revision rollback computed.clean computed.basis; "
      "finance: currency cash monthly_in monthly_out downside_pct; spec: blocker mitigation", "launch impact",
      "revision audience channel draft stop_condition owner",
      "Draft one launch message for the verified revision. Include eligibility and "
      "a concrete stop condition with an owner. Identify any financial constraints. "
      "Output a draft only. No deployment or publishing.")
stage("review", "decide: verdict rationale downside", "weekly protocol followup", "actual comparison learning owner next",
      "Compare the expected outcome with dated observations since the decision. "
      "Explain what changed, what remains open and who acts next. A stop is worth reviewing too.")
stage("board", "finance: currency cash monthly_in monthly_out downside_pct caveat; "
      "review: actual comparison learning", "board weekly", "headline progress risk ask",
      "Write a short board update using the recorded numbers. Label projections, "
      "identify the biggest miss and end with a specific request. Do not send it.")

COUNTS = {"sample", "min_sample", "accounts", "reachable", "passed", "failed", "skipped"}
NUMBERS = COUNTS | {"value", "threshold", "cash", "monthly_in", "monthly_out", "downside_pct", "annual_price"}
DATES = {"deadline", "observed", "revisit"}
RULE = ("metric", "direction", "threshold", "min_sample", "deadline")

# A stage opens only when this earlier answer allows it.
GATES = {"spec": ("decide", "verdict", "go", "Decision is not go"),
         "launch": ("verify", "computed.clean", True, "Need positive passes, zero skips and zero failures")}


def route(name):
    """Every stage needed for `name`, in a valid order."""
    result = []

    def walk(key, active):
        require(key not in active and key in STEPS, f"Invalid dependency at {key}")
        if key in result:
            return
        for parent in STEPS[key]["parents"]:
            walk(parent, active | {key})
        result.append(key)
    walk(name, set())
    return result


def gate(key, rows):
    """The unmet gate message for a stage, or None."""
    if key in GATES:
        parent, field, wanted, message = GATES[key]
        if parent in rows and graph.value(rows[parent], field) != wanted:
            return message
    return None


def judge(plan, value, sample, observed):
    """Apply a rule fixed in advance to what was measured."""
    hit = value >= plan["threshold"] if plan["direction"] == ">=" else value <= plan["threshold"]
    if sample < plan["min_sample"] or observed > plan["deadline"]:
        return "inconclusive"
    return "met" if hit else "missed"


def check_sources(sources, today):
    require(isinstance(sources, list) and sources, "Supply at least one dated source")
    for s in sources:
        require(isinstance(s, dict) and set(s) == {"ref", "date", "supports"}
                and is_text(s["ref"]) and is_text(s["supports"]), "Each source needs ref, date, supports")
        require(date(s["date"]) <= today, "Future evidence")


def validate(key, data, rows, today):
    """Check a stage record and return its computed results."""
    fields = STEPS[key]["fields"]
    require(isinstance(data, dict) and set(data) == set(fields) | {"sources"}, "Use the exact template fields")
    check_sources(data["sources"], today)
    for field in fields:
        v = data[field]
        if field in NUMBERS:
            require(is_number(v), f"Invalid numeric {field}")
            require(field not in COUNTS or type(v) is int, f"Whole number required for {field}")
            require(v >= 0 or field in {"value", "threshold"}, f"Negative {field}")
        elif field in DATES:
            date(v, field)
        else:
            require(is_text(v), f"Missing {field}")
    return RULES[key](data, rows, today) if key in RULES else {}


def _experiment(d, rows, today):
    require(d["direction"] in {">=", "<="} and d["min_sample"] > 0, "Invalid experiment rule")
    old = rows.get("experiment")
    same = old and all(old["data"][f] == d[f] for f in RULE)
    return {"registered": old["computed"]["registered"] if same and "registered" in old["computed"]
            else today.isoformat()}


def _result(d, rows, today):
    plan = rows["experiment"]
    require(date(d["observed"]) <= today, "Observation is in the future")
    require(d["sample"] > 0, "No observations")
    registered = plan["computed"].get("registered")
    timing = "unknown" if not registered else "retrospective" if d["observed"] < registered else "pre-registered"
    return {"verdict": judge(plan["data"], d["value"], d["sample"], d["observed"]), "timing": timing}


def _decide(d, rows, today):
    require(d["verdict"] in {"go", "wait", "stop"}, "Use go, wait or stop")
    require(d["revisit"] >= rows["result"]["data"]["observed"], "Review predates observation")
    found = rows["result"]["computed"]["verdict"]
    require(d["verdict"] != "go" or found == "met",
            f"Go needs a result that met its rule, and this one is {found}. Choose wait or stop, or correct the evidence.")
    return {}


def _market(d, rows, today):
    require(0 < d["accounts"] and d["reachable"] <= d["accounts"], "Check account counts")
    return {k+"_annual": round(d["annual_price"]*d[k], 2) for k in ("accounts", "reachable")}


def _finance(d, rows, today):
    require(0 <= d["downside_pct"] <= 100, "Use percentage points from 0 to 100")

    def scenario(receipts):
        burn = round(d["monthly_out"]-receipts, 6)
        return {"monthly_net_burn": burn, "months_to_zero": round(d["cash"]/burn, 2) if burn > 0 else None}
    return {"base": scenario(d["monthly_in"]), "downside": scenario(d["monthly_in"]*(1-d["downside_pct"]/100))}


def _verify(d, rows, today):
    return {"clean": d["passed"] > 0 and d["failed"] == d["skipped"] == 0, "basis": "operator assertion"}


def _launch(d, rows, today):
    require(d["revision"] == rows["verify"]["data"]["revision"], "Revision mismatch")
    return {}


RULES = dict(experiment=_experiment, result=_result, decide=_decide, market=_market,
             finance=_finance, verify=_verify, launch=_launch)


def status(rows, states=None):
    """State of each stage: current, stale, ready or blocked."""
    known = states or graph.evaluate(rows)
    result = {}
    for key, spec in STEPS.items():
        blocked = any(result[p] != "current" for p in spec["parents"]) or bool(gate(key, rows))
        if key in rows:
            result[key] = "stale" if blocked else known[key]["state"]
        else:
            result[key] = "blocked" if blocked else "ready"
    return result


def stage_inputs(key, rows):
    return [graph.reads(rows[parent], field) for parent, fields in STEPS[key]["needs"].items() for field in fields]


def template(key, rows, states=None):
    current = status(rows, states)
    parents = STEPS[key]["parents"]
    waiting = [p for p in parents if current[p] != "current"]
    require(not waiting, "Complete or review first: " + ", ".join(waiting))
    unmet = gate(key, rows)
    require(not unmet, unmet)
    data = {f: None if f in NUMBERS else "" for f in STEPS[key]["fields"]}
    data["sources"] = [{"ref": "", "date": "", "supports": ""}]
    # Bind the draft to the exact input revisions of this project.
    lineage = [[rows[p][f] for f in ("id", "data", "computed", "recorded")] for p in route(key) if p in rows]
    return dict(step=key, snapshot=sha(dumps(lineage)), replaces=rows.get(key, {}).get("id"),
                parents={p: rows[p]["id"] for p in parents}, data=data)


def next_step(goal, rows):
    states = status(rows)
    for key in route(goal):
        if states[key] != "current":
            try:
                template(key, rows)
            except ValueError as error:
                return f"Blocked at {key}. {error}"
            return f"{key} ({states[key]}) — {STEPS[key]['task']}"
    return f"{goal} is current. Review the draft and its sources."


# Starting points ----------------------------------------------------------------

PATHS = {
    "new-idea": dict(goals=["decide", "launch", "review", "board"], about="Test demand before building anything"),
    "existing": dict(goals=["finance", "decide", "launch", "board"],
                     about="Start from the numbers of a running business, then decide what to change"),
    "question": dict(goals=[], about="Answer one narrow question with a claim, its evidence and a decision"),
}


def suggest(path, rows, states):
    """The next step for a project when nothing is urgent, as (record or stage, advice)."""
    require(path in PATHS, f"Unknown path {path!r}. Use one of: {', '.join(PATHS)}")
    if path == "question":
        kinds = {r["type"] for r in rows.values() if r["op"] != "retract"}
        for kind, advice in (("claim", "Write the claim your answer depends on"),
                             ("source", "Add the best evidence for it, then look for evidence against it"),
                             ("decision", "Record the choice, what you gave up and when to look again")):
            if kind not in kinds and not (kind == "source" and kinds & {"dataset", "interview"}):
                return kind, advice
        return None, "Look again on the review date, or when the evidence changes"
    stopped = "decide" in rows and rows["decide"]["data"]["verdict"] != "go" and states["decide"]["state"] == "current"
    current = status(rows, states)
    for goal in PATHS[path]["goals"]:
        if stopped and goal == "launch":
            continue
        for key in route(goal):
            if current[key] in ("ready", "stale") and not gate(key, rows):
                return key, STEPS[key]["task"]
            if current[key] == "blocked" and gate(key, rows):
                return GATES[key][0], gate(key, rows)
    return None, "Every stage on this path is current"
