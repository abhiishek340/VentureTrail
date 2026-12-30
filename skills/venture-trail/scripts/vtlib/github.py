"""Read issues and pull requests from GitHub. Only GET requests exist here, so nothing on GitHub can change."""
import csv
import io
import json
import os
import re
import urllib.error
import urllib.request

from . import evidence
from .values import require

API = "https://api.github.com"
COLUMNS = ("number", "kind", "title", "state", "labels", "opened", "closed", "comments")
PAGES = 10


def fetch(url, opener=None):
    """One page and the address of the next one."""
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2026-03-10", "User-Agent": "venturetrail"}
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with (opener or urllib.request.build_opener(_Stay)).open(urllib.request.Request(url, headers=headers), timeout=30) as answer:
            found = re.search(r'<([^>]+)>;\s*rel="next"', answer.headers.get("Link") or "")
            return json.loads(answer.read(20_000_000)), found[1] if found else None
    except urllib.error.HTTPError as error:
        left = error.headers.get("x-ratelimit-remaining") if error.headers else None
        why = {401: "The GITHUB_TOKEN is not accepted", 404: "There is no such repository, or it is private and GITHUB_TOKEN is not set or may not read it"}.get(error.code)
        raise ValueError("GitHub's hourly limit is used up. Set GITHUB_TOKEN or try later" if left == "0" else why or f"GitHub answered {error.code}") from None
    except (OSError, ValueError) as error:
        raise ValueError(f"GitHub could not be reached: {error}") from None


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, newurl) if newurl.startswith(API+"/") else None  # The token stays with GitHub.


def issues(repository, state="all", opener=None):
    """Issues and pull requests as CSV text, newest number last, and whether the list is complete. No names of people are kept."""
    require(re.fullmatch(r"[\w.-]+/[\w.-]+", repository or "") and ".." not in repository, "Name the repository as owner/name")
    url, rows, pages = f"{API}/repos/{repository}/issues?state={state}&per_page=100", {}, 0
    while url and pages < PAGES:
        require(url.startswith(API+"/"), "GitHub pointed to another address")
        page, url = fetch(url, opener)
        require(isinstance(page, list), "GitHub sent something unexpected")
        pages += 1
        for i in page:
            rows[i["number"]] = [i["number"], "pull request" if "pull_request" in i else "issue", " ".join(i["title"].split()), i["state"],
                                 "; ".join(l["name"] if isinstance(l, dict) else l for l in i.get("labels", ())), i["created_at"][:10], (i.get("closed_at") or "")[:10], i.get("comments", 0)]
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows(rows[n] for n in sorted(rows))
    return out.getvalue(), not url


def sync(project, repository, preview=False, opener=None):
    """Bring the list into the project. The second time it becomes a new revision of the same record. Returns (record, change or None, complete)."""
    text, complete = issues(repository, opener=opener)
    raw, address, day = text.encode(), f"https://github.com/{repository}/issues", project.ledger.today().isoformat()
    require(text.count("\n") > 1, f"{repository} has no issues or pull requests")
    limit = None if complete else f"Only the newest {PAGES*100} were read"
    known = next((k for k, r in project.rows().items() if r["type"] == "dataset" and r["op"] != "retract" and r["data"]["ref"].casefold() == address.casefold()), None)
    if known:
        if project.get(known)["data"]["sha256"] == evidence.decode(raw, repository)[1]:
            return known, None, complete
        parsed = evidence.parse_csv(evidence.guard(text, repository), "number")
        evidence.carry_exclusions(project.get(known)["data"]["rows"], parsed["rows"], "number", "excluded")
        return known, project.update(known, dict(parsed, sha256=evidence.decode(raw, repository)[1], observed=day, limitation=limit), f"Read {repository} again", preview=preview), complete
    details = dict(title=f"Issues and pull requests of {repository}", ref=address, observed=day, quality="firsthand",
                   limitation=limit)
    result, _ = evidence.import_csv(project, "issues.csv", raw, details, key="number", preview=preview)
    return result.record, result, complete
