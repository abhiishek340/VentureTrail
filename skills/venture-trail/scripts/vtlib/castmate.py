"""Hand one text to several model programs at once, read-only, and keep what each of them answered.

Adapted from castmate, https://github.com/coreyhaines31/makerskills, commit d1ca17e61d017b2c68570e7b5261546efcda88d2,
file skills/castmate/scripts/castmate.py. Copyright (c) 2026 Corey Haines. MIT License, see THIRD_PARTY.md.
Changed for VentureTrail: no write mode, an empty folder unless the person names one, no web tools for Claude Code,
state per call instead of per program, answers can be kept as records, results in the project folder, plain messages.

The programs and models are in castmate_tools.json. Your own go in ~/.config/venturetrail/castmate.json (or the folder
in VENTURETRAIL_CONFIG), in the same form. A file inside a project is not read, because it could name any program.
"""
import json
import os
import re
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime
from pathlib import Path

from .values import require

TABLE = Path(__file__).with_name("castmate_tools.json")
RUNS = Path(".venturetrail/castmate")
KILL_GRACE_S = 15
HEARTBEAT_S = 30
MAX_KEPT = 1_000_000  # Characters of one answer that are kept.
ENV_DENYLIST = {
    "NODE_OPTIONS", "NODE_EXTRA_CA_CERTS", "LD_PRELOAD", "LD_LIBRARY_PATH", "LD_AUDIT", "ELECTRON_RUN_AS_NODE",
    "PYTHONPATH", "PYTHONSTARTUP", "RUBYOPT", "PERL5OPT", "BASH_ENV", "ENV", "GIT_SSH_COMMAND", "GIT_EXTERNAL_DIFF",
}
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
PLACEHOLDER_RE = re.compile(r"\{(\w+)\}")
RESERVED_LABELS = {"prompt", "run"}
HINTS = [
    (re.compile(r"no longer supported for Gemini Code Assist for individuals|Please set an Auth method", re.I),
     "Gemini CLI needs an API key for personal accounts"),
    (re.compile(r"no output produced .*auto-denied|headless mode cannot prompt", re.I),
     "Antigravity dropped its answer because a tool call was denied. Narrow the text or ask another model"),
    (re.compile(r"\b401\b|unauthori[sz]ed|not logged in|invalid api key|please (log|sign) ?in|authentication (failed|required)", re.I),
     "Not logged in, or the login expired. Log in to this program again"),
    (re.compile(r"unknown model|model[^\n]{0,60}(not found|not supported|not available|does not exist|invalid)|invalid model", re.I),
     "This account cannot use that model. Pick another one from: castmate list"),
]
OK_RE = re.compile(r"[`*\"']*OK[.!]?[`*\"']*")


def config_file():
    return Path(os.environ.get("VENTURETRAIL_CONFIG") or Path.home()/".config"/"venturetrail")/"castmate.json"


def load_registry():
    data, user_file = json.loads(TABLE.read_text(encoding="utf-8")), config_file()
    if user_file.exists():
        try:
            user = json.loads(user_file.read_text(encoding="utf-8"))
        except ValueError as error:
            raise ValueError(f"{user_file} is not valid JSON: {error}") from None
        require(isinstance(user, dict), f"{user_file} must hold one JSON object")
        for key, tool in user.get("tools", {}).items():
            base = data["tools"].get(key, {})
            merged = {**base, **tool}
            for mode in ("readOnly", "closed"):
                if isinstance(base.get(mode), dict) and isinstance(tool.get(mode), dict):
                    merged[mode] = {**base[mode], **tool[mode]}
            data["tools"][key] = merged
        for section in ("castmates", "groups"):
            data[section].update(user.get(section, {}))
        data["defaults"].update(user.get("defaults", {}))
    for key, tool in data["tools"].items():
        require("binary" in tool, f"The tool {key!r} in {user_file} needs a \"binary\"")
        tool.setdefault("name", key)
    return data


def parse_spec(spec, reg):
    """Turn one name into a dict with tool, model and effort."""
    if spec in reg["castmates"]:
        return {"castmate": spec, **reg["castmates"][spec]}
    if spec in reg["tools"]:
        return {"castmate": spec, "tool": spec}
    require(":" in spec, f"No castmate called {spec!r}. See: castmate list")
    tool, _, rest = spec.partition(":")
    model, _, effort = rest.partition("@")
    require(tool in reg["tools"], f"No tool called {tool!r} in {spec!r}. Use one of: {', '.join(sorted(reg['tools']))}")
    require(all(not v.startswith("-") for v in (model, effort)), f"{spec!r} has an unusable model or effort")
    return {"castmate": spec, "tool": tool, "model": model, **({"effort": effort} if effort else {})}


def expand(specs, reg):
    out = []
    for spec in [s.strip() for s in specs.split(",") if s.strip()]:
        out.extend(parse_spec(s, reg) for s in reg["groups"].get(spec, [spec]))
    require(out, "Name at least one castmate, such as haiku. See: castmate list")
    for cm in out:
        require(cm.get("tool") in reg["tools"], f"{cm['castmate']} uses the tool {cm.get('tool')!r}, which is not set up")
    return out


def read_only_level(tool):
    return tool.get("readOnly", {}).get("level", "none")


def label_castmates(castmates):
    """Give each one its own file name, also when a name is used twice."""
    used = set()
    for cm in castmates:
        base = re.sub(r"[^A-Za-z0-9._-]", "_", cm["castmate"])
        if base in RESERVED_LABELS:
            base += "_castmate"
        label, n = base, 1
        while label in used:
            n += 1
            label = f"{base}-{n}"
        used.add(label)
        cm["label"] = label
    return castmates


def safe_env(extra):
    """The environment without variables that can load other code into a program."""
    env = {k: v for k, v in os.environ.items() if k not in ENV_DENYLIST and not k.startswith("DYLD_")}
    env.update(extra)
    env.pop("FORCE_COLOR", None)
    env.pop("CLICOLOR_FORCE", None)
    env["NO_COLOR"] = "1"
    return env


def substitute(template, values):
    return PLACEHOLDER_RE.sub(lambda m: str(values[m.group(1)]) if m.group(1) in values else m.group(0), template)


def build_invocation(reg, cm, prompt, out_dir, cwd, timeout, refs="", open_folder=True):
    tool, who = reg["tools"][cm["tool"]], cm["castmate"]
    binary = shutil.which(tool["binary"])
    require(binary, f"{who}: `{tool['binary']}` is not on the PATH. {('See '+tool['install']) if tool.get('install') else 'Install it first'}")
    mode = tool.get("readOnly") if open_folder or not tool.get("closed") else tool["closed"]
    require(mode is not None, f"{who}: {tool['name']} has no read-only mode set up, so it is not used")
    require(mode.get("level") in ("enforced", "best-effort"), f"{who}: the read-only level of {tool['name']} is {mode.get('level')!r}. Set it to enforced or best-effort")
    text = prompt+tool.get("promptSuffix", "")
    values = {"model": cm.get("model", ""), "effort": cm.get("effort", ""), "prompt": text, "last_message": str(out_dir/f"{cm['label']}.last.md"), "cwd": cwd, "refs": str(refs),
              "timeout_plus": int(timeout)+60}
    args = list(tool.get("args", []))
    for key in ("model", "effort"):
        if cm.get(key):
            require(key in tool, f"{who}: {tool['name']} has no {key} option set up")
            args += tool[key]
    args += mode.get("args", [])
    args += cm.get("extraArgs", [])
    args += tool.get("argsAfter", [])
    args = [substitute(a, values) for a in args]
    env = {k: substitute(v, values) for k, v in mode.get("env", {}).items()}
    shown = [binary]+["<prompt>" if a == text else a for a in args]
    return {"argv": [binary]+args, "stdin": text if tool.get("prompt", "stdin") == "stdin" else None, "env": safe_env(env), "cwd": cwd,
            "command": " ".join(shlex.quote(a) for a in shown), "last_message": values["last_message"] if tool.get("output") == "last_message" else None}


def kill_group(proc, sig):
    try:
        os.killpg(proc.pid, sig)
    except (ProcessLookupError, PermissionError, AttributeError):
        try:
            proc.send_signal(sig)
        except ProcessLookupError:
            pass


def terminate(proc):
    kill_group(proc, signal.SIGTERM)
    try:
        proc.wait(timeout=KILL_GRACE_S)
    except subprocess.TimeoutExpired:
        kill_group(proc, getattr(signal, "SIGKILL", signal.SIGTERM))
        proc.wait()


class Flight:
    """The programs of one call to `dispatch`, so that an interruption reaches all of them and starts no more."""

    def __init__(self, tell):
        self.active, self.lock, self.abort, self.tell = {}, threading.Lock(), threading.Event(), tell

    def beat(self, stop):
        while not stop.wait(HEARTBEAT_S):
            with self.lock:
                running = [f"{label} (process {p.pid}, {int(time.monotonic()-s)}s)" for label, (p, s) in self.active.items()]
            if running:
                self.tell("still working: "+", ".join(running))

    def execute(self, inv, out_dir, label, timeout):
        raw_path, err_path, start, timed_out = out_dir/f"{label}.raw", out_dir/f"{label}.stderr", time.monotonic(), False
        with open(raw_path, "wb") as out, open(err_path, "wb") as err:
            # Look and start under one lock, so an interruption cannot miss a program that starts in between.
            with self.lock:
                if self.abort.is_set():
                    raw_path.unlink()
                    err_path.unlink()
                    return {"status": "aborted"}
                proc = subprocess.Popen(inv["argv"], cwd=inv["cwd"], env=inv["env"], stdin=subprocess.PIPE if inv["stdin"] is not None else subprocess.DEVNULL,
                                        stdout=out, stderr=err, start_new_session=os.name == "posix")
                self.active[label] = (proc, start)
            self.tell(f"started {label} (process {proc.pid})")
            if inv["stdin"] is not None:
                def feed():
                    try:
                        proc.stdin.write(inv["stdin"].encode())
                        proc.stdin.close()
                    except OSError:
                        pass
                threading.Thread(target=feed, daemon=True).start()
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                terminate(proc)
            kill_group(proc, signal.SIGTERM)  # Ends anything the program left behind.
            with self.lock:
                self.active.pop(label, None)
        output = _text(raw_path)
        last = Path(inv["last_message"]) if inv["last_message"] else None
        if last and last.exists():
            last_text = _text(last)
            last.unlink()
            output = last_text if last_text.strip() else output
        if timed_out:
            output += f"\n\n[castmate: timed out after {timeout:g}s; output above is partial]\n"
        raw_path.unlink()
        err_path.write_text(_text(err_path), encoding="utf-8")
        output_file = out_dir/f"{label}.md"
        output_file.write_text(output, encoding="utf-8")
        status = "timeout" if timed_out else "aborted" if self.abort.is_set() and proc.returncode != 0 else "error" if proc.returncode != 0 else "success" if output.strip() else "empty"
        return {"status": status, "exitCode": proc.returncode, "pid": proc.pid, "durationS": round(time.monotonic()-start, 1), "words": len(output.split()),
                "outputFile": str(output_file), "stderrFile": str(err_path)}


def _text(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read(MAX_KEPT+1)
    return ANSI_RE.sub("", text if len(text) <= MAX_KEPT else text[:MAX_KEPT]+"\n\n[castmate: the rest was too long and is not kept]\n")


def setup_hint(tool, *texts):
    blob = "\n".join(texts)
    for pattern, hint in HINTS:
        if pattern.search(blob):
            if tool.get("setup") == "gemini-cli" and hint.startswith("Not logged in"):
                hint = "Gemini CLI uses an API key on personal accounts. Signing in with Google does not fix this"
            return hint+(f". See {tool['install']}" if tool.get("install") else "")
    return None


def last_lines(text, n=3, width=300):
    return " | ".join([line.strip() for line in text.splitlines() if line.strip()][-n:])[-width:]


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40].strip("-") or "untitled"


def dispatch(reg, castmates, prompt, out_dir, cwd, timeout, open_folder=True, tell=None):
    """Run every castmate and write one file per answer and a `run.json` that says what happened."""
    require(os.name == "posix", "Castmates need macOS or Linux, because on Windows the programs they start could not be ended safely")
    flight = Flight(tell or (lambda text: print(f"castmate: {text}", file=sys.stderr, flush=True)))
    with tempfile.TemporaryDirectory(prefix="castmate-refs-") as refs:
        for name, text in reg.get("files", {}).items():
            (Path(refs)/name).write_text(text, encoding="utf-8")
        invocations = {cm["label"]: build_invocation(reg, cm, prompt, out_dir, cwd, timeout, refs, open_folder) for cm in castmates}
        out_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        (out_dir/"prompt.md").write_text(prompt, encoding="utf-8")
        stop = threading.Event()
        threading.Thread(target=flight.beat, args=(stop,), daemon=True).start()
        pool = ThreadPoolExecutor(max_workers=max(1, int(reg["defaults"].get("maxParallel", 4))))
        futures, aborted = {}, False
        try:
            futures.update({pool.submit(flight.execute, invocations[cm["label"]], out_dir, cm["label"], timeout): cm for cm in castmates})
            pending = set(futures)
            while pending:
                _, pending = wait(pending, timeout=1)
        except KeyboardInterrupt:
            aborted = True
            flight.tell("interrupted, ending the castmates")
            with flight.lock:
                flight.abort.set()
                procs = [p for p, _ in flight.active.values()]
            for proc in procs:
                kill_group(proc, signal.SIGTERM)
            try:
                wait(futures, timeout=KILL_GRACE_S)
            except KeyboardInterrupt:
                pass
            with flight.lock:
                for proc, _ in flight.active.values():
                    kill_group(proc, signal.SIGKILL)
        finally:
            stop.set()
            pool.shutdown(wait=True)
    reports = [_report(reg, cm, future, invocations[cm["label"]]["command"], open_folder) for future, cm in futures.items()]
    manifest = {"finished": datetime.now().isoformat(timespec="seconds"), "cwd": cwd if open_folder else None, "mode": "read-only", "aborted": aborted, "outDir": str(out_dir),
                "promptFile": str(out_dir/"prompt.md"), "castmates": reports}
    (out_dir/"run.json").write_text(json.dumps(manifest, indent=2)+"\n", encoding="utf-8")
    return manifest


def _report(reg, cm, future, command, open_folder):
    tool = reg["tools"][cm["tool"]]
    report = {"label": cm["label"], "castmate": cm["castmate"], "tool": cm["tool"], "model": cm.get("model"), "effort": cm.get("effort"),
              "access": (tool["closed"] if not open_folder and tool.get("closed") else tool["readOnly"])["level"], "verified": tool.get("verified", False), "command": command}
    problem = future.exception() if future.done() and not future.cancelled() else None
    if problem or not future.done() or future.cancelled():
        return dict(report, status="error" if problem else "aborted", error=str(problem) if problem else None)
    report.update(future.result())
    if report["status"] in ("error", "empty"):
        hint = setup_hint(tool, *(Path(report[k]).read_text(encoding="utf-8", errors="replace") for k in ("stderrFile", "outputFile") if report.get(k)))
        report.update({"hint": hint} if hint else {})
    return report


def listed(reg):
    return [dict(castmate=name, tool=cm["tool"], model=cm.get("model"), effort=cm.get("effort"), installed=bool(shutil.which(reg["tools"].get(cm["tool"], {}).get("binary", ""))),
                 readOnly=read_only_level(reg["tools"].get(cm["tool"], {})), verified=reg["tools"].get(cm["tool"], {}).get("verified", False), note=cm.get("note", "")) for name, cm in reg["castmates"].items()]


def sends_to(reg, castmates):
    """Where the text goes, in words."""
    return list(dict.fromkeys(reg["tools"][cm["tool"]].get("sendsTo") or f"whoever {reg['tools'][cm['tool']]['name']} talks to" for cm in castmates))


def warnings(reg, castmates, open_folder):
    out = []
    for tool in {cm["tool"]: reg["tools"][cm["tool"]] for cm in castmates}.values():
        out += [f"{tool['name']}: nobody has checked its settings with the real program yet"] if not tool.get("verified") else []
        out += [f"{tool['name']}: read-only is {read_only_level(tool)}, not enforced"] if read_only_level(tool) != "enforced" else []
        out += [f"{tool['name']}: it can still read files on this computer, although no folder was named"] if not open_folder and not tool.get("closed") else []
    return out


def probe(reg, specs):
    """Ask each one for the word OK. Returns [(label, fine, what to show)]."""
    castmates, out = label_castmates(expand(specs, reg)), []
    with tempfile.TemporaryDirectory(prefix="castmate-test-") as tmp:
        (Path(tmp)/"work").mkdir()
        for r in dispatch(reg, castmates, "Reply with exactly: OK", Path(tmp)/"out", str(Path(tmp)/"work"), 120, False)["castmates"]:
            text = Path(r["outputFile"]).read_text(encoding="utf-8") if r.get("outputFile") else ""
            fine = r["status"] == "success" and OK_RE.fullmatch(text.strip()) is not None
            err = last_lines(Path(r["stderrFile"]).read_text(encoding="utf-8")) if r.get("stderrFile") else r.get("error") or ""
            out.append((r["label"], fine, f"{r['durationS']}s" if fine else f"{r['status']} {err}"+(f"\n     hint: {r['hint']}" if r.get("hint") else "")))
    return out


def run(reg, specs, prompt, timeout=None, cwd=None, out=None, tell=None):
    """Check the folders, then dispatch. Without `cwd` the programs start in an empty folder."""
    castmates = label_castmates(expand(specs, reg))
    require(prompt.strip(), "The text to send is empty")
    where = Path(cwd).expanduser().resolve() if cwd else None
    require(not where or where.is_dir(), f"--cwd {where} is not a directory")
    if out:
        out_dir = Path(out).expanduser().resolve()
        require(not out_dir.exists() or out_dir.is_dir() and not any(out_dir.iterdir()), f"--out {out_dir} must be a new or empty directory")
        require(not where or out_dir != where and where not in out_dir.parents, "--out is inside --cwd. A read-only run must not write into the folder it looks at")
    else:
        out_dir = RUNS.resolve()/f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{slugify(prompt.strip().splitlines()[0])}-{secrets.token_hex(3)}"
    timeout = timeout or float(reg["defaults"].get("timeout", 540))
    with tempfile.TemporaryDirectory(prefix="castmate-empty-") as empty:
        return dispatch(reg, castmates, prompt, out_dir, str(where or Path(empty).resolve()), timeout, bool(where), tell)


# Into a run -----------------------------------------------------------------------------

def keep(project, run_, folder):
    """Record finished answers as model opinions and show them to the steps of a run. They never count as evidence for a claim."""
    from . import evidence, runs  # pylint: disable=import-outside-toplevel
    home, kept, skipped = Path(folder), [], {}
    try:
        manifest = json.loads((home/"run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError(f"{home} holds no run.json from `castmate run`") from None
    require(project.get(run_)["type"] == "run", f"{run_} is not a run")
    day = project.ledger.today().isoformat()
    for r in manifest.get("castmates", ()):
        label = str(r.get("label", ""))
        if r.get("status") != "success" or not re.fullmatch(r"[A-Za-z0-9._-]+", label):
            skipped[label] = r.get("status") or "unknown"
            continue
        who = " ".join(filter(None, (r.get("tool"), r.get("model"))))
        details = dict(title=f"Answer of {who}", kind="ai_generated", quality="synthetic", observed=min(day, str(manifest.get("finished", day))[:10]), ref=f"castmate {home.name}/{label}",
                       limitation="Written by a model. Not evidence, and not checked")
        try:
            result, _ = evidence.import_document(project, f"{label}.md", (home/f"{label}.md").read_bytes(), details)
            kept.append(result.record)
        except (ValueError, OSError) as error:
            skipped[label] = str(error)
    if kept:
        runs.attach(project, run_, kept)
    return dict(run=run_, kept=kept, skipped=skipped)
