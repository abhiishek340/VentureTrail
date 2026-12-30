"""The skill catalog: find, check, switch, copy and write skills.

A skill is a folder with SKILL.md for the assistant and skill.json for this module. Built-in skills live in
`catalog/skills` and are found through a small generated index. A project can keep its own in
`.venturetrail/skills`, where they are found the same way without changing any VentureTrail code.
"""
import collections
import hashlib
import json
import math
import os
import re
from pathlib import Path

from .evidence import find_secrets
from .values import is_text, require

# An installed copy keeps the catalog in a hidden folder, so that an assistant sees one skill and not hundreds.
HOME = next((p/name for p in Path(__file__).resolve().parents for name in (".catalog", "catalog") if (p/name/"index.json").is_file()), None)
LOCAL = Path(".venturetrail/skills")
CHOICES = Path(".venturetrail/skills.json")
PERMISSIONS = ("read_files", "write_files", "run_commands", "network", "browser")
LISTS = ("use_when", "not_when", "inputs", "optional", "outputs", "permissions", "related", "asks", "caveats", "steps", "checks", "on_failure")
NEEDED = ("id", "name", "version", "category", "summary", "use_when", "not_when", "inputs", "outputs", "permissions", "asks", "hosts", "origin")
KNOWN = set(NEEDED) | set(LISTS) | {"source", "files", "notes"}
CATEGORIES = {
    "founder-intelligence": "Founder intelligence", "business-strategy": "Business strategy", "decision-making": "Decision-making",
    "research": "Research", "competitive-intelligence": "Competitive intelligence", "knowledge-management": "Knowledge management",
    "product-management": "Product management", "software-engineering": "Software engineering", "architecture": "Architecture",
    "frontend": "Frontend engineering", "backend": "Backend engineering", "data-engineering": "Data engineering",
    "ai-engineering": "AI engineering", "devops": "DevOps", "quality-assurance": "Quality assurance", "accessibility": "Accessibility",
    "performance": "Performance", "security": "Defensive security", "finance": "Finance", "fundraising": "Fundraising",
    "marketing": "Marketing", "seo": "SEO", "sales": "Sales", "customer-success": "Customer success", "hiring": "Hiring",
    "engineering-management": "Engineering management", "leadership": "Leadership", "productivity": "Productivity",
    "communication": "Communication", "automation": "Automation", "design-ux": "Design and UX", "analytics": "Analytics",
    "personal-intelligence": "Personal intelligence", "agent-development": "Agent development",
    "skill-authoring": "Skill creation and evaluation"}
MAX_BYTES = 400_000


# Finding ------------------------------------------------------------------------

def built_in():
    require(HOME, "This copy of VentureTrail has no skill catalog. Use the full download.")
    return {e["id"]: dict(e, folder=str(HOME/"skills"/e["id"])) for e in json.loads((HOME/"index.json").read_text(encoding="utf-8"))["skills"]}


def local(base="."):
    found = {}
    for path in sorted((Path(base)/LOCAL).glob("*/skill.json")):
        try:
            entry = read_manifest(path)
        except ValueError:
            entry = {}
        name = entry["id"] if is_text(entry.get("id")) else path.parent.name
        rough = dict(id=name, name=name, category="unusable", summary="Its skill.json is not usable. See: skills validate", version="0.0.0", origin="project")
        usable = all(is_text(entry.get(f)) for f in rough) and all(isinstance(entry.get(f, []), list) for f in LISTS)
        found[name] = dict(entry if usable else rough, folder=str(path.parent))
    return found


def read_manifest(path):
    try:
        entry = json.loads(Path(path).read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(f"{path} is not valid JSON: {error}") from None
    require(isinstance(entry, dict), f"{path} must hold one JSON object")
    return entry


def load(base=".", everything=False):
    """Skills by id. A project's own skill replaces a built-in one of the same id. Switched-off ones are left out."""
    found = built_in() if HOME else {}
    found.update(local(base))
    off = choices(base)["off"]
    for key, entry in found.items():
        entry["enabled"] = key not in off and entry.get("category") not in off
    return {k: e for k, e in found.items() if everything or e["enabled"]}


def get(key, base="."):
    found = load(base, everything=True)
    if key not in found:
        import difflib
        near = difflib.get_close_matches(key, found, 3, 0.5)
        raise ValueError(f"No skill {key!r}."+(f" Did you mean {' or '.join(near)}?" if near else " Try: skills search WORDS"))
    entry = found[key]
    return dict(read_manifest(Path(entry["folder"])/"skill.json"), folder=entry["folder"], enabled=entry["enabled"])


# Switching on and off -------------------------------------------------------------

def choices(base="."):
    path = Path(base)/CHOICES
    saved = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return dict(off=list(saved.get("off", [])))


def switch(names, on, base="."):
    """Turn skills or whole categories on or off for this project folder."""
    known = load(base, everything=True)
    unknown = [n for n in names if n not in known and n not in CATEGORIES]
    require(not unknown, f"No skill or category called {', '.join(unknown)}")
    off = set(choices(base)["off"])
    off = off-set(names) if on else off | set(names)
    opened = {known[n]["category"] for n in names if n in known} & off if on else set()
    if opened:  # Turning on some skills of a category that is off keeps its others off.
        off = off-opened | {k for k, e in known.items() if e["category"] in opened and k not in names}
    path = Path(base)/CHOICES
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    _write(path, json.dumps(dict(off=sorted(off)), indent=1)+"\n")
    return sorted(off)


def _write(path, text):
    """Replace a file in one step, so an interruption leaves the old one."""
    fresh = path.with_name(path.name+".new")
    fresh.write_text(text, encoding="utf-8")
    os.replace(fresh, path)


# Checking -------------------------------------------------------------------------

def problems(entry, folder, known=(), quick=False):
    """Everything wrong with one skill, as short sentences. `quick` trusts the content of files that match their recorded hash."""
    folder, out = Path(folder), []
    missing = [f for f in NEEDED if not entry.get(f) and f not in ("inputs", "permissions")]
    out += [f"skill.json has no {', '.join(missing)}"] if missing else []
    extra = sorted(set(entry)-KNOWN)
    out += [f"skill.json has unknown fields: {', '.join(extra)}"] if extra else []
    if missing:
        return out
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", entry["id"]) or len(entry["id"]) > 64:
        out.append("The id must be lower-case words joined by hyphens, at most 64 characters")
    if folder.name != entry["id"]:
        out.append(f"The folder is called {folder.name}, not {entry['id']}")
    if not re.fullmatch(r"\d+\.\d+\.\d+", entry["version"]):
        out.append("The version must look like 1.0.0")
    if entry["category"] not in CATEGORIES:
        out.append(f"Unknown category {entry['category']!r}")
    for field in LISTS:
        value = entry.get(field, [])
        if not isinstance(value, list) or not all(is_text(v) for v in value):
            out.append(f"{field} must be a list of short texts")
    if set(entry["permissions"])-set(PERMISSIONS):
        out.append(f"Permissions can only be {', '.join(PERMISSIONS)}")
    if len(entry["asks"]) < 2:
        out.append("Give at least two example requests in asks")
    out += [f"Related skill {r} does not exist" for r in entry.get("related", ()) if known and r not in known]
    out += _file_problems(entry, folder, quick)
    return out


def _file_problems(entry, folder, quick):
    out, main = [], folder/"SKILL.md"
    if not main.is_file():
        return ["SKILL.md is missing"]
    text = main.read_text(encoding="utf-8")
    head = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    if not head:
        return ["SKILL.md has no header between --- lines"]
    named = re.search(r"^name:\s*(\S+)\s*$", head[1], re.M)
    if not named or named[1] != entry["id"]:
        out.append("The name in SKILL.md differs from the id")
    if not re.search(r"^description:\s*\S", head[1], re.M):
        out.append("SKILL.md has no description")
    if len(head[2].split()) < 60:
        out.append("SKILL.md says too little to follow (under 60 words)")
    if TODO in text:
        out.append("SKILL.md is still the draft: replace step 3 with the method")
    present = files(folder)
    if sum((folder/f).stat().st_size for f in present) > MAX_BYTES:
        out.append(f"The folder is larger than {MAX_BYTES//1000} KB")
    recorded = entry.get("files", {})
    same = {name for name, digest in recorded.items() if name in present and hashlib.sha256((folder/name).read_bytes()).hexdigest() == digest}
    for name in present:
        path = folder/name
        if path.is_symlink():
            out.append(f"{name} is a link. Copy the file instead")
        elif quick and name in same:
            continue
        elif path.suffix in (".md", ".py", ".json", ".txt", ".csv"):
            found = find_secrets(path.read_text(encoding="utf-8", errors="replace"))
            out += [f"{name} seems to contain a {kind}" for kind in found]
        if path.suffix == ".py":
            try:
                compile(path.read_text(encoding="utf-8"), name, "exec")
            except SyntaxError as error:
                out.append(f"{name} does not run: {error.msg} on line {error.lineno}")
    out += _dead_links(folder, present)
    if any(name.endswith(".py") for name in present) and "run_commands" not in entry["permissions"]:
        out.append("It has a script, so the permissions must include run_commands")
    out += [f"{name} differs from its recorded hash" for name in recorded if name not in same]
    out += [f"{name} is not listed in skill.json" for name in present if recorded and name not in recorded and name not in ("skill.json", "LICENSE")]
    return out


def _dead_links(folder, present):
    """Links to files that are not there. Code samples and templates show addresses that belong to somebody else's folder."""
    out, beside = [], bool(HOME) and folder.resolve().parent == (HOME/"skills").resolve()
    for name in present:
        if not name.endswith(".md") or name.startswith("templates/") or (folder/name).is_symlink():
            continue
        text = re.sub(r"```.*?```|`[^`\n]*`", "", (folder/name).read_text(encoding="utf-8", errors="replace"), flags=re.S)
        for target in sorted(set(re.findall(r"(?<!!)\[[^\]]*\]\(([^)#\s]+)", text))):
            if re.match(r"[a-z]+:|/", target) or re.search(r"[<>{}]", target) or target in ("url", "link"):
                continue
            goal = Path(os.path.normpath(folder/Path(name).parent/target))
            if folder not in goal.parents and not beside:  # A neighbour that may not have been copied along.
                continue
            if not goal.exists():
                out.append(f"{name} points to {target}, which is not there")
    return out


def files(folder):
    folder = Path(folder)
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != ".DS_Store")


def clashes(entries):
    """Requests claimed by more than one skill, which would make the choice between them arbitrary."""
    claimed, out = {}, []
    for key, entry in entries.items():
        for ask in entry.get("asks", ()):
            other = claimed.setdefault(" ".join(re.findall(r"\w+", ask.casefold())), key)
            if other != key:
                out.append(f"{other} and {key} both claim: {ask}")
    return out


def validate(base=".", only=None, quick=False):
    """Check every skill, or some. Returns {id: [problems]} for those with problems, plus "catalog" for shared ones.

    `quick` answers whether the catalog is complete and unchanged, without reading every text again.
    """
    entries = load(base, everything=True)
    found = {}
    for key, entry in entries.items():
        if only and key not in only:
            continue
        try:
            wrong = problems(read_manifest(Path(entry["folder"])/"skill.json"), entry["folder"], entries, quick)
        except (ValueError, OSError) as error:
            wrong = [str(error)]
        if wrong:
            found[key] = wrong
    shared = clashes(entries)
    if HOME and not only and not quick:
        fresh = index_of(sorted((HOME/"skills").glob("*/skill.json")))
        if fresh != json.loads((HOME/"index.json").read_text(encoding="utf-8")):
            shared.append("index.json does not match the skills. Run tools/build_catalog.py --index")
    return dict(found, catalog=shared) if shared else found


INDEXED = ("id", "name", "version", "category", "summary", "use_when", "not_when", "inputs", "outputs", "permissions", "related", "asks", "origin")


def index_of(manifests):
    """The part of each manifest that discovery needs. The last example request stays out: it is kept for testing."""
    entries = []
    for path in manifests:
        entry = read_manifest(path)
        row = {k: entry[k] for k in INDEXED if entry.get(k)}
        row["asks"] = entry["asks"][:2]
        entries.append(row)
    _vocabulary(entries, {read_manifest(p)["id"]: Path(p).parent/"SKILL.md" for p in manifests})
    return dict(format=1, skills=sorted(entries, key=lambda e: e["id"]))


def _vocabulary(entries, texts, size=60):
    """Give each entry the words that set its instructions apart, so a request in other words still finds it."""
    from .router import words  # pylint: disable=import-outside-toplevel
    bags = {}
    for entry in entries:
        body = re.sub(r"```.*?```|^>.*?$|https?://\S+", " ", texts[entry["id"]].read_text(encoding="utf-8").split("\n---\n", 1)[-1].split("## Working rules")[0], flags=re.S | re.M)
        bags[entry["id"]] = collections.Counter(w for w in words(body) if not w.isdigit() and len(w) > 2)
    seen = collections.Counter(w for bag in bags.values() for w in bag)
    for entry in entries:
        bag = bags[entry["id"]]
        ranked = sorted(bag, key=lambda w: (-(1+math.log(bag[w]))*math.log(len(bags)/seen[w]+.01), w))
        entry["terms"] = " ".join(sorted(ranked[:size]))


# Copying into an assistant's skill folder ---------------------------------------------

MARK = ".venturetrail-skills.json"


def copy_to(names, target, base="."):
    """Copy skills to a skills folder that the person named. Edited copies are left alone and reported."""
    target, entries = Path(target).expanduser(), load(base, everything=True)
    chosen = [k for k, e in entries.items() if k in names or e["category"] in names]
    unknown = [n for n in names if n not in entries and n not in CATEGORIES]
    require(not unknown, f"No skill or category called {', '.join(unknown)}")
    target.mkdir(parents=True, exist_ok=True)
    noted, done, kept = _noted(target), [], []
    for key in chosen:
        source, home = Path(entries[key]["folder"]), target/key
        if home.exists() and (key not in noted or _digest(home) != noted[key]):
            kept.append(key)
            continue
        fresh = target/f".{key}.new"
        _clear(fresh)
        for name, raw in _content(source).items():
            (fresh/name).parent.mkdir(parents=True, exist_ok=True)
            (fresh/name).write_bytes(raw)
        _clear(home)
        os.replace(fresh, home)
        noted[key] = _digest(home)
        done.append(key)
    _write(target/MARK, json.dumps(noted, indent=1, sort_keys=True)+"\n")
    return dict(copied=done, kept=kept)


def refresh(target, base="."):
    """Bring copied skills up to date with the catalog."""
    target = Path(target).expanduser()
    noted, entries = _noted(target), load(base, everything=True)
    require(noted, f"No skills were copied to {target} by VentureTrail")
    current = [k for k in noted if k in entries and (target/k).is_dir() and _digest(target/k) == _digest_of(_content(Path(entries[k]["folder"])))]
    result = copy_to([k for k in noted if k in entries and k not in current], target, base)
    return dict(result, current=current)


def take_away(names, target):
    """Remove copied skills that nobody edited."""
    target = Path(target).expanduser()
    noted, gone, kept = _noted(target), [], []
    for key in names or list(noted):
        require(key in noted, f"{key} was not copied to {target} by VentureTrail")
        if (target/key).is_dir() and _digest(target/key) != noted[key]:
            kept.append(key)
            continue
        _clear(target/key)
        del noted[key]
        gone.append(key)
    if noted:
        _write(target/MARK, json.dumps(noted, indent=1, sort_keys=True)+"\n")
    elif (target/MARK).exists():
        (target/MARK).unlink()
    return dict(removed=gone, kept=kept)


def _noted(target):
    path = Path(target)/MARK
    noted = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    require(isinstance(noted, dict) and all(re.fullmatch(r"[a-z0-9-]+", k) for k in noted), f"{path} names something that is not a skill")
    return noted


def _content(folder):
    """What a copy of a skill holds: its files, and the license of the project it came from."""
    found = {name: (folder/name).read_bytes() for name in files(folder)}
    terms = (read_manifest(folder/"skill.json").get("source") or {}).get("license_file")
    if terms and HOME and "LICENSE" not in found and folder.resolve().parent == (HOME/"skills").resolve():
        found["LICENSE"] = (HOME/terms).read_bytes()
    return found


def _digest_of(content):
    whole = hashlib.sha256()
    for name in sorted(content):
        whole.update(name.encode()+b"\0"+hashlib.sha256(content[name]).digest())
    return whole.hexdigest()


def _digest(folder):
    return _digest_of({name: (Path(folder)/name).read_bytes() for name in files(folder)})


def _clear(folder):
    """Delete a folder this module made, file by file. Links are removed, never followed."""
    folder = Path(folder)
    if not folder.is_dir() or folder.is_symlink():
        return
    for path in sorted(folder.rglob("*"), reverse=True):
        path.rmdir() if path.is_dir() and not path.is_symlink() else path.unlink()
    folder.rmdir()


# Writing a new one ----------------------------------------------------------------

TODO = "Do the work. Replace this line with the method that makes this skill worth having."
DRAFT = """---
name: {id}
description: {summary} Use when {when}.
---

# {name}

{summary}

## Before starting

Ask for anything missing from this list, one question at a time:

- What outcome does the person need, and by when?
- What do they already know, and where is it written down?

## Steps

1. Restate the request in one sentence and confirm the goal.
2. Collect the inputs. Mark each as observed, reported or assumed.
3. {todo}
4. Check the result against the section below before showing it.

## Check before finishing

- Every number and claim names its source, or is labelled as an assumption.
- The result answers the question that was asked.

## If something goes wrong

Say what is missing and what would resolve it. Do not fill gaps with invented details.
"""


def create(key, category, summary, base="."):
    """Start a new skill in this project."""
    require(re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", key or ""), "Name it with lower-case words joined by hyphens, such as weekly-stock-check")
    require(category in CATEGORIES, f"Choose a category: {', '.join(CATEGORIES)}")
    require(is_text(summary), "Say in one sentence what the person gets")
    require(key not in load(base, everything=True), f"A skill called {key} already exists")
    folder, summary = Path(base)/LOCAL/key, summary.strip().rstrip(".")+"."
    folder.mkdir(parents=True)
    name = key.replace("-", " ").capitalize()
    entry = dict(id=key, name=name, version="0.1.0", category=category, summary=summary, use_when=[f"someone needs {name.lower()}"],
                 not_when=["the request is about something else"], inputs=["the goal"], optional=[], outputs=["a short written result"],
                 permissions=[], related=[], asks=[f"Help me with {name.lower()}", f"I need {name.lower()} done"], caveats=[],
                 hosts=["claude-code", "codex", "any"], origin="local")
    (folder/"skill.json").write_text(json.dumps(entry, indent=1, ensure_ascii=False)+"\n", encoding="utf-8")
    (folder/"SKILL.md").write_text(DRAFT.format(todo=TODO, when=entry["use_when"][0], **entry), encoding="utf-8")
    return folder
