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
