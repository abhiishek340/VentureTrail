"""Field-level dependencies. Pure functions over a snapshot of rows.

A row remembers each field it relied on, as {"from", "field", "print", "was"}.
A row is current while every one of those fields still has the same print and
every record it came from is itself current. Nothing here writes.
"""
from .values import dumps, fingerprint, require

MISSING = object()


def value(row, field):
    """Read `name` or `data.name` from the data, `computed.a.b` from results."""
    path = field.split(".")
    node = row.get("computed", {}) if path[0] == "computed" else row["data"]
    for part in path[1:] if path[0] in ("computed", "data") else path:
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def print_of(row, field):
    """Fingerprint of a field. A wording edit keeps the earlier fingerprint."""
    return row.get("stable", {}).get(field) or fingerprint(value(row, field))


def brief(item):
    if isinstance(item, list) and item and isinstance(item[0], dict) and "excluded" in item[0]:
        return f"{sum(not r['excluded'] for r in item)} counted of {len(item)} rows"
    if isinstance(item, dict):
        text = ", ".join(f"{label(k)}: {brief(v)}" for k, v in item.items()) or "nothing"
        return text if len(text) <= 80 else text[:79]+"…"
    text = item if isinstance(item, str) else dumps(item)
    text = text if len(text) <= 80 else text[:79]+"…"
    return f"“{text}”" if isinstance(item, str) and " " in item else text


def reads(row, field, **extra):
    """Describe a dependency on `field` as it stands now."""
    return dict(extra, **{"from": row["record"], "field": field, "print": print_of(row, field),
                          "was": brief(value(row, field))})


def order(rows):
    """Record ids with every dependency before its dependents."""
    done, seen = [], set()
    for start in rows:
        if start in seen:
            continue
        path, active = [(start, iter(rows[start].get("inputs", ())))], {start}
        while path:  # A loop, because a long chain of records would exhaust a recursive walk.
            key, links = path[-1]
            origin = next((i["from"] for i in links if i["from"] not in seen and i["from"] in rows), None)
            if origin is None:
                path.pop()
                active.discard(key)
                seen.add(key)
                done.append(key)
                continue
            if origin in active:
                names = [k for k, _ in path]
                raise ValueError("Circular dependency: "+" → ".join(names[names.index(origin):]+[origin]))
            active.add(origin)
            path.append((origin, iter(rows[origin].get("inputs", ()))))
    return done


def reasons(rows, key, states):
    """Why this record needs another look, one entry per cause."""
    found, upstream = [], []
    for link in rows[key].get("inputs", ()):
        source = rows.get(link["from"])
        if source is None or source["op"] == "retract":
            cause = dict(kind="retracted", source=link["from"], text=f"{link['from']} was withdrawn")
            if cause not in found:
                found.append(cause)
        elif print_of(source, link["field"]) != link["print"]:
            now = brief(value(source, link["field"]))
            found.append(dict(kind="changed", source=link["from"], field=link["field"], was=link["was"], now=now,
                              text=f"{link['from']} · {label(link['field'])} changed from {link['was']} to {now}"))
        elif states[link["from"]]["state"] not in ("current", "retracted") and link["from"] not in upstream:
            upstream.append(link["from"])
    return found + [dict(kind="upstream", source=s, text=f"{s} needs review first") for s in upstream]


def label(field):
    return field.replace("computed.", "").replace("data.", "").replace("_", " ").replace(".", " ")


def evaluate(rows, extra=None):
    """State and reasons for each record. `extra(row)` can add causes such as expiry."""
    states = {}
    for key in order(rows):
        row = rows[key]
        if row["op"] == "retract":
            states[key] = dict(state="retracted", reasons=[])
            continue
        why = reasons(rows, key, states) + (extra(row) if extra else [])
        states[key] = dict(state="stale" if why else "current", reasons=why)
    return states


def downstream(rows, start):
    """Everything that depends on `start`, directly or not, in dependency order."""
    readers = {}
    for key, row in rows.items():
        for link in row.get("inputs", ()):
            readers.setdefault(link["from"], set()).add(key)
    hit, todo = {start}, [start]
    while todo:
        for key in readers.get(todo.pop(), ()):
            if key not in hit:
                hit.add(key)
                todo.append(key)
    return [k for k in order({k: rows[k] for k in rows if k in hit}) if k != start]


def upstream(rows, start):
    """Everything `start` rests on, directly or not."""
    found, todo = set(), [start]
    while todo:
        for link in rows[todo.pop()].get("inputs", ()):
            if link["from"] in rows and link["from"] not in found:
                found.add(link["from"])
                todo.append(link["from"])
    return found
