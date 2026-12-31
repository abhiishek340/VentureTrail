"""Measure GitHub Actions minutes, and check workflow files for waste and risk.

The measuring half comes from makerskills:
  Repository: https://github.com/coreyhaines31/makerskills  Commit: d1ca17e61d017b2c68570e7b5261546efcda88d2
  File: skills/ci-audit/scripts/ci_audit.py
  MIT License. Copyright (c) 2026 Corey Haines. The full text is in licenses/makerskills/LICENSE.
Changed for VentureTrail: reads only, limits on runs and pages, all pages of jobs, names in cron fields, data returned
instead of printed. The check of local files is new.
"""
import collections
import datetime as dt
import json
import math
from pathlib import Path
import re
import subprocess

from . import program, yaml_lite
from ..values import require

SETUP_WORDS = ("checkout", "set up", "setup", "install", "cache", "restore", "bundle", "pnpm", "npm ci", "yarn", "dependencies")
MULTIPLIER = (("macos", 10), ("windows", 2))  # What a minute counts for in a private repository.
MONTHS = dict(zip("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(), range(1, 13)))
DAYS = dict(zip("SUN MON TUE WED THU FRI SAT".split(), range(7)))


def gh(path, raw=False):
    """One GET request through the signed-in GitHub CLI. Nothing else is ever sent."""
    call = [program("gh", "read GitHub Actions runs"), "api", "--method", "GET", path]+(["-H", "Accept: application/vnd.github.raw"] if raw else [])
    try:
        out = subprocess.run(call, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=60, check=False)
    except subprocess.TimeoutExpired:
        raise ValueError("GitHub did not answer within a minute. Try again later") from None
    require(out.returncode == 0, f"GitHub did not give {path.split('?')[0]}: {out.stderr.strip()[:200]}")
    return out.stdout if raw else json.loads(out.stdout or "{}")


def name_ok(repo):
    require(re.fullmatch(r"[\w.-]+/[\w.-]+", repo or "") and ".." not in repo, "Name the repository as owner/name")
    return repo


def ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def since(days, today=None):
    return ((today or dt.datetime.now(dt.timezone.utc).date())-dt.timedelta(days=days)).isoformat()


def runs_since(repo, days, cap, get=gh):
    """The newest runs, at most `cap`, and how many there are in all."""
    runs, page, total = [], 1, 0
    while len(runs) < cap:
        answer = get(f"repos/{repo}/actions/runs?per_page={min(100, cap)}&page={page}&created=%3E%3D{since(days)}")
        batch, total = answer.get("workflow_runs", []), answer.get("total_count", 0)
        runs += batch
        if len(batch) < min(100, cap):
            break
        page += 1
    return runs[:cap], max(total, len(runs[:cap]))


def finished_jobs(repo, run_id, get=gh):
    page = 1
    while True:
        jobs = get(f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=100&page={page}").get("jobs", [])
        for j in jobs:
            if j.get("conclusion") == "skipped" or not j.get("started_at") or not j.get("completed_at"):
                continue
            secs = (ts(j["completed_at"])-ts(j["started_at"])).total_seconds()
            if secs > 0:
                yield j, secs
        if len(jobs) < 100 or page == 10:
            return
        page += 1


def multiplier(labels):
    joined = ",".join(labels or []).lower()
    if "self-hosted" in joined:
        return 0  # Your own machines use none of GitHub's minutes.
    return next((m for word, m in MULTIPLIER if word in joined), 1)


def audit(repo, days=30, cap=30, get=gh):
    """Minutes by workflow and by job over the newest `cap` runs."""
    name_ok(repo)
    require(1 <= days <= 365 and 1 <= cap <= 500, "Use 1 to 365 days and 1 to 500 runs")
    runs, total = runs_since(repo, days, cap, get)
    flows, jobs = collections.Counter(), {}
    used = billed = mac = 0
    for r in runs:
        for j, secs in finished_jobs(repo, r["id"], get):
            many, setup = multiplier(j.get("labels")), 0.0
            for st in j.get("steps") or []:
                if st.get("started_at") and st.get("completed_at") and any(w in st["name"].lower() for w in SETUP_WORDS):
                    setup += (ts(st["completed_at"])-ts(st["started_at"])).total_seconds()
            cost = math.ceil(secs/60)*many
            row = jobs.setdefault(f"{r['name']} / {j['name']}", dict(jobs=0, queue=0.0, setup=0.0, work=0.0, billed=0, failed=0, runners=set()))
            row["jobs"] += 1
            row["queue"] += max(0.0, (ts(j["started_at"])-ts(j.get("created_at") or j["started_at"])).total_seconds())
            row["setup"] += setup
            row["work"] += secs-setup
            row["billed"] += cost
            row["failed"] += j.get("conclusion") == "failure"
            row["runners"].update(j.get("labels") or [])
            flows[r["name"]] += cost
            billed += cost
            used += secs/60*many
            mac += cost if many == 10 else 0
    rows = [dict(r, name=k, runners=sorted(r["runners"]), **{x: round(r[x]/r["jobs"]) for x in ("queue", "setup", "work")}) for k, r in jobs.items()]
    return dict(repository=repo, days=days, runs_read=len(runs), runs_in_period=total, minutes=billed, lost_to_rounding=round(billed-used), macos_minutes=mac,
                workflows=[dict(name=n, minutes=m) for n, m in flows.most_common()], jobs=sorted(rows, key=lambda r: -r["billed"]))


def steps(repo, run_id, get=gh):
    """Seconds of every step of one run."""
    name_ok(repo)
    require(str(run_id).isdigit(), "The run is a number, as in the address of the run page")
    out = []
    for j in get(f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=100").get("jobs", []):
        out.append(dict(job=j["name"], result=j.get("conclusion"), steps=[
            dict(name=st["name"], seconds=round((ts(st["completed_at"])-ts(st["started_at"])).total_seconds()))
            for st in j.get("steps") or [] if st.get("started_at") and st.get("completed_at")]))
    return out


def inventory(owner, days=60, cap=30, get=gh):
    """Which repositories of an owner have runs. Reads at most `cap` recently changed ones."""
    require(re.fullmatch(r"[\w-]+", owner or ""), "Name a GitHub user or organisation")
    cutoff, rows = since(days), []
    for r in get(f"users/{owner}/repos?per_page={min(cap, 100)}&sort=pushed"):
        if (r.get("pushed_at") or "")[:10] >= cutoff:
            n = get(f"repos/{r['full_name']}/actions/runs?per_page=1&created=%3E%3D{cutoff}").get("total_count", 0)
            if n:
                rows.append(dict(repository=r["full_name"], runs=n, private=bool(r.get("private"))))
    return sorted(rows, key=lambda r: -r["runs"])


def cron_field(spec, lo, hi, names=None):
    """The values one cron field stands for."""
    values = set()
    for part in str(spec).upper().split(","):
        part, _, step = part.partition("/")
        ends = [str((names or {}).get(x, x)) for x in ([str(lo), str(hi)] if part == "*" else part.split("-"))]
        require(all(x.isdigit() for x in ends) and len(ends) < 3 and (step.isdigit() and int(step) or not step), f"{spec!r} is not a cron field")
        start, end = int(ends[0]), int(ends[-1])
        if step and len(ends) == 1:
            end = hi
        require(lo <= start <= end <= hi, f"{spec!r} is not a cron field")
        values.update(range(start, end+1, int(step or 1)))
    return values


def fires(expr):
    """Every minute of one year at which a five-field cron line fires, as day number and minute of the day."""
    parts = expr.split()
    require(len(parts) == 5, f"{expr!r} is not a cron line of five parts")
    minute, hour, dom, month, dow = parts
    times = sorted(h*60+m for h in cron_field(hour, 0, 23) for m in cron_field(minute, 0, 59))
    doms, months = cron_field(dom, 1, 31), cron_field(month, 1, 12, MONTHS)
    dows = {d % 7 for d in cron_field(dow, 0, 6 if dow.startswith("*") else 7, DAYS)}  # 7 and 0 are both Sunday.
    first = dt.date(2025, 1, 1)
    either = not dom.startswith("*") and not dow.startswith("*")  # Cron takes a day that fits one of the two when both are set.
    days = [n for n in range(365) for at in [first+dt.timedelta(days=n)] for a, b in [(at.day in doms, at.isoweekday() % 7 in dows)] if at.month in months and ((a or b) if either else (a and b))]
    return days, times


def runs_per_month(expr):
    """How often a cron line fires in an average month."""
    days, times = fires(expr)
    return len(days)*len(times)/12


def smallest_gap(expr):
    """The shortest time between two starts, in minutes. None if it starts once a year or less."""
    days, times = fires(expr)
    inside = [b-a for a, b in zip(times, times[1:])] if days else []
    across = [(b-a)*1440-times[-1]+times[0] for a, b in zip(days, days[1:])]
    return min(inside+across, default=None)


# Checking the files -----------------------------------------------------------

LOOK = {"high": 0, "medium": 1, "low": 2}
INSTALLS = (("npm ci", "npm"), ("npm install", "npm"), ("yarn install", "yarn"), ("pnpm install", "pnpm"), ("pip install", "pip"), ("poetry install", "poetry"), ("bundle install", "bundler"))


def events(flow):
    on = flow.get("on")
    return {on: None} if isinstance(on, str) else {k: None for k in on} if isinstance(on, list) else on or {}


def listed(x):
    return [] if x is None else x if isinstance(x, list) else [x]


def size(matrix):
    """How many jobs a matrix makes, or None when it is worked out while running."""
    if not isinstance(matrix, dict):
        return None
    n, axes = 1, [v for k, v in matrix.items() if k not in ("include", "exclude")]
    if any(not isinstance(v, list) for v in axes):
        return None
    for v in axes:
        n *= len(v)
    return max(1, n-len(listed(matrix.get("exclude")))) if axes else len(listed(matrix.get("include"))) or 1


def check_text(text, name="workflow.yml"):
    """Findings for one workflow file. Each says what is wrong, why it matters and what to write instead."""
    out = []

    def say(level, rule, where, what, fix):
        out.append(dict(file=name, level=level, rule=rule, where=where, what=what, fix=fix))

    try:
        flow = yaml_lite.read(text)
        require(isinstance(flow, dict) and isinstance(flow.get("jobs"), dict), "There is no list of jobs")
    except (ValueError, AttributeError, TypeError) as error:
        say("medium", "not-read", "file", f"This file could not be read, so nothing in it was checked: {error}", "Look at it by hand")
        return out
    on, jobs = events(flow), {k: v for k, v in flow["jobs"].items() if isinstance(v, dict)}
    push = on.get("push") or {}
    asked = any(e in on and "synchronize" in ((on[e] or {}).get("types") or ["synchronize"]) for e in ("pull_request", "pull_request_target"))  # Starts again on each new commit.
    group = flow.get("concurrency") or (jobs and all(j.get("concurrency") for j in jobs.values()))
    if asked and not group:
        say("high", "no-cancel", "file", "A new commit on a pull request does not stop the run for the old one, so both are paid for",
            "concurrency:\n  group: ${{ github.workflow }}-${{ github.ref }}\n  cancel-in-progress: ${{ github.event_name == 'pull_request' }}")
    elif asked and isinstance(flow.get("concurrency"), dict) and not flow["concurrency"].get("cancel-in-progress"):
        say("medium", "no-cancel", "concurrency", "Old runs wait instead of stopping", "cancel-in-progress: ${{ github.event_name == 'pull_request' }}")
    if "push" in on and "pull_request" in on and asked and not any(push.get(k) for k in ("branches", "branches-ignore", "tags")):
        say("high", "runs-twice", "on", "Each commit on a pull request from this repository runs twice: once for push, once for pull_request", "on:\n  push:\n    branches: [main]\n  pull_request:")
    if ("push" in on or "pull_request" in on) and not any((on.get(e) or {}).get(k) for e in ("push", "pull_request") for k in ("paths", "paths-ignore")) and len(jobs) > 1:
        say("low", "docs-run-all", "on", "A change to text files only starts every job",
            "paths-ignore: ['**.md', 'docs/**']\nNot if a branch rule requires this check: a skipped required check stays pending for ever")
    crons = [e.get("cron") for e in listed(on.get("schedule")) if isinstance(e, dict) and e.get("cron")]
    seen = collections.Counter()
    for cron in crons:
        try:
            often = runs_per_month(str(cron))
        except ValueError as error:
            say("medium", "bad-schedule", "on.schedule", str(error), "Write five fields: minute hour day month weekday")
            continue
        seen.update((h, m) for m in cron_field(cron.split()[0], 0, 59) for h in cron_field(cron.split()[1], 0, 23))
        if often >= 300:
            say("high" if often >= 700 else "medium", "busy-schedule", "on.schedule", f"{cron!r} runs about {often:.0f} times a month. Every job counts at least one minute each time, so that is {often*len(jobs):.0f} minutes or more",
                "Run it less often, or join small scheduled jobs into one")
        if cron.split()[0] == "0":
            say("low", "on-the-hour", "on.schedule", f"{cron!r} starts on the full hour, when GitHub is busiest and runs start late or are dropped", "Use another minute, such as 17")
    if any(n > 1 for n in seen.values()):
        say("medium", "same-time", "on.schedule", "Two schedules start at the same time, so the work is done twice", "Give them different times, or keep one")
    allowed = [("file", flow.get("permissions"))]+[(f"jobs.{k}", j.get("permissions")) for k, j in jobs.items()]
    if flow.get("permissions") is None and any(j.get("permissions") is None for j in jobs.values()):
        say("medium", "permissions-unset", "file", "The token of this workflow has whatever rights the repository gives by default, which may include writing", "permissions:\n  contents: read")
    for where, rights in allowed:
        if rights == "write-all":
            say("high", "permissions-broad", where, "The token may change everything in the repository", "permissions:\n  contents: read\nand add only the right a job needs")
    if isinstance(flow.get("permissions"), dict) and [r for r, v in flow["permissions"].items() if v == "write"] and len(jobs) > 1:
        say("medium", "permissions-broad", "permissions", f"Every job may write ({', '.join(r for r, v in flow['permissions'].items() if v == 'write')})", "Move the write permission into the one job that needs it")
    for key, job in jobs.items():
        where, runner = f"jobs.{key}", " ".join(str(x) for x in listed(job.get("runs-on")))
        todo = [s for s in listed(job.get("steps")) if isinstance(s, dict)]
        matrix = (job.get("strategy") or {}).get("matrix") if isinstance(job.get("strategy"), dict) else None
        systems = runner+" "+json.dumps(matrix or "") if "matrix" in runner else runner
        if "macos" in systems.lower() and "self-hosted" not in systems.lower():
            first = next((k for k, j in jobs.items() if "ubuntu" in str(j.get("runs-on"))), None)
            if not job.get("needs") and not job.get("if"):
                say("high", "macos-first", where, "macOS minutes count ten times in a private repository, and this job starts even when the cheap checks fail",
                    f"needs: [{first}]" if first else "Keep the Linux part in this job, and give macOS its own job with `needs:` on it. Nothing to do if the repository is public")
        if job.get("runs-on") and not job.get("timeout-minutes"):
            say("medium", "no-timeout", where, "A job that hangs runs for up to six hours", "timeout-minutes: 15")
        jobs_made = size(matrix) if matrix else 1
        if jobs_made and jobs_made > 12:
            say("medium", "big-matrix", where, f"The matrix makes {jobs_made} jobs each time, and each is rounded up to a full minute", "Run the full matrix on main or once a day, and the ends of it on pull requests")
        rights = job.get("permissions") if job.get("permissions") is not None else flow.get("permissions")
        uses = [str(s.get("uses")) for s in todo if s.get("uses")]
        if isinstance(rights, dict) and rights.get("contents") not in ("read", "write") and any(u.startswith("actions/checkout@") for u in uses):
            say("high", "checkout-blocked", where, "Permissions are listed without `contents`, so checkout has no right to read a private repository", "Add contents: read to the list")
        for u in uses+([str(job["uses"])] if job.get("uses") else []):
            own = u.startswith(("./", "docker://"))
            if not own and not re.search(r"@[0-9a-f]{40}$", u):
                trusted = u.startswith(("actions/", "github/"))
                say("low" if trusted else "medium", "not-pinned", where, f"{u} can change under you: {'a tag' if '@' in u else 'no version'} is not fixed to one commit", f"uses: {u.split('@')[0]}@<40-character commit>  # {u.partition('@')[2] or 'version'}")
        commands = " \n".join(str(s.get("run")) for s in todo if s.get("run"))
        cached = any("actions/cache" in u for u in uses) or any(isinstance(s.get("with"), dict) and (s["with"].get("cache") or s["with"].get("enable-cache") or s["with"].get("bundler-cache")) for s in todo)
        tool = next((t for words, t in INSTALLS if words in commands), None)
        if tool and not cached:
            say("medium", "no-cache", where, f"Packages are fetched again on every run ({tool})", {"npm": "with:\n  cache: npm   # on actions/setup-node", "yarn": "with:\n  cache: yarn   # on actions/setup-node", "pnpm": "with:\n  cache: pnpm   # on actions/setup-node",
                "pip": "with:\n  cache: pip   # on actions/setup-python", "poetry": "with:\n  cache: poetry   # on actions/setup-python", "bundler": "with:\n  bundler-cache: true   # on ruby/setup-ruby"}[tool])
        if "npm install" in commands and "npm ci" not in commands and not re.search(r"npm install\s+(?:-g|--global|\S*[a-z@])", commands):
            say("low", "npm-install", where, "`npm install` may change the lock file", "run: npm ci")
        if "pull_request_target" in on and any(isinstance(s.get("with"), dict) and "head" in str(s["with"].get("ref")) for s in todo):
            say("high", "runs-strangers-code", where, "pull_request_target gives secrets to a run that checks out code from a stranger's pull request", "Use pull_request, or do not check out the pull request's code")
        for s in todo:
            if re.search(r"\$\{\{\s*github\.(?:event\.(?:issue|pull_request|comment|review|discussion|head_commit)\.(?:title|body|message|head\.ref|head\.label)|head_ref)", str(s.get("run") or "")):
                say("high", "text-becomes-code", where, "Text written by a stranger is put straight into a command", "env:\n  TITLE: ${{ github.event.pull_request.title }}\nrun: echo \"$TITLE\"")
    joined = {}
    for f in out:  # The same fault in several jobs is one finding.
        known = joined.setdefault((f["rule"], f["what"], f["fix"]), f)
        if known is not f and f["where"] not in known["where"].split(", "):
            known["where"] += ", "+f["where"]
    return list(joined.values())


def check(folder):
    """Check every workflow file of a local repository."""
    home = Path(folder)/".github"/"workflows"
    require(home.is_dir(), f"There is no .github/workflows folder in {folder}")
    files = sorted(p for p in home.iterdir() if p.suffix in (".yml", ".yaml") and p.is_file())
    require(files, f"There are no workflow files in {home}")
    found, crons = [], []
    for p in files:
        require(p.stat().st_size < 1_000_000, f"{p.name} is too large to be a workflow file")
        text = p.read_text(encoding="utf-8", errors="replace")
        found += check_text(text, p.name)
        for line in re.findall(r"^\s*-?\s*cron:\s*['\"]([^'\"]+)['\"]", text, re.M):
            try:
                crons.append(dict(file=p.name, cron=line, runs_per_month=round(runs_per_month(line))))
            except ValueError:
                pass
    return dict(files=[p.name for p in files], findings=sorted(found, key=lambda f: (LOOK[f["level"]], f["file"], f["rule"])), schedules=crons)
