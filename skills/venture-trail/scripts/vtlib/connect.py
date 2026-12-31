"""Connections to other programs and services through the servers their makers or others maintain.

A connection is added by name and does nothing until a person uses it. What may be called is decided here, not by the
server: tools that read, once a person has accepted them as they are. A tool that changes something also has to be on
the connection's `allow` list, and every single call is shown first and confirmed with a code that works once.
The files hold names of environment variables, never keys.
"""
import contextlib
import datetime as dt
import functools
import json
import os
import re
import secrets
import shlex
import stat
import time
from pathlib import Path

from . import evidence, mcp_client
from .mcp_client import Failed
from .values import dumps, require, sha

PRESETS = Path(__file__).with_name("integrations.json")
CONFIG, STATE = "connections.json", "connections-state.json"
PER_MINUTE, CODE_MINUTES = 60, 15
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
VARIABLE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
PRIVATE = re.compile(r"(?i)token(?!s)|secret|password|passwd|credential|authorization|cookie|api[_-]?key|(?:^|[_-])(?:key|pass|auth|pat)(?:$|[_-])")
# A tool with one of these words in its name is treated as one that changes something, whatever the server says about it.
CHANGES = set("add append approve archive assign cancel clear copy create delete disable dismiss drop edit enable exec execute fork insert install invite kill manage mark merge move patch pay "
              "post publish push put refund remove rename replace reset resolve revoke run schedule send set spawn star start stop submit transfer trigger unstar update upload upsert upgrade write".split())
DOWNLOADS = ("npx", "uvx", "docker")


@functools.lru_cache(maxsize=1)
def presets():
    return json.loads(PRESETS.read_text(encoding="utf-8"))["presets"]


# Files ---------------------------------------------------------------------------------

def _read(path):
    try:
        info = os.stat(path)
    except FileNotFoundError:
        return {}
    # A file that came along with a copied or cloned folder is readable by others, and it could name any program.
    require(os.name != "posix" or not stat.S_IMODE(info.st_mode) & 0o077, f"{path} can be read by others, so VentureTrail did not write it like this. Look at which programs it starts, then: chmod 600 {path}")
    try:
        found = json.loads(Path(path).read_text(encoding="utf-8"))
    except ValueError:
        found = None
    require(isinstance(found, dict) and all(isinstance(v, dict) for v in found.values()), f"{path} is damaged. Repair it or move it away")
    return found


def _write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fresh = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
    try:
        with os.fdopen(os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as out:
            json.dump(data, out, indent=1, ensure_ascii=False)
            out.write("\n")
        os.replace(fresh, path)
    finally:
        if fresh.exists():
            fresh.unlink()


@contextlib.contextmanager
def _changing(folder, name):
    """Read a file, let the caller change it, and write it. Two commands at once wait for each other."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock, end = folder/f".{name}.lock", time.monotonic()+5
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL, 0o600))
            break
        except FileExistsError:
            with contextlib.suppress(FileNotFoundError):
                if time.time()-lock.stat().st_mtime > 30:  # Left behind by a command that was ended.
                    lock.unlink()
            require(time.monotonic() < end, "Another command is changing the connections. Try again")
            time.sleep(.02)
    try:
        data = _read(folder/name)
        yield data
        _write(folder/name, data)
    finally:
        with contextlib.suppress(FileNotFoundError):
            lock.unlink()


def config(folder):
    found = _read(Path(folder)/CONFIG)
    for name, entry in found.items():
        check(name, entry)
    return found


def get(folder, name):
    found = config(folder)
    require(name in found, f"No connection is called {name}. "+(f"There are: {', '.join(sorted(found))}" if found else "Add one first: connect presets"))
    return found[name]


# Adding --------------------------------------------------------------------------------

def looks_secret(text):
    """What a value seems to be, when it does not belong in a file."""
    found = evidence.find_secrets(text)
    if found:
        return found[0]
    for word in re.findall(r"[A-Za-z0-9_+=-]{24,}", re.sub(r"sha256:[0-9a-f]{64}", "", VARIABLE.sub(" ", text))):
        if re.search(r"\d", word) and re.search(r"[A-Za-z]", word) and not re.fullmatch(r"[a-z]+(?:[-_][a-z0-9]+)+", word):
            return "key"
    return None


def check(name, entry):
    """Refuse an entry that cannot be right, or that holds a key."""
    require(NAME.fullmatch(name), "Name a connection with small letters, digits and hyphens")
    command, url = entry.get("program"), entry.get("url")
    require(bool(command) != bool(url), f"{name} needs either a program or an address")
    pairs = entry.get("env" if command else "headers") or {}
    require(isinstance(pairs, dict) and all(isinstance(v, str) for v in pairs.values()), f"The settings of {name} are damaged")
    if command:
        require(isinstance(command, list) and all(isinstance(c, str) and c and "\0" not in c for c in command), f"The program of {name} is damaged")
    else:
        mcp_client.address(url)
    require(isinstance(entry.get("allow"), list) and isinstance(entry.get("accepted"), dict) and type(entry.get("per_minute", PER_MINUTE)) is int, f"The entry {name} is damaged")
    for text in (command or [url]):
        if command and os.path.exists(text) and not evidence.find_secrets(text):  # Folder names can look like anything.
            continue
        require(not looks_secret(text), f"{name}: the {'program line' if command else 'address'} seems to hold a {looks_secret(text)}. Keys stay out of this file. Put it in an environment variable and name that with {'--env' if command else '--header'}")
    for number, text in enumerate(command or ()):
        flag, _, given = text.partition("=")
        after = command[number+1] if number+1 < len(command) else ""
        require(not (flag.startswith("--") and PRIVATE.search(flag) and (given or (after and not after.startswith("-")))), f"{name}: {flag} seems to take a key. Put the key in an environment variable and name it with --env")
    for key, text in pairs.items():
        require(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*" if command else r"[A-Za-z0-9-]+", key), f"{key} is not a usable name for a setting")
        private = PRIVATE.search(key) and VARIABLE.sub("", text).strip() not in ("", "Bearer", "Basic", "Token")
        require(not private and not looks_secret(text), f"{name}: {key} seems to hold a key. Write the name of an environment variable instead, like {'--env '+key if command else '--header '+chr(39)+key+': Bearer ${MY_KEY}'+chr(39)}")


def add(folder, name, preset=None, program=None, url=None, env=None, headers=None, given=None, renamed=None, base=None):
    """Write one connection down. Contacts nothing."""
    if not (program or url):
        preset = preset or name
        require(preset in presets(), f"There is no preset {preset}. See: connect presets. For your own server give --url or --program")
    require(not (preset and (program or url)), "Give a preset, an address or a program, not two of them")
    entry = dict(allow=[], accepted={}, per_minute=PER_MINUTE)
    if preset:
        spec, given = presets()[preset], given or {}
        asks = spec.get("asks") or {}
        missing = [k for k in asks if not given.get(k)]
        require(not missing, f"{spec['title']} needs {', '.join(f'--{k} ({asks[k]})' for k in missing)}")
        require(set(given) <= set(asks), f"{spec['title']} takes no {', '.join('--'+k for k in given if k not in asks)}")
        for key, value in given.items():
            require(Path(value).is_dir(), f"No folder at {value}")
        given = {k: str(Path(v).resolve()) for k, v in given.items()}
        entry.update(preset=preset, **({"url": spec["url"], "headers": dict(spec["headers"])} if "url" in spec
                                       else {"program": [given[c[1:-1]] if c[1:-1] in given and c[0]+c[-1] == "{}" else c for c in spec["program"]], "env": dict(spec["env"])}))
    elif url:
        entry.update(url=url, headers={})
    else:
        entry.update(program=list(program), env={}, folder=str(Path(base or ".").resolve()))
    require("program" in entry or not env, "An address takes --header, not --env")
    require("url" in entry or not headers, "A program takes --env, not --header")
    entry.get("env", {}).update(env or {})
    entry.get("headers", {}).update(headers or {})
    pairs = entry["env"] if "program" in entry else entry["headers"]
    known = set(names_of(entry))
    for old, new in (renamed or {}).items():
        require(old in known, f"{name} has no variable {old}. It uses: {', '.join(sorted(known)) or 'none'}")
        require(VARIABLE.fullmatch("${%s}" % new) and not looks_secret(new), "Give the name of the variable, not its value")
        for key in pairs:
            pairs[key] = pairs[key].replace("${%s}" % old, "${%s}" % new)
    check(name, entry)
    with _changing(folder, CONFIG) as all_:
        require(name not in all_, f"{name} exists already. Remove it first, or choose another name")
        all_[name] = entry
    return entry


def remove(folder, name):
    get(folder, name)
    with _changing(folder, CONFIG) as all_:
        all_.pop(name, None)
    with _changing(folder, STATE) as state:
        state.pop(name, None)


def names_of(entry):
    """The environment variables a connection needs."""
    return list(dict.fromkeys(n for text in (entry.get("env") or entry.get("headers") or {}).values() for n in VARIABLE.findall(text)))


def lacking(entry):
    return [n for n in names_of(entry) if not os.environ.get(n, "").strip()]


def target(entry):
    """What will be started or contacted, exactly, with names where keys go."""
    if "url" in entry:
        return entry["url"]
    path = mcp_client.program(entry["program"][0], entry.get("folder")) or entry["program"][0]
    return shlex.join([path, *entry["program"][1:]])


def announce(name, entry):
    """What a person is told before anything starts."""
    out = [f"{name}: {'contacts' if 'url' in entry else 'starts'} {target(entry)}"]
    if names_of(entry):
        out.append(f"  hands over the values of: {', '.join(names_of(entry))}")
    if "program" in entry and Path(entry["program"][0]).name in DOWNLOADS:
        out.append("  The program is downloaded on first use.")
    return "\n".join(out)


def _filled(entry):
    missing = lacking(entry)
    if missing:
        raise Failed("setting", f"Set {', '.join(missing)} in the environment first. VentureTrail does not store keys")
    pairs = entry.get("env") or entry.get("headers") or {}
    return {k: VARIABLE.sub(lambda m: os.environ[m[1]].strip(), v) for k, v in pairs.items()}


def clean(text, entry=None):
    """Take out keys, and control characters that could change what a terminal shows."""
    for key, setting in ((entry.get("env") or entry.get("headers") or {}) if entry else {}).items():
        for name in VARIABLE.findall(setting):
            value = os.environ.get(name, "").strip()
            if len(value) > 5 and (PRIVATE.search(name) or PRIVATE.search(key)):
                text = text.replace(value, f"[{name}]").replace(json.dumps(value)[1:-1], f"[{name}]")
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", text.replace("\r\n", "\n"))


# Permission ----------------------------------------------------------------------------

def kind_of(entry, tool):
    """read, write or never. For a preset with a read list only that list counts, whatever the server claims."""
    name, spec = tool["name"], presets().get(entry.get("preset"), {})
    if name in spec.get("never", ()):
        return "never"
    words = set(re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name).lower().replace("_", " ").replace("-", " ").replace(".", " ").replace("/", " ").replace(":", " ").split())
    notes = tool.get("annotations") if isinstance(tool.get("annotations"), dict) else {}
    listed = name in spec["read"] if spec.get("read") is not None else notes.get("readOnlyHint") is True and notes.get("destructiveHint") is not True
    return "read" if listed and not words & CHANGES else "write"


def pin(tool):
    """A code for all that a server says about a tool. `_meta` is left out, as it may differ on every call."""
    return sha(dumps({k: v for k, v in tool.items() if k != "_meta"}))


def _view(entry, tool):
    known = entry["accepted"].get(tool["name"])
    kind = kind_of(entry, tool)
    return dict(name=tool["name"], kind=kind, allowed=kind == "read" or kind == "write" and tool["name"] in entry["allow"],
                standing="new" if not known else "accepted" if known["pin"] == pin(tool) and known["kind"] == kind else "changed",
                about=clean(" ".join(str(tool.get("description") or "").split()), entry), takes=_takes(tool), pin=pin(tool))


def _takes(tool):
    schema = tool.get("inputSchema") if isinstance(tool.get("inputSchema"), dict) else {}
    fields, needed = schema.get("properties"), schema.get("required")
    needed = needed if isinstance(needed, list) else []
    return [clean(str(k))+("" if k in needed else "?") for k in fields] if isinstance(fields, dict) else []


# Contact -------------------------------------------------------------------------------

def health(folder):
    """How every connection stands. Looks at settings and programs, contacts nothing."""
    out, stored = [], _read(Path(folder)/STATE)
    for name, entry in sorted(config(folder).items()):
        last, missing = stored.get(name, {}), lacking(entry)
        state, reason = last.get("state", "never tested"), last.get("reason", "")
        if missing:
            state, reason = "missing setting", f"Set {', '.join(missing)}"
        elif "program" in entry and not mcp_client.program(entry["program"][0], entry.get("folder")):
            state, reason = "program missing", f"{entry['program'][0]} is not installed or not on the PATH"
        out.append(dict(name=name, preset=entry.get("preset"), target=target(entry), state=state, reason=reason, when=last.get("when"), server=last.get("server"),
                        accepted=len(entry["accepted"]), allow=entry["allow"]))
    return out


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _take_turn(folder, name, entry, count):
    """Keep to the connection's limit per minute, over all commands together."""
    limit, now = entry.get("per_minute", PER_MINUTE), time.time()
    with _changing(folder, STATE) as state:
        mine = state.setdefault(name, {})
        recent = [t for t in mine.get("calls", ()) if now-60 < t <= now]
        require(count <= limit, f"{name} is limited to {limit} calls a minute")
        if len(recent)+count > limit:
            wait = max(1, round(60-(now-recent[len(recent)+count-limit-1])))
            raise Failed("limit", f"{name} is limited to {limit} calls a minute. Try again in {wait} seconds")
        mine["calls"] = recent+[now]*count


@contextlib.contextmanager
def _open(folder, name, entry, timeout, stop, turns=1):
    """An open session, with the outcome written down. The reason of a failure never holds a key."""
    def note(state, reason="", **more):
        with _changing(folder, STATE) as all_:
            all_.setdefault(name, {}).update(more, state=state, reason=reason, when=_now().isoformat(timespec="seconds"))
    opened = False
    try:
        filled = _filled(entry)
        _take_turn(folder, name, entry, turns)
        line = mcp_client.Http(entry["url"], filled) if "url" in entry else mcp_client.Stdio(entry["program"], filled, entry.get("folder"))
        with mcp_client.Session(line, timeout, stop) as session:
            opened = True
            yield session
            note("working", server=dict({k: clean(v, entry)[:100] for k, v in session.server.items()}, protocol=session.version))
    except Failed as error:
        told = clean(evidence.redact(str(error)), entry)
        if error.kind not in ("changed", "stopped") and not (opened and error.kind == "answer") and not (error.kind == "limit" and "calls a minute" in told):
            note({"missing": "program missing", "setting": "missing setting"}.get(error.kind, "failing"), told[:500])
        raise Failed(error.kind, f"{name}: {told}" if not told.startswith(name) else told, error.sent) from None


def look(folder, name, timeout=120, stop=None):
    """Connect and read the list of tools."""
    entry = get(folder, name)
    with _open(folder, name, entry, timeout, stop) as session:
        tools = session.tools()
        found = dict(name=name, server=session.server, protocol=session.version, tools=[_view(entry, t) for t in tools], refused=session.turned_down)
    found["gone"] = sorted(set(entry["accepted"])-{t["name"] for t in found["tools"]})
    found["server"] = {k: clean(v, entry) for k, v in found["server"].items()}
    return found


def _identity(entry):
    return {k: entry.get(k) for k in ("preset", "program", "url", "env", "headers", "folder")}


def accept(folder, name, code=None, timeout=120, stop=None):
    """Show the tools as they are now, or with the code of exactly this list, accept them."""
    entry = get(folder, name)
    found = look(folder, name, timeout, stop)
    found["code"] = sha(dumps([_identity(entry), sorted([t["name"], t["pin"], t["kind"]] for t in found["tools"])]))[:8]
    found["accepted"] = False
    if code:
        require(code == found["code"], "The code does not fit the list as it is now. Read it again")
        with _changing(folder, CONFIG) as all_:
            require(name in all_ and _identity(all_[name]) == _identity(entry), f"{name} was changed meanwhile. Try again")
            all_[name]["accepted"] = {t["name"]: dict(pin=t["pin"], kind=t["kind"]) for t in found["tools"]}
            # Permission to change something was given for the tool as it was.
            all_[name]["allow"] = [t["name"] for t in found["tools"] if t["name"] in entry["allow"] and t["standing"] == "accepted"]
        found["accepted"] = True
    return found


def allow(folder, name, tool, on=True):
    """Permit one tool that changes something. Every call still needs its own code."""
    entry = get(folder, name)
    if on:
        known = entry["accepted"].get(tool)
        require(known, f"{name} has no accepted tool {tool}. First: connect accept {name}")
        kind = kind_now(entry, tool, known)
        require(kind != "never", f"VentureTrail does not call {tool}. Do this in the service itself")
        require(kind == "write", f"{tool} only reads, so it needs no permission")
    else:
        require(tool in entry["allow"], f"{tool} is not allowed for {name}")
    with _changing(folder, CONFIG) as all_:
        rest = [t for t in all_[name]["allow"] if t != tool]
        all_[name]["allow"] = sorted(rest+[tool]) if on else rest
    return all_[name]["allow"]


def _permitted(name, entry, steps):
    """Refuse a call before anything starts. Returns the steps that change something."""
    require(steps, "Name a tool")
    writes = []
    for tool, given in steps:
        require(isinstance(given, dict), f"The input for {tool} has to be a JSON object, for example {{\"query\": \"...\"}}")
        found = evidence.find_secrets(dumps(given))
        require(not found, f"The input for {tool} seems to contain: {', '.join(found)}. Leave it out")
        known = entry["accepted"].get(tool)
        require(known, f"{tool} is not an accepted tool of {name}. Read what it offers, then accept: connect accept {name}")
        kind = kind_now(entry, tool, known)
        require(kind != "never", f"VentureTrail does not call {tool}. Do this in the service itself")
        if kind == "write":
            require(tool in entry["allow"], f"{tool} may change something, and {name} only reads. To permit it: connect allow {name} {tool}")
            writes.append(tool)
    return writes


def kind_now(entry, tool, known):
    """What was accepted, unless the read list of the preset has become stricter since."""
    spec = presets().get(entry.get("preset"), {})
    if tool in spec.get("never", ()):
        return "never"
    return "write" if known["kind"] == "read" and spec.get("read") is not None and tool not in spec["read"] else known["kind"]


def call(folder, name, steps, code=None, timeout=60, stop=None, hold=None):
    """Call tools one after the other in one session. `steps` is a list of (tool, input).

    When a step may change something and there is no code, nothing is started: the exact calls come back with a code.
    `hold` is called with the results while the session is still open.
    """
    entry = get(folder, name)
    writes = _permitted(name, entry, steps)
    content = sha(dumps([name, _identity(entry), [[t, entry["accepted"][t]["pin"], g] for t, g in steps]]))
    if writes and not code:
        code = secrets.token_hex(4)
        with _changing(folder, STATE) as state:
            state.setdefault(name, {})["waiting"] = dict(code=sha(code), content=content, until=(_now()+dt.timedelta(minutes=CODE_MINUTES)).isoformat())
        return dict(called=False, code=code, writes=writes, steps=[dict(tool=t, input=g) for t, g in steps])
    if writes:
        _waiting(folder, name, code, content)
    results = []
    with _open(folder, name, entry, timeout, stop, len(steps)) as session:
        offered = {t["name"]: t for t in session.tools()}
        for tool, _ in steps:
            if tool not in offered:
                raise Failed("changed", f"the server no longer offers {tool}")
            if pin(offered[tool]) != entry["accepted"][tool]["pin"]:
                raise Failed("changed", f"the server changed {tool} since you accepted it. Read it again: connect accept {name}")
        if writes:
            _waiting(folder, name, code, content, spend=True)
        for tool, given in steps:
            try:
                got = session.call(tool, given)
            except Failed as error:
                if tool in writes and error.sent:
                    raise Failed(error.kind, f"{error}. It is not known whether {tool} took effect. Look in the service before you try again", True) from None
                raise
            results.append(dict(tool=tool, input=given, text=clean(words(got), entry), failed=got.get("isError") is True))
            if results[-1]["failed"]:
                break
        if hold:
            hold(results)
    return dict(called=True, server=session.server, results=results, skipped=[t for t, _ in steps[len(results):]])


def _waiting(folder, name, code, content, spend=False):
    """Is this the code for exactly these calls? With `spend` it is used up."""
    with _changing(folder, STATE) as state:
        mine = state.get(name, {})
        found = mine.get("waiting") or {}
        fits = found.get("code") == sha(code) and found.get("content") == content
        require(fits and _now() < dt.datetime.fromisoformat(found["until"]), f"This code is not for exactly this call, was used already, or is older than {CODE_MINUTES} minutes. Run it without --code to see it again")
        if spend:
            mine.pop("waiting")


def words(result):
    """The text of a result. Pictures and other files are named but not kept."""
    out = []
    for part in result.get("content") if isinstance(result.get("content"), list) else []:
        part = part if isinstance(part, dict) else {}
        kind, inner = part.get("type"), part.get("resource") if isinstance(part.get("resource"), dict) else {}
        if kind == "text":
            out.append(str(part.get("text") or ""))
        elif kind == "resource" and isinstance(inner.get("text"), str):
            out.append(inner["text"])
        elif kind == "resource_link":
            out.append(f"{part.get('name') or 'File'}: {part.get('uri')}")
        else:
            out.append(f"[{str(kind)[:20]} {str(part.get('mimeType') or inner.get('mimeType') or '')[:60]}, not kept]")
    if not any(o.strip() for o in out) and result.get("structuredContent") is not None:
        out.append(json.dumps(result["structuredContent"], indent=1, ensure_ascii=False))
    return "\n".join(out)


def save(project, folder, name, results, redact=False):
    """Keep what a service said as a source. It is what someone else reported, not something seen first-hand."""
    entry, good = get(folder, name), [r for r in results if not r["failed"]]
    text = "\n\n".join(r["text"] for r in good if r["text"].strip())
    require(text.strip(), "There is no text to save")
    asked = "; ".join(f"{r['tool']} {dumps(r['input'])}" for r in good)
    title = f"{(presets().get(entry.get('preset')) or {}).get('title', name)}: {', '.join(dict.fromkeys(r['tool'] for r in good))}"
    details = dict(title=title, ref=f"connection {name}: {asked}"[:1000], observed=project.ledger.today().isoformat(), quality="reported",
                   limitation="Sent by a connected service. Nobody has checked it")
    return evidence.import_document(project, f"{name}.md", text.encode(), details, redact_secrets=redact)
