"""Correct one file of an imported skill, and record what changed and why.

    python3 tools/fix_catalog.py CORRECTION.json     {"id": "skill", "file": "scripts/x.py", "old": "...", "new": "...", "why": "..."}, or a list of these

Writes the shipped file, its hash in skill.json and the entry in catalog/edits.jsonl, so that tools/build_catalog.py gives
the same file from a fresh checkout. Run `build_catalog.py --index` afterwards.
"""
import contextlib
import json
import os
from pathlib import Path
import sys
import time

from build_catalog import EDITS, HOME, check_script, digest, marked
from vtlib import catalog


@contextlib.contextmanager
def alone(path=HOME/".fixing"):
    """One correction at a time, because several people may be reviewing."""
    for _ in range(200):
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL))
            break
        except FileExistsError:
            time.sleep(.1)
    else:
        raise SystemExit(f"Another correction is running. If not, delete {path}")
    try:
        yield
    finally:
        path.unlink()


def fix(change):
    folder, name = HOME/"skills"/change["id"], change["file"]
    path, entry = folder/name, catalog.read_manifest(folder/"skill.json")
    if entry["origin"] != "adapted" or name not in entry["files"] or name == "SKILL.md" or not change["why"].strip():
        raise SystemExit(f"{change['id']} {name}: only listed files of imported skills, other than SKILL.md, are corrected here, with a reason")
    text = path.read_text(encoding="utf-8")
    if digest(text.encode()) != entry["files"][name]:
        raise SystemExit(f"{name} was changed by hand. Put it back first")
    if text.count(change["old"]) != 1:
        raise SystemExit(f"{name}: the old text occurs {text.count(change['old'])} times, not once: {change['old'][:80]!r}")
    new = text.replace(change["old"], change["new"])
    new = new if "Changed by VentureTrail from the original in" in new[:600] else marked(name, new, entry["source"]["repo"])
    wrong = check_script(name, new, {p.stem for p in path.parent.glob("*.py")}) if name.endswith(".py") else []
    if wrong:
        raise SystemExit("\n".join(wrong))
    rows = [json.loads(line) for line in EDITS.read_text(encoding="utf-8").splitlines()]
    row = next(r for r in rows if r["id"] == change["id"])
    row["edits"].append({k: change[k] for k in ("file", "old", "new", "why")})
    entry["files"][name] = digest(new.encode())
    path.write_text(new, encoding="utf-8")
    (folder/"skill.json").write_text(json.dumps(entry, indent=1, ensure_ascii=False)+"\n", encoding="utf-8")
    EDITS.write_text("".join(json.dumps(r, ensure_ascii=False)+"\n" for r in rows), encoding="utf-8")
    print(f"Corrected {change['id']} {name}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    given = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    with alone():
        for one in given if isinstance(given, list) else [given]:
            fix(one)
