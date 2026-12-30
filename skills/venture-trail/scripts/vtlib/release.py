"""Is a release supported by evidence? Lists what is missing. Nothing is published."""
import datetime as dt

from .views import live

MAX_AGE_DAYS = 7
SERIOUS = 12  # likelihood × severity, each from 1 to 5


def readiness(rows, states, day):
    checks = []

    def check(name, ok, detail, records=()):
        checks.append(dict(check=name, ok=bool(ok), detail=detail, records=list(records)))

    def ok(key):
        return key in rows and rows[key]["op"] != "retract" and states[key]["state"] == "current"

    def why(key):
        if key not in rows:
            return f"No {key} has been recorded"
        return "; ".join(r["text"] for r in states[key]["reasons"]) or "Current"
    check("The decision still stands", ok("decide") and rows["decide"]["data"]["verdict"] == "go",
          why("decide") if not ok("decide") else f"Decision: {rows['decide']['data']['verdict']}", ["decide"])
    check("The launch draft is current", ok("launch"), why("launch"), ["launch"])
    revision = rows["launch"]["data"]["revision"] if "launch" in rows else None
    proof = [k for k, r in live(rows, "receipt").items() if r["data"]["revision"] == revision]
    linked = sorted({i["from"] for i in rows.get("verify", {}).get("inputs", ()) if i["from"] in proof})
    if not ok("verify"):
        check("Verification is current", False, why("verify"), ["verify"])
    elif not linked:
        check("Verification rests on a test report", False,
              "Counts were typed in. Import the test report and link it to the verification.", ["verify"])
    else:
        receipt = rows[linked[-1]]["data"]
        check("Tests passed for this revision", receipt["failed"] == receipt["skipped"] == 0,
              f"{receipt['passed']} passed, {receipt['failed']} failed, {receipt['skipped']} skipped for {revision}", linked)
        ran = receipt.get("ran_at")
        age = (day-dt.date.fromisoformat(ran[:10])).days if ran else None
        check("The test report is recent", age is not None and age <= MAX_AGE_DAYS,
              "The report has no time in it" if age is None else f"Tests ran {age} day{'' if age == 1 else 's'} ago (limit {MAX_AGE_DAYS})", linked)
    reviews = {k: r["data"] for k, r in live(rows, "approval").items() if r["data"]["target"] == "launch"}
    valid = [k for k in reviews if states[k]["state"] == "current"]
    refused = [k for k in valid if reviews[k]["verdict"] == "rejected"]
    owner = rows["launch"]["data"]["owner"].strip().casefold() if "launch" in rows else ""
    independent = [k for k in valid if reviews[k]["reviewer"].strip().casefold() != owner]
    check("Someone other than the owner approved this draft", independent and not refused,
          f"Rejected in {', '.join(refused)}" if refused else f"Approved by {reviews[independent[-1]]['reviewer']}" if independent
          else "Only the owner reviewed it" if valid else "Earlier reviews were for a different version" if reviews
          else "Nobody has reviewed it", refused or independent or list(reviews))
    risks = [k for k, r in live(rows, "risk").items() if r["data"]["status"] == "open"
             and r["data"]["likelihood"]*r["data"]["severity"] >= SERIOUS]
    check("No serious risk is open", not risks, "; ".join(rows[k]["data"]["title"] for k in risks) or "None recorded as open",
          risks)
    tasks = [k for k, r in live(rows, "task").items() if r["data"]["status"] in ("open", "doing") and r["data"]["priority"] >= 4]
    check("High-priority work is finished", not tasks, "; ".join(rows[k]["data"]["title"] for k in tasks) or "Nothing open",
          tasks)
    check("The cash scenario is current", ok("finance"), why("finance"), ["finance"])
    return dict(ready=all(c["ok"] for c in checks), checks=checks,
                note="Ready means these checks pass. It does not publish anything or prove the product will succeed.")
