"""Run the calculators and checkers that came with the imported skills, inside a fence.

A script runs only while it is byte for byte the one that was reviewed. It gets an empty working folder, a clean
environment and the files a person named, and nothing else: no network, no other programs, no reading or
writing elsewhere. The fence uses Python's audit events. It stops mistakes and surprises in reviewed code. It is
not a prison for hostile code, which is why the hash check comes first.

`catalog/samples/SKILL.json` describes each script and holds made-up cases with the results they must give.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import catalog
from .values import require

MAX_OUTPUT, TIME = 2_000_000, 60
STATUS = {
    "GUIDANCE_ONLY": "Written instructions. An assistant or a person does the work",
    "IMPLEMENTED": "Code is there, nothing has checked its results",
    "STRUCTURALLY_VALIDATED": "The code was read and runs, its results were not compared with known ones",
    "FIXTURE_TESTED": "Gives the expected results for made-up cases, each time the tests run",
    "INTEGRATION_TESTED": "Also tested together with the rest of VentureTrail",
    "LIVE_VERIFIED": "Also used once against the real service or program",
    "BLOCKED": "Cannot be tested here. The reason is given",
    "DEPRECATED": "Kept for its text. Something better here replaces it"}

FENCE = r'''
import json, os, sys
given = json.loads(sys.argv[1])
here, script = os.path.realpath(given["work"]), given["script"]
read = [os.path.realpath(p) for p in given["read"]] + [here]
code = [os.path.realpath(p) for p in {sys.prefix, sys.base_prefix, sys.exec_prefix, os.path.dirname(os.__file__)}] + ["/usr/share/zoneinfo", "/dev/null", "/dev/urandom", "/etc/localtime"]
inside = lambda path, places: any(path == p or path.startswith(p.rstrip(os.sep)+os.sep) for p in places)
CHANGE = ("os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.link", "os.symlink", "os.truncate", "os.chmod", "os.chown", "os.utime", "shutil.")
NEVER = ("socket.", "subprocess.", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "os.kill", "ctypes.", "webbrowser.", "urllib.", "http.", "ftplib.", "smtplib.", "pty.", "winreg.", "signal.pthread_kill")
def fence(event, args):
    if event.startswith(NEVER):
        raise PermissionError("VentureTrail keeps scripts from using " + event)
    if event == "open" and isinstance(args[0], (str, bytes)):
        path = os.path.realpath(os.fsdecode(args[0]))
        writes = isinstance(args[1], str) and set(args[1]) & set("wax+") or isinstance(args[2], int) and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
        if not inside(path, [here] if writes else read + code) and (writes or os.path.exists(path)):
            raise PermissionError(("writing to " if writes else "reading ") + path + " was not allowed. Name the file on the command line")
    elif event.startswith(CHANGE):
        for name in args:
            if isinstance(name, (str, bytes)) and not inside(os.path.realpath(os.fsdecode(name)), [here]):
                raise PermissionError("changing " + os.fsdecode(name) + " was not allowed")
    elif event in ("os.listdir", "os.scandir") and isinstance(args[0], (str, bytes)):
        path = os.path.realpath(os.fsdecode(args[0]))
        if not inside(path, read + code):
            raise PermissionError("looking into " + path + " was not allowed")
import runpy, encodings.idna, encodings.utf_8_sig, encodings.latin_1, encodings.ascii
sys.path.insert(0, os.path.dirname(script))
sys.argv = [script] + given["args"]
sys.addaudithook(fence)
runpy.run_path(script, run_name="__main__")
'''


def samples(skill):
    """What is known about the scripts of one skill, by file name."""
    path = catalog.HOME/"samples"/f"{skill}.json" if catalog.HOME else None
    return json.loads(path.read_text(encoding="utf-8")) if path and path.is_file() else {}


def scripts(skill=None):
    """Every script of the built-in skills, as {"skill/name": facts}."""
    require(catalog.HOME, "This copy of VentureTrail has no skill catalog. Use the full download.")
    out = {}
    for path in sorted((catalog.HOME/"skills").glob(f"{skill or '*'}/scripts/*.py")):
        key, name = path.parts[-3], path.stem
        about = samples(key).get(path.name, {})
        cases = about.get("cases", [])
        out[f"{key}/{name}"] = dict(id=f"{key}/{name}", skill=key, path=str(path), title=about.get("title") or name.replace("_", " ").capitalize(), about=about.get("about", ""), needs=about.get("needs", ""),
                                    status=about.get("status") or ("FIXTURE_TESTED" if cases else "IMPLEMENTED"), problems=about.get("problems", []), cases=cases, helper=about.get("helper", False))
    return out


def get(key):
    found = scripts(key.split("/")[0]) if re.fullmatch(r"[a-z0-9-]+/\w+", key) else {}
    if key not in found:
        every = scripts()
        same = [k for k in every if k.split("/")[1] == key.replace("-", "_")]
        require(len(same) == 1, f"No tool {key!r}. See: tools list")
        return every[same[0]]
    return found[key]


def _reviewed(tool):
    """Refuse a script that differs from the recorded one."""
    path = Path(tool["path"])
    entry = catalog.read_manifest(path.parents[1]/"skill.json")
    for one in path.parent.glob("*.py"):
        name = one.relative_to(path.parents[1]).as_posix()
        require(hashlib.sha256(one.read_bytes()).hexdigest() == entry.get("files", {}).get(name), f"{name} of {tool['skill']} is not the file that was reviewed, so it is not run. See: skills validate {tool['skill']}")


def run(tool, args, files=None, stdin=None, timeout=TIME, keep=None, outside=True):
    """Run one script. `files` are written to its working folder first, `keep` receives the files it made.

    An argument that names an existing file or folder outside becomes readable to the script, and only that.
    With `outside` off, arguments are only text and the script sees nothing but `files`.
    """
    _reviewed(tool)
    script = str(Path(tool["path"]).resolve())
    home = Path(tempfile.mkdtemp(prefix="venturetrail-tool-")).resolve()
    try:
        work = home/"work"
        work.mkdir()
        for name, text in (files or {}).items():
            place = (work/name).resolve()
            require(work in place.parents, f"{name} leads out of the working folder")
            place.parent.mkdir(parents=True, exist_ok=True)
            place.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")
        before = {p: p.read_bytes() for p in work.rglob("*") if p.is_file()}
        readable, passed = [str(Path(script).parents[1])], []
        for arg in map(str, args):
            flag, sign, value = arg.partition("=") if arg.startswith("--") else ("", "", arg)
            named = Path(value).expanduser()
            if outside and value and len(value) < 1000 and (named.is_absolute() or not (work/value).exists()) and named.exists():
                full = str(named.resolve())
                readable.append(full)
                arg = flag+sign+full
            passed.append(arg)
        env = dict(HOME=str(home), USERPROFILE=str(home), TMPDIR=str(work), TEMP=str(work), TMP=str(work), PATH="", LANG="C.UTF-8", PYTHONUTF8="1", RESEARCH_OPS_NO_CONFIG="1", NO_COLOR="1", COLUMNS="100")
        env.update({k: os.environ[k] for k in ("SYSTEMROOT", "TZ") if k in os.environ})
        command = [sys.executable, "-I", "-B", "-X", "utf8", "-c", FENCE, json.dumps(dict(work=str(work), script=script, read=readable, args=passed))]
        start = time.monotonic()
        with (home/"out").open("w+b") as out, (home/"err").open("w+b") as err:
            child = subprocess.Popen(command, cwd=work, env=env, stdin=subprocess.PIPE, stdout=out, stderr=err)
            try:
                child.communicate((stdin or "").encode(), timeout=timeout)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
                raise ValueError(f"{tool['id']} did not finish within {timeout:g} seconds") from None
            sizes = os.fstat(out.fileno()).st_size, os.fstat(err.fileno()).st_size
            require(max(sizes) <= MAX_OUTPUT, f"{tool['id']} wrote more than {MAX_OUTPUT//1_000_000} MB")
            out.seek(0)
            err.seek(0)
            said, trouble = out.read().decode("utf-8", "replace"), err.read().decode("utf-8", "replace")
        made = {p.relative_to(work).as_posix(): p for p in sorted(work.rglob("*")) if p.is_file() and not p.is_symlink() and before.get(p) != p.read_bytes()}
        texts = {name: p.read_text(encoding="utf-8", errors="replace") for name, p in made.items() if p.stat().st_size <= MAX_OUTPUT}
        if keep and made:
            _keep(made, Path(keep))
        tidy = lambda text: text.replace(str(work)+os.sep, "").replace(str(work), ".")  # noqa: E731
        return dict(tool=tool["id"], args=[str(a) for a in args], code=child.returncode, output=tidy(said), trouble=tidy(_last(trouble)), made=texts, seconds=round(time.monotonic()-start, 2))
    finally:
        shutil.rmtree(home, ignore_errors=True)


def _last(text):
    """A crash report shortened to what went wrong."""
    if "Traceback (most recent call last)" not in text:
        return text
    return "It stopped with an error: "+(text.strip().splitlines() or [""])[-1]


def _keep(made, folder):
    folder.mkdir(parents=True, exist_ok=True)
    there = [n for n in made if (folder/n).exists()]
    require(not there, f"{folder} already has {', '.join(there[:3])}. Name another folder")
    for name, path in made.items():
        (folder/name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, folder/name)


# Checking against known results ---------------------------------------------------------

def value_at(data, path):
    """Follow a path such as rows[2].name or summary.total. [] keeps every item, # counts them."""
    for part in re.findall(r"[^.\[\]]+|\[\d*\]", path):
        if part == "#":
            data = len(data)
        elif part == "[]":
            data = list(data.values()) if isinstance(data, dict) else list(data)
        elif part.startswith("["):
            data = data[int(part[1:-1])]
        elif isinstance(data, list) and not part.isdigit():
            data = [row[part] for row in data]
        else:
            data = data[int(part) if isinstance(data, list) else part]
    return data


def same(found, wanted):
    if isinstance(wanted, bool) or isinstance(found, bool) or not isinstance(wanted, (int, float)):
        return type(found) is type(wanted) and (len(found) == len(wanted) and all(map(same, found, wanted)) if isinstance(wanted, list) else found == wanted)
    return isinstance(found, (int, float)) and abs(found-wanted) <= max(1e-9, abs(wanted)*1e-6)


def differences(case, result):
    """Where a result differs from what the case says it must be."""
    out = []
    if result["code"] != case.get("exit", 0):
        out.append(f"ended with {result['code']}, not {case.get('exit', 0)}: {result['trouble'].strip()[-300:]}")
    text = result["made"].get(case["reads"], "") if case.get("reads") else result["output"]
    out += [f"does not say {t!r}" for t in case.get("says", ()) if t not in text+result["trouble"]]
    out += [f"should not say {t!r}" for t in case.get("never", ()) if t in text+result["trouble"]]
    if case.get("gives"):
        try:
            data = json.loads(text)
        except ValueError:
            return out+["did not answer with JSON"]
        for path, wanted in case["gives"].items():
            try:
                found = value_at(data, path)
            except (KeyError, IndexError, TypeError, ValueError):
                out.append(f"has no {path}")
                continue
            if not same(found, wanted):
                out.append(f"{path} is {json.dumps(found, ensure_ascii=False)[:200]}, not {json.dumps(wanted, ensure_ascii=False)[:200]}")
    return out


def check(tool):
    """Run the sample cases of one script. Returns [(case, [differences])]."""
    out = []
    for case in tool["cases"]:
        try:
            out.append((case, differences(case, run(tool, case.get("args", ()), case.get("files"), case.get("stdin"), outside=False))))
        except ValueError as error:
            out.append((case, [str(error)]))
    return out
