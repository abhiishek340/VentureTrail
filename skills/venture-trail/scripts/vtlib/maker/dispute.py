"""Put together the evidence for a disputed payment from files on this computer. It never submits anything.

The areas to look at, the columns of the activity log and the rules (keep views, completions and downloads apart, never choose
between two refund periods) come from makerskills:
  Repository: https://github.com/coreyhaines31/makerskills  Commit: d1ca17e61d017b2c68570e7b5261546efcda88d2
  Files: skills/dispute-evidence/SKILL.md, skills/dispute-evidence/references/checklist.md
  MIT License. Copyright (c) 2026 Corey Haines. The full text is in licenses/makerskills/LICENSE.
Changed for VentureTrail: that skill prepares an app to keep evidence; this puts a packet together. The checklist for each reason is new.
"""
import collections
import csv
import datetime as dt
import io
import json
from pathlib import Path
import re
import shutil

from .paste import find
from ..values import require

# Name of a file (up to the first dash, dot or digit) and what it proves. The names are Stripe's fields for evidence.
FIELDS = {"receipt": "the receipt or invoice", "communication": "messages with the customer", "service": "proof that the service was delivered", "shipping": "proof of shipping, with tracking", "refund-policy": "the refund policy as shown",
          "cancellation-policy": "the cancellation policy as shown", "terms": "the terms and the proof that they were accepted", "duplicate": "proof that the two payments are for different things", "refund": "proof of the refund", "signature": "a signature or signed contract",
          "activity": "the activity log (.csv with the columns at,kind,detail)", "other": "anything else"}
NEEDS = {
    "product_not_received": (("service", "activity", "shipping"), ("receipt", "communication")),
    "fraudulent": (("activity", "receipt"), ("communication", "signature", "terms", "shipping")),
    "product_unacceptable": (("service", "communication"), ("refund-policy", "terms", "receipt", "activity")),
    "subscription_canceled": (("cancellation-policy", "terms"), ("activity", "communication", "receipt")),
    "credit_not_processed": (("refund-policy", "terms"), ("communication", "refund", "receipt")),
    "duplicate": (("duplicate", "receipt"), ("refund", "communication")),
    "unrecognized": (("receipt", "activity"), ("communication", "service", "terms")),
    "general": (("receipt", "service"), ("communication", "terms", "activity")),
}
# "Any one of" for the first group where one kind of proof is enough.
ONE_OF = {"product_not_received"}
SUFFIX = {".pdf", ".png", ".jpg", ".jpeg", ".txt", ".md", ".csv"}
SENDABLE, TOTAL = {".pdf", ".png", ".jpg", ".jpeg"}, 4_500_000
CASE = ("id", "reason", "amount", "currency", "charged_at", "due", "customer")


def moment(text, name):
    try:
        at = dt.datetime.fromisoformat(re.sub(r"Z$", "+00:00", str(text).strip()))
    except ValueError:
        raise ValueError(f"{name}: {text!r} is not a time like 2026-03-01T14:05:00Z") from None
    require(at.tzinfo, f"{name}: {text!r} has no time zone. Add Z for UTC, or an offset such as +01:00")
    return at.astimezone(dt.timezone.utc)


def activity(path):
    table = csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig")))
    require({"at", "kind", "detail"} <= {(h or "").strip() for h in table.fieldnames or ()}, f"{path.name} needs the columns at, kind and detail")
    return [dict(at=moment(r["at"], f"{path.name} line {n}"), kind=(r["kind"] or "").strip().lower(), detail=" ".join((r["detail"] or "").split()), file=path.name) for n, r in enumerate(table, 2) if (r.get("at") or "").strip()]


def periods(files):
    """Every number of days a policy gives for a refund, with the place it stands."""
    out = []
    for p in files:
        if p.suffix.lower() in (".txt", ".md"):
            for n, line in enumerate(p.read_text(encoding="utf-8", errors="replace").split("\n"), 1):
                for m in re.finditer(r"(?i)\b(\d{1,3})[ -](?:calendar |business )?days?\b", line):
                    if re.search(r"(?i)refund|money.back|return|cancel", line):
                        out.append((int(m[1]), f"{p.name} line {n}", " ".join(line.split())[:120]))
    return out


def build(folder, today):
    """Everything known about the case, what is missing and what a person has to decide."""
    folder = Path(folder)
    require((folder/"case.json").is_file(), f"Put a case.json with {', '.join(CASE)} into {folder}")
    try:
        case = json.loads((folder/"case.json").read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(f"case.json is not valid JSON: {error}") from None
    require(isinstance(case, dict), "case.json is an object with names and values")
    lacking = [k for k in CASE if case.get(k) in (None, "")]
    require(not lacking, f"case.json still needs: {', '.join(lacking)}")
    require(case["reason"] in NEEDS, f"The reason is one of: {', '.join(NEEDS)}")
    charged, due = moment(case["charged_at"], "charged_at"), dt.date.fromisoformat(str(case["due"])[:10])
    files, asks, odd = collections.defaultdict(list), [], []
    for p in sorted(folder.iterdir()):
        if p.name == "case.json" or p.name.startswith(".") or not p.is_file() or p.is_symlink():
            continue
        kind = next((k for k in sorted(FIELDS, key=len, reverse=True) if re.match(re.escape(k)+r"(?![a-z])", p.stem.lower())), "other")
        if p.suffix.lower() not in SUFFIX:
            odd.append(f"{p.name}: this kind of file is not used. Save it as PDF, PNG or JPEG")
        else:
            files[kind].append(p)
    events = sorted((e for p in files["activity"] if p.suffix.lower() == ".csv" for e in activity(p)), key=lambda e: e["at"])
    own = [e for e in events if e["kind"] not in ("dispute", "charge")]
    first, second = NEEDS[case["reason"]]
    have = {k for k, v in files.items() if v}
    strong = [k for k in first if k in have]
    missing = [dict(kind=k, level="needed", what=FIELDS[k]) for k in first if k not in have and not (case["reason"] in ONE_OF and strong)]
    missing += [dict(kind=k, level="helps", what=FIELDS[k]) for k in second if k not in have]
    found = periods([*files["refund-policy"], *files["terms"], *files["cancellation-policy"], *files["other"]])
    if len({f[0] for f in found}) > 1:
        asks.append("The policies name different periods. Decide which one applied to this sale before you answer: "+"; ".join(f"{n} days ({where}: {line})" for n, where, line in found))
    if "terms" in have and not any(e["kind"] in ("terms_accepted", "consent", "tos_accepted") for e in events):
        asks.append("No event shows that the customer accepted the terms. Without it the terms prove little")
    if any(e["at"] < charged-dt.timedelta(minutes=1) for e in own) and not any(e["at"] >= charged for e in own):
        asks.append("All activity is from before the payment, so it does not show use of what was bought")
    if case["reason"] == "fraudulent" and not any(re.search(r"\b\d{1,3}(?:\.\d{1,3}){3}\b|\b[0-9a-f]{1,4}:[0-9a-f:]+\b", e["detail"]) for e in events):
        asks.append("No event carries an IP address. For a payment called fraudulent, one that matches earlier undisputed payments helps most")
    if any(e["kind"].startswith("refund") for e in events) or files["refund"]:
        asks.append("There is a refund in the material. If the money went back already, answer with that alone")
    if due < today:
        asks.append(f"The deadline was {due}. The answer may no longer be accepted")
    sendable = [p for v in files.values() for p in v if p.suffix.lower() in SENDABLE]
    size = sum(p.stat().st_size for p in sendable)
    if size > TOTAL:
        asks.append(f"The PDF and picture files are {size/1e6:.1f} MB together. Stripe takes about {TOTAL/1e6} MB, so make them smaller: "+", ".join(f"{p.name} {p.stat().st_size/1e6:.1f}" for p in sorted(sendable, key=lambda p: -p.stat().st_size)[:3]))
    for p in (p for v in files.values() for p in v if p.suffix.lower() in (".txt", ".md", ".csv")):
        bad = [f for f in find(p.read_text(encoding="utf-8", errors="replace")) if f["level"] == "secret" or f["kind"] in ("payment card", "bank account (IBAN)")]
        if bad:
            asks.append(f"{p.name} line {bad[0]['line']} holds a {bad[0]['kind']}. Remove it before anyone else sees the packet")
    return dict(case=case, charged=charged, due=due, left=(due-today).days, files=files, events=events, counts=collections.Counter(e["kind"] for e in events), missing=missing, asks=asks+odd, ready=not any(m["level"] == "needed" for m in missing))


def cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def report(b):
    c = b["case"]
    out = [f"# Evidence for dispute {c['id']}", "", "A draft for a person to read and send. Nothing was submitted.", "", f"- Reason: {c['reason'].replace('_', ' ')}", f"- Amount: {c['amount']} {c['currency']}", f"- Charged: {b['charged']:%Y-%m-%d %H:%M} UTC",
           f"- Answer by: {b['due']} ({b['left']} days left)", f"- Customer: {c['customer']}", "", "## Decide first", ""]
    out += [f"- {a}" for a in b["asks"]] or ["Nothing stands open."]
    out += ["", "## Missing", ""]+([f"- {'Needed' if m['level'] == 'needed' else 'Would help'}: {m['what']} (file name starts with `{m['kind']}`)" for m in b["missing"]] or ["Nothing."])
    out += ["", "## Files", ""]+[f"- {FIELDS[k]}: {p.name} ({p.stat().st_size:,} bytes{'' if p.suffix.lower() in SENDABLE or k == 'activity' else ', turn into a PDF before you send it'})" for k, v in b["files"].items() for p in v]
    out += ["", "## What happened, in UTC", ""]
    out += (["Each kind is counted by itself: opening something is not finishing it, and neither is a download.", "", ", ".join(f"{n} {k.replace('_', ' ')}" for k, n in b["counts"].most_common()), "", "| Time | What | Detail |", "|---|---|---|"]
            + [f"| {e['at']:%Y-%m-%d %H:%M:%S} | {cell(e['kind'])} | {cell(e['detail'])} |" for e in b["events"]]) if b["events"] else ["No activity log was given."]
    return "\n".join(out)+"\n"


def write(b, target):
    """The packet in a new folder: the report, the joined log and copies of the files."""
    target = Path(target)
    require(not target.exists(), f"{target} exists already. Choose a new folder")
    target.mkdir(parents=True)
    (target/"packet.md").write_text(report(b), encoding="utf-8")
    log = io.StringIO()
    rows = csv.writer(log, lineterminator="\n")
    rows.writerow(("at", "kind", "detail"))
    rows.writerows((f"{e['at']:%Y-%m-%dT%H:%M:%SZ}", e["kind"], e["detail"]) for e in b["events"])
    (target/"access_activity_log.csv").write_text(log.getvalue(), encoding="utf-8")
    for v in b["files"].values():
        for p in v:
            if p.name not in ("packet.md", "access_activity_log.csv"):
                shutil.copyfile(p, target/p.name)
    return target
