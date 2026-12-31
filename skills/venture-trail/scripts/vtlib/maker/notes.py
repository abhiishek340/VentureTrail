"""Project knowledge as a folder of Markdown notes with [[links]], for Obsidian and similar programs, and back again.

The checks (orphans, dead ends, untouched raw material, missing topics, review queue, one-author vaults) and the folders that
stay untouched come from makerskills:
  Repository: https://github.com/coreyhaines31/makerskills  Commit: d1ca17e61d017b2c68570e7b5261546efcda88d2
  Files: skills/second-brain/SKILL.md, skills/second-brain/references/schema.md, skills/company-brain/SKILL.md, skills/company-brain/references/schema.md
  MIT License. Copyright (c) 2026 Corey Haines. The full text is in licenses/makerskills/LICENSE.
Changed for VentureTrail: written as code over the project's own records.

Each note carries a mark of what was written. A note whose content no longer fits its mark was edited by a person, so an
export leaves it alone and an import offers the edit as a correction.
"""
import collections
import datetime as dt
import json
from pathlib import Path
import re

from . import yaml_lite
from .. import evidence
from ..model import PROTECTED, TYPES
from ..values import require, sha

HOME = "VentureTrail"
LONG = ("text", "summary", "rationale", "note")  # The first of these a record has becomes the body of the note.
END = "%% VentureTrail: links and data, written again at each export %%"
RESERVED = {"projects", "daily", "templates", "inbox", "notes", "team", "drafts"}
LINK = re.compile(r"(?<!\\)(!?)\[\[([^\]\n|#^]*)(?:[#^][^\]\n|]*)?(?:\|[^\]\n]*)?\]\]")


def label(row):
    d = row["data"]
    name = next((d[k] for k in ("title", "name", "statement", "question", "goal", "subject", "about") if isinstance(d.get(k), str)), row["record"])
    return re.sub(r"[\[\]|#^\n]+", " ", name).strip()[:80] or row["record"]


def simple(v):
    return isinstance(v, (str, int, float, bool)) or isinstance(v, list) and all(isinstance(x, str) for x in v)


def write(row, state, names):
    """One record as a note."""
    data, body = row["data"], next((k for k in LONG if isinstance(row["data"].get(k), str)), None)
    head = dict(id=row["record"], type=row["type"], revision=row["id"], state="withdrawn" if row["op"] == "retract" else state, aliases=[label(row)], body=body)
    fields = {k: v for k, v in data.items() if k != body and simple(v)}
    packed = {k: v for k, v in data.items() if k != body and v is not None and not simple(v)}
    text = "---\n"+"".join(f"{k}: {json.dumps(v, ensure_ascii=False)}\n" for k, v in head.items() if v is not None)
    text += "".join(f"x-{k}: {json.dumps(v, ensure_ascii=False)}\n" for k, v in fields.items())+"---\n"
    text += (data[body] if body else "")+f"\n\n{END}\n\n# {label(row)}\n"
    links = [(l.get("role", "uses"), l["from"]) for l in row.get("inputs", ()) if l.get("from")]
    if links:
        text += "\n## Links\n\n"+"\n".join(f"- {role} [[{name}|{names.get(name, name)}]]" for role, name in links)+"\n"
    for k, v in packed.items():
        text += f"\n## {k}\n\n```json\n{json.dumps(v, ensure_ascii=False, indent=1)}\n```\n"
    return stamp(text)


def stamp(text):
    """Put the mark into the last header line."""
    return re.sub(r"\n---\n", f"\nmark: {sha(text.encode())[:20]}\n---\n", text, count=1)


def untouched(text):
    found = re.search(r"\nmark: ([0-9a-f]{20})(?=\n---\n)", text)
    return bool(found) and stamp(text[:found.start()]+text[found.end():]) == text


def head_of(text):
    """The header lines and the rest. Lines a person typed without quotes are read as simple YAML."""
    text = text.replace("\r\n", "\n")
    found = re.match(r"---\n(.*?)\n?---(?:\n|\Z)", text, re.S)
    if not found:
        return {}, text
    out = {}
    try:
        for line in found[1].split("\n"):
            key, sign, value = line.partition(": ")
            if not sign:
                raise ValueError
            out[key] = json.loads(value)
    except ValueError:
        out = yaml_lite.read(found[1])
        require(isinstance(out, dict), "The header is not a list of names and values")
    return out, text[found.end():]


def parse(text):
    """What a note says: its header, its fields and the text above the VentureTrail line."""
    head, rest = head_of(text)
    require(END in rest, "The line that starts with %% VentureTrail was removed, so the text cannot be told from the links")
    fields = {k[2:]: v for k, v in head.items() if k.startswith("x-") and v is not None}
    if head.get("body"):
        above = rest[:rest.index(END)]
        fields[head["body"]] = above[:-2] if above.endswith("\n\n") else above.rstrip("\n")
    for k, block in re.findall(r"^## (\w+)\n\n```json\n(.*?)\n```$", rest[rest.index(END):], re.M | re.S):
        fields[k] = json.loads(block)
    return head, fields


def inside(root):
    """Every note in the folder. Hidden folders and links to elsewhere are not followed."""
    out = []
    for p in sorted(root.rglob("*.md")):
        parts = p.relative_to(root).parts
        if not any(x.startswith(".") for x in parts) and p.is_file() and not any(q.is_symlink() for q in [p, *p.parents][:len(parts)]):
            out.append(p)
    return out


def load(path):
    require(path.stat().st_size <= evidence.LIMIT, f"{path.name} is larger than {evidence.LIMIT//1_000_000} MB")
    with path.open(encoding="utf-8", newline="") as f:
        return f.read()


def export(project, folder):
    """Write every record as a note under FOLDER/VentureTrail. Notes a person edited stay as they are."""
    root = Path(folder)
    require(root.is_dir(), f"There is no folder {root}. Make it first, or choose your vault")
    rows, states = project.rows(), project.states()
    require(rows, "There is nothing in this project yet")
    names, made, kept, same = {k: label(r) for k, r in rows.items()}, [], [], 0
    home = root/HOME
    require(not home.is_symlink(), f"{home} leads somewhere else")
    notes = {f"{r['type']}/{k}.md": write(r, states[k]["state"], names) for k, r in rows.items()}
    index = "---\ntitle: \"Index\"\n---\n# Index\n"
    for kind in TYPES:
        some = [k for k, r in rows.items() if r["type"] == kind and r["op"] != "retract"]
        if some:
            index += f"\n## {kind}\n\n"+"\n".join(f"- [[{k}|{names[k]}]]" for k in some)+"\n"
    notes["INDEX.md"] = stamp(index)
    for name, text in notes.items():
        path = home/name
        require(not path.is_symlink() and not path.parent.is_symlink(), f"{path} leads somewhere else")
        if path.exists():
            old = load(path)
            if old == text:
                same += 1
                continue
            if not untouched(old):
                kept.append(name)
                continue
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as f:
            f.write(text)
        made.append(name)
    return dict(folder=str(home), written=made, unchanged=same, kept=kept)


def changes(project, folder):
    """What an import would do: corrections of records, new sources, and notes that need a person."""
    root = Path(folder)
    require(root.is_dir(), f"There is no folder {root}")
    rows, out, seen = project.rows(), dict(edits=[], new=[], stuck=[], unchanged=0), {}
    known = {r["data"].get("sha256") for r in rows.values() if r["op"] != "retract"}
    for path in inside(root):
        name = path.relative_to(root).as_posix()
        try:
            text = load(path)
            if untouched(text):
                out["unchanged"] += 1
                continue
            head, _ = head_of(text)
            if path.name == "INDEX.md" and "mark" in head:
                continue
            if "id" not in head or "mark" not in head:
                if sha(text.encode()) in known:
                    out["unchanged"] += 1
                elif path.parent.name.casefold() not in RESERVED and text.strip():
                    when = next((str(head[k])[:10] for k in ("captured", "date", "created") if head.get(k)), None)
                    out["new"].append(dict(note=name, title=str(head.get("title") or path.stem), observed=when, trust=head.get("trust")))
                continue
            head, fields = parse(text)
            record = head["id"]
            require(record in rows, f"{record} is not in this project")
            require(record not in seen, f"{record} is also in {seen.get(record)}. Keep one of them")
            seen[record] = name
            row = rows[record]
            require(row["type"] == head.get("type"), f"{record} is a {row['type']}, not a {head.get('type')}")
            changed = {k: fields.get(k) for k in {*fields, *row["data"]} if fields.get(k) != row["data"].get(k)}
            if not changed:
                out["unchanged"] += 1
                continue
            require(row["op"] != "retract", f"{record} was withdrawn")
            require(row["type"] not in PROTECTED, f"A {row['type']} cannot be edited. {PROTECTED.get(row['type'])}")
            require(row["id"] == head.get("revision"), f"{record} was changed in the project after this note was written. Compare the two, then move or delete the note, export again and repeat your edit")
            require(not ("text" in changed and row["data"].get("file")), f"The text of {record} belongs to {row['data'].get('file')}. Change that file, then use `refresh {record}`")
            out["edits"].append(dict(note=name, record=record, fields=changed, before={k: row["data"].get(k) for k in changed}))
        except (ValueError, UnicodeDecodeError, KeyError) as error:
            out["stuck"].append(dict(note=name, why=str(error)))
    return out


def apply(project, folder, reason, observed=None, only=None):
    """Bring the edits in, each as a correction with a reason, and new notes as sources."""
    plan, done = changes(project, folder), []
    for e in plan["edits"]:
        if only and e["note"] not in only:
            continue
        try:
            evidence.guard(json.dumps(e["fields"], ensure_ascii=False), e["note"])
            fields = dict(e["fields"])
            if "text" in fields and project.get(e["record"])["data"].get("sha256"):
                fields["sha256"] = None  # It no longer has the content of what was imported.
            project.update(e["record"], fields, reason)
            done.append(e["note"])
        except ValueError as error:
            plan["stuck"].append(dict(note=e["note"], why=str(error)))
    for n in plan["new"]:
        if only and n["note"] not in only:
            continue
        day = n["observed"] or observed
        try:
            require(day, "It has no date. Add a line `captured: 2026-03-01` to its header, or use --observed")
            path = Path(folder)/n["note"]
            evidence.import_document(project, path.name, load(path).encode(), dict(title=n["title"], observed=day, kind="note", ref=n["note"]))
            done.append(n["note"])
        except ValueError as error:
            plan["stuck"].append(dict(note=n["note"], why=str(error)))
    return dict(plan, done=done)


def bare(text):
    """The text without code, where double brackets mean something else."""
    return re.sub(r"```.*?(?:```|\Z)|`[^`\n]*`", "", text, flags=re.S)


def day_of(value):
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def check(folder, today):
    """Broken links, lonely notes and neglected ones, in any vault."""
    root = Path(folder)
    require(root.is_dir(), f"There is no folder {root}")
    notes, out = {}, []

    def say(kind, note, text):
        out.append(dict(kind=kind, note=note, text=text))
    for p in inside(root):
        name = p.relative_to(root).as_posix()
        try:
            text = load(p)
            head, rest = head_of(text)
        except (ValueError, UnicodeDecodeError) as error:
            say("not read", name, f"{error}")
            continue
        notes[name] = dict(head=head, links=[m[2].strip() for m in LINK.finditer(bare(rest)) if m[2].strip()], raw=rest)
    by = collections.defaultdict(list)
    for name, n in notes.items():
        by[Path(name).stem.casefold()].append(name)
        by[name[:-3].casefold()].append(name)
        for a in n["head"].get("aliases") or () if isinstance(n["head"].get("aliases"), list) else ():
            by[str(a).casefold()].append(name)
    files = {p.name.casefold() for p in root.rglob("*") if p.suffix != ".md" and p.is_file()}
    into, wanted, shown = collections.Counter(), collections.defaultdict(set), {}
    for name, n in notes.items():
        for target in n["links"]:
            goal = target[:-3] if target.lower().endswith(".md") else target
            hits = sorted(set(by.get(goal.casefold(), ())))
            if hits:
                into.update(h for h in hits if h != name)
                if len(hits) > 1:
                    say("unclear link", name, f"[[{target}]] fits {len(hits)} notes: {', '.join(hits[:4])}")
            elif Path(target).name.casefold() not in files:
                wanted[goal.casefold()].add(name)
                shown.setdefault(goal.casefold(), goal)
    for goal, where in sorted(wanted.items(), key=lambda w: (-len(w[1]), w[0])):
        if len(where) >= 3:
            say("missing topic", sorted(where)[0], f"[[{shown[goal]}]] is linked from {len(where)} notes and does not exist. Write it")
        else:
            for name in sorted(where):
                say("broken link", name, f"[[{shown[goal]}]] does not exist")
    waiting, writers = [], collections.Counter()
    for name, n in notes.items():
        top, h = name.split("/")[0].casefold(), n["head"]
        index = Path(name).stem.casefold() in ("index", "readme", "home")
        if h.get("author"):
            writers[str(h["author"])] += 1
        if top == "raw":
            if not any(f"{name}" in o["raw"] or Path(name).stem in o["raw"] for k, o in notes.items() if k != name and not k.startswith("raw/")):
                say("not used yet", name, "No other note mentions this raw material")
        elif top not in RESERVED and not index:
            if not into[name]:
                say("orphan", name, "No note links here")
            if not n["links"]:
                say("dead end", name, "It links to nothing")
        when = next((day_of(h[k]) for k in ("reviewed", "verified", "updated", "captured", "date") if h.get(k)), None)
        if when and (today-when).days > 183 and h.get("trust") not in ("deprecated", "superseded") and top not in RESERVED | {"raw"}:
            say("old", name, f"Last looked at on {when}")
        if h.get("trust") == "unreviewed":
            waiting.append((when or today, name))
    late = [name for when, name in sorted(waiting) if (today-when).days > 30]
    if len(waiting) > 20 or late:
        say("review", (late or [waiting[0][1]])[0], f"{len(waiting)} notes wait for review, {len(late)} of them for more than a month")
    total = sum(writers.values())
    if total >= 10 and len(writers) > 1 and writers.most_common(1)[0][1] > total*0.8:
        say("one voice", "", f"{writers.most_common(1)[0][0]} wrote more than 80% of the notes. The others may not be using it")
    return dict(notes=len(notes), findings=out)
