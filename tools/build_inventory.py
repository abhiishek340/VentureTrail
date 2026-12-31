"""Write catalog/capabilities.json: every skill and every imported script with its state.

    python3 tools/build_inventory.py            write it
    python3 tools/build_inventory.py --check    say whether it is up to date
"""
import ast
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"skills/venture-trail/scripts"))
from vtlib import abilities, catalog, tooling  # noqa: E402  pylint: disable=wrong-import-position

TARGET = ROOT/"catalog/capabilities.json"


def facts(tool):
    """What the code itself shows, read without running it."""
    path = Path(tool["path"])
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    imports = sorted({a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}-{"__future__", ""})
    beside = {p.stem for p in path.parent.glob("*.py")}
    guide = (path.parents[1]/"SKILL.md").read_text(encoding="utf-8")
    entry = catalog.read_manifest(path.parents[1]/"skill.json")
    known = getattr(sys, "stdlib_module_names", None)
    return dict(lines=len(text.splitlines()), named_in_guide=path.name in guide, uses=sorted(set(imports) & beside), packages=sorted(set(imports)-beside-set(known)) if known else [], keys=[],
                license=entry["source"]["license"], source=f"{entry['source']['repo']}@{entry['source']['commit'][:12]}:{entry['source']['path']}/scripts/{path.name}",
                changed=entry["files"][f"scripts/{path.name}"] != entry["source"]["originals"][f"scripts/{path.name}"])


def build():
    found, tools = abilities.register(ROOT), tooling.scripts()
    listed = {k: dict(v, **facts(tools[k])) for k, v in found["tools"].items()}
    return dict(format=1, note="Written by tools/build_inventory.py. A state follows from the sample cases in catalog/samples, which run with the tests.",
                states=tooling.STATUS, skills_by_state=abilities.counts(found["skills"].values()), scripts_by_state=abilities.counts(found["tools"].values()), skills=found["skills"], scripts=listed)


if __name__ == "__main__":
    fresh = json.dumps(build(), indent=1, ensure_ascii=False)+"\n"
    if "--check" in sys.argv:
        raise SystemExit(0 if TARGET.is_file() and TARGET.read_text(encoding="utf-8") == fresh else "catalog/capabilities.json is out of date. Run tools/build_inventory.py")
    TARGET.write_text(fresh, encoding="utf-8")
    print({k: v for k, v in json.loads(fresh).items() if k.endswith("by_state")})
