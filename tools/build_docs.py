"""Write the lists in the documentation from the code and the catalog, so that they cannot go stale.

    python3 tools/build_docs.py            write them
    python3 tools/build_docs.py --check    fail when one is out of date
"""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"skills/venture-trail/scripts"))
from vtlib import catalog, cli, commands, finance, roles, tooling, workflows  # noqa: E402  pylint: disable=wrong-import-position

# Work of others inside the skills, as the source projects credit it. All of it is under the MIT license unless it says otherwise.
WITHIN = (("feasibility-spike, ui-mockup-variants", "Get Shit Done, © 2025 Lex Christopherson, github.com/gsd-build/get-shit-done"),
          ("backend-service-development, deal-desk, forcing-question sections elsewhere, plan-grilling-with-adrs, process-bottleneck-map, rfp-response, session-handoff", "Matt Pocock, github.com/mattpocock/skills"),
          ("proven-regression-test", "RooAGI"), ("architecture-diagram", "Cocoon AI"), ("markdown-knowledge-wiki (typed-graph.md)", "codejunkie99"),
          ("copywriting, copy-editing", "Profound, github.com/retieedra-profound/skills-marketing-library"),
          ("copy-editing, product-marketing-context, tracking-plan", "Wispr Flow, in the same library"), ("b2b-prospecting", "eliasstravik's GTM engineering toolkit"),
          ("social-content", "ScrapeCreators' outlier-post-finder"))
START, END = "<!-- catalog: written by tools/build_docs.py -->", "<!-- end of catalog -->"
NOTE = "<!-- Written by tools/build_docs.py. Change the source, then run it again. -->"


def cell(text):
    return " ".join(str(text).split()).replace("|", "\\|")


def table(head, rows):
    return "\n".join([f"| {' | '.join(head)} |", f"|{'---|'*len(head)}", *(f"| {' | '.join(map(cell, r))} |" for r in rows)])


def every_skill():
    """Only what is in the repository: never the skills or switches of the person running this."""
    return sorted(json.loads((ROOT/"catalog/index.json").read_text(encoding="utf-8"))["skills"], key=lambda s: s["id"])


def sources():
    return json.loads((ROOT/"sources.lock.json").read_text(encoding="utf-8"))["sources"]


def license_folder(repo):
    return "catalog/licenses/"+repo.replace("/", "_")


def origins():
    return {i: (repo, spec["commit"], one) for repo, spec in sources().items() for i, one in spec["skills"].items()}


def skills_page():
    skills, home = every_skill(), origins()
    count = Counter(s["category"] for s in skills)
    out = ["# Skills", NOTE,
           f"{len(skills)} skills in {len(count)} areas. Each is a folder of instructions in [catalog/skills](../catalog/skills), "
           "adapted from an open-source project. [Provenance](provenance/CATALOG.md) lists the exact source of each one.",
           "`python3 vt.py skills recommend \"what you want to do\"` picks some, `skills search WORDS` searches, `skills inspect ID --full` prints one, and `skills disable ID` hides one.",
           "What was checked: every skill's main file was read in full and every reference file in part, by AI reviewers and not by a person. Scripts were "
           "read, then run in a fence on made-up cases with known results; `tools list` says what is known about each. `skills validate` checks structure, links, size, permissions and credentials. None of this proves that "
           "a skill gives good advice in your case.",
           "## Areas", " · ".join(f"[{catalog.CATEGORIES[c]}](#{catalog.CATEGORIES[c].lower().replace(' ', '-').replace(',', '').replace('/', '')}) {n}"
                                  for c, n in sorted(count.items(), key=lambda x: list(catalog.CATEGORIES).index(x[0])))]
    for key, name in catalog.CATEGORIES.items():
        mine = [s for s in skills if s["category"] == key]
        if mine:
            out += [f"## {name}", table(["Skill", "What you get", "May need", "From"], [
                [f"[{s['id']}](../catalog/skills/{s['id']}/SKILL.md)", s["summary"], ", ".join(s["permissions"]).replace("_", " ") or "nothing",
                 home[s["id"]][0]] for s in mine])]
    return "\n\n".join(out)+"\n"


def workflows_page():
    plans = workflows.load()
    out = ["# Plans and roles", NOTE, f"{len(plans)} ready-made plans and {len(roles.ROLES)} roles. When no plan fits, `ask` puts one together "
           "from skills. A role is a contract: what it gets to see, what it may do and what it must hand over. The result is refused when something "
           "is missing. Roles are instructions for a model or a person. They are not people, and nobody is imitated.",
           "Steps marked **approval** wait for you. Nothing is sent, published or paid by VentureTrail itself.", "## Plans"]
    for plan in sorted(plans.values(), key=lambda p: p["id"]):
        rows = []
        for step in plan["steps"]:
            who = "calculated" if step.get("auto") else roles.ROLES[step["role"]]["name"] if step.get("role") else "you"
            rows.append([step["key"]+(" **approval**" if step.get("gate") else ""), who, step["do"], step.get("skill", ""), ", ".join(step["needs"])])
        out += [f"### {plan['name']}", f"`{plan['id']}` · {plan['summary']}", table(["Step", "Who", "Does", "Skill", "After"], rows)]
    out += ["## Roles", table(["Role", "Job", "Sees", "May", "Hands over"], [
        [r["name"], r["job"], ", ".join(r["sees"]), ", ".join(r["may"]).replace("_", " ") or "nothing", ", ".join(r["gives"])] for r in roles.ROLES.values()])]
    return "\n\n".join(out)+"\n"


def usage(name, spec):
    parts, last = [name], None
    for names, how in spec["options"]:
        flag = names[0].startswith("-")
        takes = how.get("action") in (None, "append")
        value = how.get("metavar") or ("|".join(map(str, how["choices"])) if how.get("choices") and len(how["choices"]) < 7 else names[0].lstrip("-").upper().replace("-", "_"))
        if flag:
            text = names[0]+(f" {value}" if takes else "")
            parts.append(text if how.get("required") else f"[{text}]")
        else:
            if "after --" in (how.get("help") or ""):
                parts.append(None)
                last = f"-- {value} ..."
                continue
            many = {"*": f"[{value} ...]", "+": f"{value} ...", "?": f"[{value}]"}.get(how.get("nargs"), value)
            parts.append(many)
    return " ".join(p for p in [*parts, last] if isinstance(p, str))


def commands_page():
    out = ["# Commands", NOTE, f"{len(cli.COMMANDS)} commands. Run them as `python3 vt.py COMMAND`, or `vt COMMAND` after installing. "
           "Options such as `--db`, `--project`, `--json` and `--request` go before the command. `--help` after a command explains its options.",
           "**Writes** says whether a command can change your project file. Commands that change earlier records show the effect first and ask for a code."]
    alone = {n: s for n, s in cli.COMMANDS.items() if " " not in n}
    groups = [("Single commands", alone)]+[(f"{g}: {text}", {n: s for n, s in cli.COMMANDS.items() if n.startswith(g+" ")}) for g, text in commands.GROUPS.items()]
    for title, some in groups:
        out += [f"## {title}", table(["Command", "What it does", "Writes"], [
            [f"`{usage(n, s)}`", s["help"], "yes" if s["writes"] else ""] for n, s in some.items()])]
    out += ["## Formulas", "`calc FORMULA` prints a formula's inputs with an example.", table(["Formula", "For", "How"], [
        [f"`{n}`", f["purpose"], f["text"]] for n, f in finance.FORMULAS.items()])]
    return "\n\n".join(out)+"\n"


def provenance_page():
    out = ["# Where each skill comes from", NOTE, "Every row links to the exact revision that was read. SHA-256 values of all original and shipped files are in "
           "[sources.lock.json](../../sources.lock.json). \"Changed\" means that at least one shipped file differs from the original; what was changed and why "
           "is in [catalog/edits.jsonl](../../catalog/edits.jsonl). `python3 tools/build_catalog.py` rebuilds the catalog from checkouts of the same revisions."]
    for repo, spec in sources().items():
        link = f"https://github.com/{repo}"
        rows = []
        for name, one in sorted(spec["skills"].items()):
            changed = sum(one["shipped"].get(f) != h for f, h in one["originals"].items())
            rows.append([f"[{name}](../../catalog/skills/{name}/SKILL.md)", f"[{one['path']}]({link}/tree/{spec['commit']}/{one['path']})",
                         len(one["originals"]), f"yes, {changed} of {len(one['originals'])}" if changed else "no"])
        out += [f"## {repo}", f"Revision [{spec['commit'][:12]}]({link}/tree/{spec['commit']}) · {', '.join(spec['license'])} · "
                f"[license text](../../{license_folder(repo)})", table(["Skill", "Source folder", "Files", "Changed"], rows)]
    return "\n\n".join(out)+"\n"


def parity_page():
    """What makerskills can do and what answers to it here, from the list that the tests check."""
    listed = json.loads((ROOT/"evaluation/makerskills_parity.json").read_text(encoding="utf-8"))
    said = tooling.STATUS
    out = ["# What came over from makerskills", NOTE, f"{len(listed['skills'])} skills of [coreyhaines31/makerskills](https://github.com/coreyhaines31/makerskills/tree/{listed['source']['commit']}), "
           f"compared on {listed['checked']}. Most of them are instructions for an assistant. Here the parts that can be worked out exactly are programs with tests. Commands are run as `python3 vt.py COMMAND`.",
           "This is a comparison of what is there, not of how good the results are. Both were not tried side by side with the same people or tasks.",
           table(["Skill", "There", "Here", "Checked", "Limits"], [[r["skill"], r["upstream"], r["venturetrail"], f"{r['status']}. {r['verification']}", r["limitations"]] for r in listed["skills"]]),
           "## What the words mean", table(["Status", "Meaning"], [[k, v] for k, v in said.items()]),
           "## Files", "Where a file holds code or tables from there, the notice stands at its top.",
           table(["Skill", "Taken over from", "Files here", "Needs"], [[r["skill"], ", ".join(r["reused"] or ()) or "nothing", ", ".join(f.rsplit("vtlib/", 1)[-1] for f in r["new_files"]) or "none", r["needs"]] for r in listed["skills"]])]
    return "\n\n".join(out)+"\n"


def notices():
    out = [START, "# Skill catalog", "The skills in [catalog/skills](catalog/skills) are adapted from the projects below. Each skill folder names its source and says that it "
           "was modified. [Provenance](docs/provenance/CATALOG.md) lists every skill with its source folder and revision."]
    for repo, spec in sources().items():
        out += [f"## Skills from [{repo}](https://github.com/{repo}/tree/{spec['commit']})",
                f"{'; '.join(c.rstrip('.') for c in spec['copyright'])} · [{', '.join(spec['license'])}]({license_folder(repo)}) · {len(spec['skills'])} skill{'s' if len(spec['skills']) > 1 else ''}"]
    out += ["## Work of others inside these skills", "The source projects credit these authors. The credits also stay in the files.",
            table(["Skills", "Credit"], WITHIN)]
    return "\n\n".join([*out, END])


def pages():
    third = (ROOT/"THIRD_PARTY.md").read_text(encoding="utf-8")
    before, _, rest = third.partition(START)
    after = rest.partition(END)[2]
    return {"docs/Skills.md": skills_page(), "docs/Workflows.md": workflows_page(), "docs/Commands.md": commands_page(), "docs/Makerskills-parity.md": parity_page(),
            "docs/provenance/CATALOG.md": provenance_page(), "THIRD_PARTY.md": before.rstrip()+"\n\n"+notices()+(after or "\n")}


def main(argv):
    stale = []
    for name, text in pages().items():
        path = ROOT/name
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            stale.append(name)
            if "--check" not in argv:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
    if stale and "--check" in argv:
        raise SystemExit("Out of date: "+", ".join(stale)+". Run python3 tools/build_docs.py")
    print("Written: "+", ".join(stale) if stale else "The generated documentation is up to date")


if __name__ == "__main__":
    main(sys.argv[1:])
