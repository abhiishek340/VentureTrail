"""What the browser can ask for around tools and the state of each ability. Same shape as api.py."""
from . import abilities, catalog, cmd_tools, tooling
from .values import require

BRIEF = ("id", "skill", "title", "about", "needs", "status")


def tools(project, query):
    """All tools, or one with its examples and options."""
    if query.get("id"):
        found = tooling.get(query["id"])
        return dict({k: found[k] for k in BRIEF}, problems=found["problems"], cases=found["cases"], meaning=tooling.STATUS[found["status"]],
                    options=tooling.run(found, ["--help"], outside=False)["output"], license=catalog.get(found["skill"])["source"])
    return dict(tools=[{k: t[k] for k in BRIEF} for t in tooling.scripts().values() if not t["helper"]], categories={e["id"]: catalog.CATEGORIES.get(e["category"], e["category"]) for e in catalog.load(everything=True).values()})


def use(project, body):
    """Run a tool on texts from the page. It cannot name files on this computer. `save` keeps the result as a source."""
    tool, files, args = tooling.get(body["id"]), body.get("files") or {}, body.get("args") or []
    require(isinstance(files, dict) and all(isinstance(v, str) for v in files.values()) and isinstance(args, list) and all(isinstance(a, str) for a in args), "Send the files and options as text")
    result = tooling.run(tool, args, files, body.get("stdin"), outside=False)
    if body.get("save") is True:
        require(result["output"].strip() and "It stopped with an error" not in result["trouble"], "There is no result to keep")
        result["record"] = cmd_tools.keep_result(project, tool, result).record
    return result


def state_of_things(project, query):
    """How far every ability was checked."""
    found = abilities.register(project.base or ".")
    tools_ = [dict(t, id=k) for k, t in found["tools"].items() if not t["helper"]]
    return dict(meanings=tooling.STATUS, features=abilities.features(), skills=abilities.counts(found["skills"].values()), tools=abilities.counts(tools_), total=dict(skills=len(found["skills"]), tools=len(tools_), helpers=len(found["tools"])-len(tools_)),
                look=[{k: t[k] for k in ("id", "title", "status", "problems")} for t in tools_ if t["status"] not in ("FIXTURE_TESTED", "INTEGRATION_TESTED", "LIVE_VERIFIED")])


READS = dict(tools=tools, abilities=state_of_things)
WRITES = dict(use=use)
