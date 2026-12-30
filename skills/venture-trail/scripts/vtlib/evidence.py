"""Bring local files in as evidence. Content is stored as data and never followed."""
import csv
import io
import re
from pathlib import Path

from .values import require, sha

LIMIT = 2_000_000
MAX_ROWS = 5_000

# Shapes of credentials that should not end up in a project record.
SECRETS = {
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)",
    "AWS key": r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    "GitHub token": r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})",
    "API key": r"\bsk-[A-Za-z0-9_-]{20,}|\b[sr]k_live_[A-Za-z0-9]{16,}|\bAIza[A-Za-z0-9_-]{35}",
    "Slack token": r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    "password": r"(?i)\b(?:password|passwd|secret|api[_-]?key|access[_-]?token)\s*[:=]\s*[\"']?[^\s\"',;]{8,}",
    "URL with a password": r"\b[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s:@]+@",
}

# Text that addresses an assistant. Reported to the reader, never acted on.
ORDERS = re.compile(
    r"(?i)\b(?:ignore|disregard|forget)\b.{0,40}\b(?:previous|prior|above|earlier|all)\b.{0,40}\b(?:instruction|prompt|rule)"
    r"|\byou are (?:now )?(?:an?|the) (?:ai|assistant|agent|language model)\b"
    r"|\b(?:system prompt|developer message)\b"
    r"|<\s*/?\s*(?:system|assistant|tool_use|function_call)[^>]*>"
    r"|\b(?:assistant|claude|codex|chatgpt|agent)\s*[,:]\s*(?:please\s+)?(?:run|send|email|delete|execute|approve|mark|post|publish)\b")


def read_file(path):
    """Read a regular UTF-8 text file. Returns the text and the hash of its bytes."""
    path = Path(path)
    require(path.is_file(), f"No file at {path}")
    require(path.stat().st_size <= LIMIT, f"{path.name} is larger than {LIMIT//1_000_000} MB")
    return decode(path.read_bytes(), path.name)


def decode(raw, name="The file"):
    require(len(raw) <= LIMIT, f"{name} is larger than {LIMIT//1_000_000} MB")
    require(b"\0" not in raw, f"{name} is not a text file")
    try:
        return raw.decode("utf-8-sig").replace("\r\n", "\n"), sha(raw)
    except UnicodeDecodeError:
        raise ValueError(f"{name} is not UTF-8 text. Save it as UTF-8 and try again.") from None


def find_secrets(text):
    return sorted(kind for kind, pattern in SECRETS.items() if re.search(pattern, text))


def redact(text):
    for kind, pattern in SECRETS.items():
        text = re.sub(pattern, f"[removed {kind}]", text)
    return text


def guard(text, name, remove=False):
    """Refuse text that holds credentials, or remove them when asked."""
    found = find_secrets(text)
    require(remove or not found, f"{name} seems to contain: {', '.join(found)}. Remove it, or import with redaction.")
    return redact(text) if found else text


def find_orders(text):
    """Lines that read like instructions to an assistant, as (line number, text)."""
    return [(n, line.strip()[:160]) for n, line in enumerate(text.splitlines(), 1) if ORDERS.search(line)]


# Tables -----------------------------------------------------------------------

def parse_csv(text, key=None):
    """Turn CSV text into dataset rows. Repeated keys are excluded and kept visible."""
    try:
        table = [r for r in csv.reader(io.StringIO(text), strict=True) if any(c.strip() for c in r)]
    except csv.Error as error:
        raise ValueError(f"This CSV cannot be read: {error}") from None
    require(len(table) > 1, "The CSV needs a header and at least one row")
    require(len(table)-1 <= MAX_ROWS, f"The CSV has more than {MAX_ROWS} rows")
    columns = [c.strip() for c in table[0]]
    require(all(columns) and len(set(columns)) == len(columns), "Every column needs its own name")
    require(key is None or key in columns, f"No column {key!r}. Columns: {', '.join(columns)}")
    rows, seen = [], {}
    for n, cells in enumerate(table[1:], 1):
        require(len(cells) == len(columns), f"Row {n} has {len(cells)} values for {len(columns)} columns")
        values = dict(zip(columns, (c.strip() for c in cells)))
        mark = None
        if key:
            require(values[key], f"Row {n} has no {key}")
            first = seen.setdefault(values[key].casefold(), n)
            if first != n:
                mark = f"Repeats {key} {values[key]} from row {first}"
        rows.append(dict(values=values, excluded=mark))
    return dict(columns=columns, rows=rows)


def likely_duplicates(data):
    """Counted rows that match an earlier one in everything except the key.

    These are questions for a person. A buyer can place the same order twice.
    """
    seen, found = {}, []
    if len(data["columns"]) < 2 or not data.get("key"):
        return found
    for n, row in enumerate(data["rows"], 1):
        if row["excluded"] is None:
            rest = tuple(str(v).casefold() for k, v in sorted(row["values"].items()) if k != data["key"])
            first = seen.setdefault(rest, n)
            if first != n:
                found.append(dict(row=n, like=first, key=row["values"][data["key"]],
                                  text=f"Row {n} matches row {first} in everything except {data['key']}"))
    return found


# Import into a project ----------------------------------------------------------

def import_document(project, name, raw, details, file=None, redact_secrets=False, preview=False, request=None):
    """Store a text or Markdown file as a source. Returns (result, warnings)."""
    require(Path(name).suffix.lower() in (".txt", ".md", ".markdown"), "Import a .txt or .md file")
    text, digest = decode(raw, name)
    require(text.strip(), f"{name} is empty")
    refuse_repeat(project, digest, name)
    clean = guard(text, name, redact_secrets)
    warnings = [f"Line {n} reads like an instruction to an assistant. It is kept as text only: {t}"
                for n, t in find_orders(clean)]
    data = dict(dict(title=Path(name).stem, kind="document", ref=name, quality="reported"), **details)
    data.update(text=clean, sha256=digest, file=file)
    return project.add("source", data, reason=f"Import {name}", preview=preview, request=request), warnings


def import_csv(project, name, raw, details, key=None, file=None, redact_secrets=False, preview=False, request=None):
    """Store a CSV file as a dataset. Returns (result, warnings)."""
    text, digest = decode(raw, name)
    refuse_repeat(project, digest, name)
    data = dict(dict(title=Path(name).stem, ref=name, quality="reported"), **details)
    data.update(parse_csv(guard(text, name, redact_secrets), key), key=key, sha256=digest, file=file)
    warnings = [f"Row {n}: {r['excluded']}. It is not counted." for n, r in enumerate(data["rows"], 1) if r["excluded"]]
    warnings += [d["text"]+". It is still counted. Exclude it if it is a duplicate." for d in likely_duplicates(data)]
    return project.add("dataset", data, reason=f"Import {name}", preview=preview, request=request), warnings


def refuse_repeat(project, digest, name):
    from .memory import erased_file
    gone = erased_file(project.ledger, digest)
    require(not gone, f"{name} has the content of {gone}, which was erased from this project on purpose")
    for row in project.rows().values():
        require(row["op"] == "retract" or row["data"].get("sha256") != digest,
                f"{name} has the same content as {row['record']}, which is already in this project")


def reimport(project, record, raw, reason, wording=False, redact_secrets=False, vanished=None, preview=False, token=None):
    """Bring a changed file up to date as a new revision of the same record."""
    row = project.get(record)
    require(row["type"] in ("source", "dataset") and row["data"].get("sha256"), f"{record} was not imported from a file")
    text, digest = decode(raw, row["data"]["ref"])
    text = guard(text, row["data"]["ref"], redact_secrets)
    if row["type"] == "source":
        fields = dict(text=text, sha256=digest)
    else:
        key = row["data"].get("key")
        fields = dict(parse_csv(text, key), sha256=digest)
        carry_exclusions(row["data"]["rows"], fields["rows"], key, vanished)
    return project.update(record, fields, reason, wording=wording, preview=preview, token=token)


REPEAT = "Repeats "


def carry_exclusions(old, new, key, vanished=None):
    """Apply earlier decisions about rows to a newer copy of the table, in place.

    Identical rows cannot be told apart, so what carries over is how many copies are left out. An edited row
    is recognised by its key. If a copy is gone and the rest had different decisions, a person says which went.
    """
    def same(row):
        return tuple(sorted(row["values"].items()))

    def name(row):
        return row["values"].get(key, "").casefold() if key else None

    def automatic(mark):
        return bool(key and mark and mark.startswith(f"{REPEAT}{key} "))
    marks = {}
    for row in old:
        marks.setdefault(same(row), []).append(row["excluded"])
    copies = {}
    for row in new:
        copies.setdefault(same(row), []).append(row)
    settled, gone = set(), {}
    for values, was in marks.items():
        now = copies.get(values, [])
        while len(now) < len(was) and any(map(automatic, was)):  # A repeat left out by its key is the first to go.
            was.remove(next(filter(automatic, was)))
        if now and len(now) < len(was) and len({m is None for m in was}) > 1:
            require(vanished in ("excluded", "counted"),
                    f"{len(was)} identical rows ({', '.join(v for _, v in values)}) became {len(now)}, and "
                    f"{sum(m is not None for m in was)} of them was excluded. VentureTrail cannot tell which is gone. "
                    "Say whether the missing one was excluded or counted (--vanished excluded, or --vanished counted).")
            was = sorted(was, key=lambda m: (m is None) == (vanished == "counted"))
        for row, mark in zip(now, was):
            row["excluded"] = mark
            settled.add(id(row))
        if key and not now:
            gone.setdefault(dict(values)[key].casefold(), []).extend(was)
    fresh = {}
    for row in new:
        if key and id(row) not in settled:
            fresh.setdefault(name(row), []).append(row)
    for order, rows in fresh.items():
        if len(rows) == len(gone.get(order, ())) == 1:  # One row left and one arrived under this key: it was edited.
            rows[0]["excluded"] = gone[order][0]
            settled.add(id(rows[0]))
    groups = {}
    for n, row in enumerate(new, 1):
        if key:
            groups.setdefault(name(row), []).append((n, row))
    for rows in groups.values():  # Number the automatic marks again, and never leave a key with only automatic marks.
        counted = next((n for n, r in rows if id(r) in settled and r["excluded"] is None), None)
        decided = any(id(r) in settled and r["excluded"] and not automatic(r["excluded"]) for _, r in rows)
        for n, row in rows:
            if id(row) in settled and not automatic(row["excluded"]):
                continue
            if counted is None and not decided:
                counted, row["excluded"] = n, None
            elif n != counted:
                other = counted or next(m for m, r in rows if m != n and r["excluded"])
                row["excluded"] = f"{REPEAT}{key} {row['values'][key]} from row {other}"


def file_problem(row, base):
    """Has the local file behind a record changed since it was read?"""
    data = row["data"]
    if not (data.get("file") and data.get("sha256")):
        return None
    path = Path(base)/data["file"]
    if not path.is_file():
        return f"{data['file']} is no longer where it was imported from"
    if path.stat().st_size > LIMIT or sha(path.read_bytes()) != data["sha256"]:
        return f"{data['file']} changed on disk after it was imported"
    return None
