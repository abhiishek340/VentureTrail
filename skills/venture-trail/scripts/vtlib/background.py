"""Let a run go on after the terminal closes, one worker for each run, and stop it safely.

Every worker, in a terminal or in the background, holds a file lock for as long as it lives. The system drops the lock
when the process ends for any reason, so a dead worker never blocks a run and two live ones never share it. Beside the
lock stand who holds it, a sign of life, the log and the model programs that are running. A process is ended only if its
start time, not just its number, is the one that was written down.
"""
import contextlib
import datetime as dt
import json
import os
import re
import secrets
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

from .values import require

BEAT = 2        # Seconds between signs of life.
SILENT = 30     # Without one for this long, `run watch` says so.
GRACE = 20      # Seconds a worker gets to end by itself after `run cancel`.
NOT_HERE = "Runs in the background need macOS or Linux. On Windows, keep the terminal open and use `run auto` without --background"


def folder(project, run):
    """Where the files of one run's worker are, or None when the project is not in a file."""
    where = project.ledger.path
    chosen = project.ledger.project()
    if where == ":memory:" or not chosen or not re.fullmatch(r"RUN-\d+", run):
        return None
    path = Path(where).resolve()
    return path.parent/f"{path.name}.work"/f"{chosen['slug']}-{run}"


def identity(pid):
    """When a process started, as the system tells it. Another process that got the same number later differs."""
    try:
        if sys.platform.startswith("linux"):
            boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
            return boot+" "+Path(f"/proc/{int(pid)}/stat").read_text(encoding="utf-8", errors="replace").rsplit(")", 1)[1].split()[19]
        shown = subprocess.run(["ps", "-o", "lstart=", "-p", str(int(pid))], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10, check=False,
                               env=dict(os.environ, LC_ALL="C", TZ="UTC"))
        return " ".join(shown.stdout.decode("ascii", "replace").split()) or None
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def command_of(pid):
    try:
        return subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(int(pid))], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10, check=False).stdout.decode("utf-8", "replace")
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""


def _read(path):
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path, data):
    """Replace a small file in one move, so a reader never sees half of it."""
    part = path.with_name(f"{path.name}.{os.getpid()}-{threading.get_ident()}.part")
    part.write_text(json.dumps(data), encoding="utf-8")
    os.replace(part, path)


# Holding a run ------------------------------------------------------------------------

class Halt(threading.Event):
    """The stop signal for model calls. It also writes down which programs are running, so none is lost sight of."""

    def __init__(self, held=None):
        super().__init__()
        self.held, self.guard, self.running = held, threading.Lock(), {}

    def child(self, pid, running):
        if not self.held or not self.held.home:
            return
        with self.guard:
            if running:
                self.running[str(pid)] = identity(pid)
            else:
                self.running.pop(str(pid), None)
            _write(self.held.home/"programs.json", self.running)


class Held:
    """A run that this process works on. Without a file or a lock, as on Windows, nothing is checked."""

    def __init__(self, home=None, token=None):
        self.home, self.token = home, token

    def cancelled(self):
        return bool(self.home) and _read(self.home/"cancel.json").get("token") == self.token


@contextlib.contextmanager
def hold(project, run, kind="terminal", token=None):
    """Work on a run as the only one. Takes over from a worker that died, after ending what it left running."""
    home = folder(project, run)
    if not home or not fcntl:
        yield Held()
        return
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = _lock(home)
    if lock is None:
        by = _read(home/"holder.json")
        raise ValueError(f"Another program is already working on {run} (process {by.get('pid', 'unknown')}, since {str(by.get('begun', ''))[:16]}). See it with: run watch {run}. End it with: run cancel {run}")
    quit_, held = threading.Event(), Held(home, token or secrets.token_hex(8))
    try:
        before = _read(home/"holder.json")
        end_programs(home)
        if before and not before.get("ended"):
            free_steps(project, run, before)
        me = dict(pid=os.getpid(), started=identity(os.getpid()), token=held.token, kind=kind, begun=project.ledger.clock().isoformat(), ended=None)
        _write(home/"holder.json", me)
        beat = threading.Thread(target=_beat, args=(home, quit_), daemon=True)
        beat.start()
        try:
            yield held
        finally:
            quit_.set()
            beat.join()  # So that nothing is written here after the lock is gone.
            _write(home/"holder.json", dict(me, ended=project.ledger.clock().isoformat()))
    finally:
        os.close(lock)  # Lets go of the lock.


def _lock(home, tries=20):
    handle = os.open(str(home/"lock"), os.O_RDWR | os.O_CREAT, 0o600)
    for _ in range(tries):  # `watch` holds it for an instant to see whether someone else does.
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return handle
        except OSError:
            time.sleep(.05)
    os.close(handle)
    return None


def _beat(home, quit_):
    while True:
        with contextlib.suppress(OSError):
            _write(home/"alive.json", dict(at=time.time(), pid=os.getpid()))
        if quit_.wait(BEAT):
            return


def held_by_someone(home):
    if not (home/"lock").exists():
        return False
    lock = _lock(home, 1)
    if lock is None:
        return True
    os.close(lock)
    return False


def free_steps(project, run, before):
    """Give back the steps that a dead worker had sent to a model. Call only while holding the run."""
    from . import runs  # pylint: disable=import-outside-toplevel
    since, freed = dt.datetime.fromisoformat(before["begun"]), []
    if runs.halted(project.rows(), run):
        return freed
    for key, row in runs.steps_of(project.rows(), run).items():
        d = row["data"]
        if d["phase"] == "started" and (d.get("usage") or {}).get("model") and dt.datetime.fromisoformat(row["recorded"]) >= since:
            runs.release(project, run, key, "The program ended before an answer came back", d["by"])
            freed.append(key)
    return freed


# Ending processes ---------------------------------------------------------------------

def _end_group(pid, started):
    """End a process group if its leader is still the process that was written down. Returns whether it was."""
    try:
        if not started or identity(pid) != started or os.getpgid(pid) != pid or pid == os.getpgid(0):
            return False
    except ProcessLookupError:
        return False
    for sign in (signal.SIGTERM, signal.SIGKILL):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(pid, sign)
        end = time.monotonic()+3
        while time.monotonic() < end and identity(pid) == started and sign == signal.SIGTERM:
            time.sleep(.1)
    return True


def end_programs(home):
    """End model programs that a dead worker left behind."""
    ended = []
    for pid, started in _read(home/"programs.json").items():
        with contextlib.suppress(OSError, ValueError):
            ended += [int(pid)] if _end_group(int(pid), started) else []
    with contextlib.suppress(FileNotFoundError):
        (home/"programs.json").unlink()
    return ended


# Commands -------------------------------------------------------------------------------

def start(project, run, options):
    """Start a worker of its own session for `auto_run.drive`. Returns once it holds the run."""
    require(fcntl and os.name == "posix", NOT_HERE)
    home = folder(project, run)
    require(home, "A run in the background needs a project that is saved in a file")
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    require(not held_by_someone(home), f"Another program is already working on {run}. See it with: run watch {run}")
    token, log = secrets.token_hex(8), home/"log.txt"
    _write(home/f"job-{token}.json", dict(options, token=token, db=str(Path(project.ledger.path).resolve()), project=project.ledger.project()["slug"], base=str(Path(project.base or ".").resolve()), run=run))
    # The first entry of the import path is replaced, so that no file in the project's folder is run by accident.
    code = "import sys; sys.path[0] = sys.argv[1]; from vtlib import background; sys.exit(background.work(sys.argv[2], sys.argv[3]))"
    handle = os.open(str(log), os.O_WRONLY | os.O_CREAT | (os.O_TRUNC if log.exists() and log.stat().st_size > 1_000_000 else os.O_APPEND), 0o600)
    try:
        child = subprocess.Popen([sys.executable, "-c", code, str(Path(__file__).resolve().parents[1]), str(home), token], stdin=subprocess.DEVNULL, stdout=handle, stderr=handle,
                                 cwd=str(Path(project.base or ".").resolve()), start_new_session=True)
    finally:
        os.close(handle)
    threading.Thread(target=child.wait, daemon=True).start()  # So that no dead entry stays behind while this program lives on.
    end = time.monotonic()+20
    while time.monotonic() < end:
        if _read(home/"holder.json").get("token") == token:
            return dict(run=run, pid=child.pid, log=str(log))
        if child.poll() is not None:
            break
        time.sleep(.05)
    raise ValueError(f"The worker did not start. Its last words: {' '.join(tail(log)[-3:]) or 'none'}")


def work(home, token):
    """The worker itself. Ends in good order on SIGTERM and when `run cancel` asks for it."""
    from . import auto_run  # pylint: disable=import-outside-toplevel
    from .engine import Project  # pylint: disable=import-outside-toplevel
    from .store import Ledger  # pylint: disable=import-outside-toplevel
    paper = Path(home)/f"job-{token}.json"
    job, stop = _read(paper), threading.Event()
    require(job.get("token") == token, "This is not the job that was started")
    paper.unlink()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGHUP, signal.SIG_IGN)

    def tell(text):
        print(f"{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  {text}", flush=True)
    tell(f"started, process {os.getpid()}")
    with contextlib.closing(Ledger(job["db"], job["project"])) as ledger:
        try:
            found = auto_run.drive(Project(ledger, base=Path(job["base"])), job["run"], job["runner"], job.get("model"), job.get("timeout") or 300, tell=tell, reviewer=job.get("reviewer"),
                                   per_step=job.get("per_step"), fallback=job.get("fallback") or (), planner=job.get("planner"), stop=stop, held=dict(kind="background", token=token))
        except Exception as error:  # pylint: disable=broad-except
            tell(f"ended by a problem: {type(error).__name__}: {error}")
            return 1
    tell(f"ended: {found['why']}")
    return 0


def tail(log, start_at=0):
    try:
        with open(log, "rb") as f:
            f.seek(start_at)
            return f.read(1_000_000).decode("utf-8", "replace").splitlines()
    except OSError:
        return []


def look(project, run):
    """Whether someone works on a run, since when, and the last sign of life."""
    home = folder(project, run)
    if not home or not fcntl or not home.exists():
        return dict(run=run, working=False, known=False, kind=None, pid=None, begun=None, ended=None, quiet=None, crashed=False, log=None, lines=[])
    by, alive, working = _read(home/"holder.json"), _read(home/"alive.json"), held_by_someone(home)
    quiet = round(max(0, time.time()-alive["at"]), 1) if working and "at" in alive else None
    return dict(run=run, working=working, known=bool(by), kind=by.get("kind"), pid=by.get("pid") if working else None, begun=by.get("begun"), ended=by.get("ended"), quiet=quiet,
                crashed=bool(by) and not working and not by.get("ended"), log=str(home/"log.txt"), lines=tail(home/"log.txt")[-20:])


def cancel(project, run):
    """End the work on a run. The run itself can go on later. Returns what was done, in words."""
    require(fcntl, "On Windows, press Ctrl+C in the window that runs it, or use: run stop")
    home = folder(project, run)
    require(home and (home/"holder.json").exists(), f"Nothing has worked on {run} from this computer. To end the run for good: run stop {run}")
    was_working = held_by_someone(home)
    by, said = _read(home/"holder.json"), "It ended in good order"
    if was_working:
        _write(home/"cancel.json", dict(token=by.get("token")))
        end = time.monotonic()+GRACE
        while held_by_someone(home) and time.monotonic() < end:
            time.sleep(.2)
        if held_by_someone(home):
            require(by.get("kind") == "background", f"Process {by.get('pid')} did not react. It is not a background worker, so it was left alone. End it yourself where it runs")
            require(by.get("token") and by["token"] in command_of(by["pid"]) and _end_group(int(by["pid"]), by.get("started")),
                    f"Process {by.get('pid')} did not react and does not look like the worker that was started, so it was left alone")
            said = "It did not react, so it was ended by force"
    left_behind = _read(home/"programs.json")
    before = {k: r["data"]["phase"] for k, r in _steps(project, run).items()}
    with hold(project, run, "cancel"):  # Taking the run over ends leftover programs and frees its steps.
        pass
    freed = [k for k, r in _steps(project, run).items() if before.get(k) == "started" and r["data"]["phase"] == "failed"]
    if not was_working:
        said = "Nobody was working on it any more" if not left_behind and not freed else "The worker had died. What it left behind was cleaned up"
    return dict(run=run, was_working=was_working, said=said, freed=freed)


def _steps(project, run):
    from . import runs  # pylint: disable=import-outside-toplevel
    return runs.steps_of(project.rows(), run)
