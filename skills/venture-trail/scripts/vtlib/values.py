"""Validation and comparison of single values. No storage, no clock."""
import datetime as dt
import functools
import hashlib
import json
import math
import re

PLACEHOLDERS = ("", "tbd", "unknown", "todo", "n/a", "?")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def is_text(value):
    return isinstance(value, str) and value.strip().lower() not in PLACEHOLDERS


def is_number(value):
    return type(value) in (int, float) and math.isfinite(value) and -1e15 <= value <= 1e15


def date(value, field="date"):
    require(isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value),
            f"Use YYYY-MM-DD for {field}")
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{value} is not a calendar date ({field})") from None


def canonical(value):
    """One JSON spelling for equal values, so 3 and 3.0 compare equal."""
    if isinstance(value, bool) or value is None or isinstance(value, int):
        return value
    if isinstance(value, float):
        require(math.isfinite(value), "Numbers must be finite")
        return int(value) if value.is_integer() else value
    if isinstance(value, str):
        return value
    if isinstance(value, (list, tuple)):
        return [canonical(v) for v in value]
    require(isinstance(value, dict), f"Unsupported value of type {type(value).__name__}")
    return {str(k): canonical(v) for k, v in value.items()}


def dumps(value):
    return json.dumps(canonical(value), sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


def sha(text):
    return hashlib.sha256(text.encode() if isinstance(text, str) else text).hexdigest()


def _loose(value):
    if isinstance(value, str):
        return re.sub(r"[\s.,;:!]+$", "", re.sub(r"\s+", " ", value.strip())).casefold()
    if isinstance(value, list):
        return [_loose(v) for v in value]
    if isinstance(value, dict):
        return {k: _loose(v) for k, v in value.items()}
    return value


def fingerprint(value):
    """Identity of a value for dependency tracking.

    Case, repeated spaces and trailing punctuation do not count as a change.
    Anything else does, including a changed digit or a "not".
    """
    if value is None or isinstance(value, (str, int)):
        return _simple_print(type(value), value)
    return sha(dumps(_loose(canonical(value))))[:16]


@functools.lru_cache(maxsize=50_000)
def _simple_print(kind, value):  # `kind` keeps True apart from 1.
    return sha(dumps(_loose(canonical(value))))[:16]
