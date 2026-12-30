"""Record, correct, preview and undo. The rules behind every write."""
import datetime as dt
import re

from . import finance, graph, model, receipts, stages
from .state import assess, version
from .values import dumps, fingerprint, is_text, require, sha

# Results that follow from arithmetic. They recompute when a bound input moves.
# Everything else is somebody's judgement and is only marked for review.
AUTOMATIC = {"dataset", "calculation", "measurement"}
AUTOMATIC_STAGES = {"result", "market", "finance"}
ROLES = ("uses", "supports", "contradicts", "about", "stage")


def is_automatic(row):
    return row["type"] in AUTOMATIC or row["record"] in AUTOMATIC_STAGES


class Project:
    """Operations on the selected project of a ledger."""

    def __init__(self, ledger, actor="operator", base=None):
        """`base` is the folder that imported file paths are relative to. Without it files are not checked."""
        self.ledger, self.actor, self.base = ledger, actor, base

    # Reading

    def rows(self, as_of=None):
        return self.ledger.rows(as_of)

    def states(self, rows=None):
        return assess(self.rows() if rows is None else rows, self.ledger.today(), self.base)

    def past(self, day):
        """The rows and states as they were at the end of a past day. Files on disk are not consulted."""
        rows = self.rows(day)
        return rows, assess(rows, day)

    def get(self, record, rows=None):
        rows = self.rows() if rows is None else rows
        require(record in rows, f"No record {record!r} in this project")
        return rows[record]

    # Writing

    def add(self, type_, data, links=(), reason=None, request=None, preview=False):
        require(type_ not in model.PROTECTED, f"A {type_} cannot be typed in. {model.PROTECTED.get(type_)}.")
        return self._add(type_, data, links, reason, request, preview)

    def _add(self, type_, data, links=(), reason=None, request=None, preview=False):
        reason = reason or f"Add {type_}"
        return self._write(reason, "add", dict(type=type_, data=data, links=list(links)), request, preview,
                           lambda ch: _add(ch, self.ledger.today(), type_, data, links))

    def update(self, record, fields, reason, wording=False, links=None, unlink=(), expect=None, request=None, preview=False,
               token=None):
        """Change some fields of a record, or the evidence it rests on.

        `links` are added, `unlink` names records it no longer rests on. `wording` marks an edit that keeps the meaning.
        """
        def body(ch):
            row = self.get(record, ch.rows)
            require(row["op"] != "retract", f"{record} was withdrawn. Undo that first.")
            require(row["type"] not in model.PROTECTED, f"A {row['type']} cannot be edited. "
                                                        f"{model.PROTECTED.get(row['type'])}.")
            require(row["type"] != "stage" or not set(fields)-set(row["data"])-set(stages.STEPS[record]["optional"]),
                    "Unknown field for this stage")
            data = {k: v for k, v in dict(row["data"], **fields).items() if v is not None}
            store(ch, self.ledger.today(), record, row["type"], data, relink(row, links or (), unlink), wording, expect)
        payload = dict(record=record, fields=fields, wording=wording, links=links, unlink=list(unlink))
        return self._write(reason, "wording" if wording else "correct", payload, request, preview, body, token)

    def retract(self, record, reason, request=None, preview=False, token=None):
        def body(ch):
            row = self.get(record, ch.rows)
            require(row["op"] != "retract", f"{record} is already withdrawn")
            require(row["type"] != "step", f"{record} is a step of {row['data'].get('run')}. What was tried stays on record. Use: run failed, run skip or run stop")
            ch.put(record, row["type"], keep_body(row), op="retract")
        return self._write(reason, "retract", dict(record=record), request, preview, body, token)

    def import_receipt(self, name, raw, revision, file=None, request=None, preview=False, suite=None):
        """Record a test report for one product revision. Reports of one suite replace each other, others must all pass."""
        require(is_text(revision), "Name the revision that was tested")
        found = receipts.parse(raw, name)
        now = self.ledger.clock()
        require(not found["ran_at"] or found["ran_at"][:10] <= max(now.date(), now.astimezone(dt.timezone.utc).date()).isoformat(), f"{name} is dated in the future")
        for row in self.rows().values():
            require(row["type"] != "receipt" or row["op"] == "retract" or row["data"]["sha256"] != found["sha256"],
                    f"This report is already recorded as {row['record']} for revision {row['data'].get('revision')}. "
                    "Run the tests again to get a new one.")
        data = dict(found, title=f"{name} for {revision.strip()}", revision=revision.strip(), file=file, suite=(suite or name).strip(),
                    imported=now.date().isoformat())
        return self._add("receipt", data, reason=f"Import test report {name}", request=request, preview=preview)

    def content(self, record, rows=None):
        """A short code for a record and everything it rests on. A review must quote it."""
        rows = self.rows() if rows is None else rows
        self.get(record, rows)
        return version(rows, record)

    def review(self, target, reviewer, verdict, note, content, request=None):
        """Record a person's review of a record exactly as it stands."""
        rows = self.rows()
        row = self.get(target, rows)
        require(self.states(rows)[target]["state"] == "current", f"{target} is not current. Update it before reviewing.")
        require(row["type"] == "step" or row["type"] not in model.PROTECTED, f"A {row['type']} is not something to approve")
        require(content == self.content(target, rows), f"{target} is not the version that was reviewed. Read it again and use "
                                                       "the code shown with it.")
        data = dict(target=target, content=content, reviewer=reviewer, verdict=verdict, note=note)
        return self._add("approval", data, reason=f"{reviewer} {verdict} {target}", request=request)

    def share(self, record, reason, request=None):
        """Let other projects in this file read one record. Off unless a person does this."""
        row = self.get(record)
        require(row["op"] != "retract" and row["type"] not in model.PROTECTED, f"{record} cannot be shared")
        require(not self.shares(record), f"{record} is shared already")
        return self._add("share", dict(record=record, reason=reason), reason=f"Share {record}: {reason}", request=request)

    def unshare(self, record, reason, request=None):
        found = self.shares(record)
        require(found, f"{record} is not shared")
        return self.retract(found[0], reason, request=request)

    def shares(self, record):
        return [k for k, r in self.rows().items() if r["type"] == "share" and r["op"] != "retract" and r["data"]["record"] == record]

    def undo(self, change, reason=None, request=None, preview=False, token=None):
        """Put back what a change replaced, as a new change. Nothing is erased."""
        entries = {c["id"]: c for c in self.ledger.changes()}
        entry = entries.get(change)
        require(entry, f"No change {change} in this project")
        standing = in_force(entries.values())
        require(change in standing, f"Change {change} was already undone")
        history = self.ledger.history()

        def body(ch):
            targets = list(dict.fromkeys(r["record"] for r in history if r["change"] == change))
            require(all(ch.rows[t]["type"] != "step" for t in targets), "A step that was tried stays on record. Use: run failed, run settle, run skip or run stop")
            for record in targets:
                revisions = [r for r in history if r["record"] == record]
                latest = ch.rows[record]
                later = [r["change"] for r in revisions if r["change"] > change and r["change"] in standing
                         and entries[r["change"]]["undoes"] is None]
                require(not later, f"{record} was edited again in change {later[-1] if later else ''}. Undo that one first.")
                earlier = [r for r in revisions if r["change"] < change]
                if earlier:
                    ch.put(record, latest["type"], keep_body(earlier[-1]), op=earlier[-1]["op"])
                else:
                    ch.put(record, latest["type"], keep_body(latest), op="retract")
        return self._write(reason or f"Undo change {change}: {entry['reason']}", "undo", dict(change=change), request,
                           preview, body, token, undoes=change)

    def record_stage(self, item, reason=None, request=None, preview=False):
        """Save a completed stage template. Optional `links` tie its fields to other records."""
        require(isinstance(item, dict) and isinstance(item.get("step"), str) and item["step"] in stages.STEPS,
                "Unknown step")
        key = item["step"]

        def body(ch):
            expected = stages.template(key, ch.rows, self.states(ch.rows))
            require(set(item)-{"links"} == set(expected)
                    and all(item[f] == expected[f] for f in expected if f != "data"),
                    "Outdated template. Re-read the inputs and regenerate.")
            require(isinstance(item["data"], dict), "Use the exact template fields")
            store(ch, self.ledger.today(), key, "stage", item["data"], item.get("links"))
        return self._write(reason or f"Record {key}", "stage", item, request, preview, body)

    def exclude(self, record, row, reason, request=None, preview=False, token=None):
        """Stop counting one dataset row (numbered from 1). The row and the reason stay visible."""
        require(isinstance(reason, str) and reason.strip(), "Say why the row should not count")
        return self._mark(record, row, reason.strip(), request, preview, token)

    def include(self, record, row, reason, request=None, preview=False, token=None):
        return self._mark(record, row, None, request, preview, token, reason)

    def _mark(self, record, row, mark, request, preview, token, reason=None):
        def body(ch):
            old = self.get(record, ch.rows)
            require(old["type"] == "dataset", f"{record} is not a dataset")
            rows = [dict(r) for r in old["data"]["rows"]]
            require(type(row) is int and 1 <= row <= len(rows), f"{record} has rows 1 to {len(rows)}")
            require((rows[row-1]["excluded"] is None) == (mark is not None),
                    f"Row {row} is already {'excluded' if mark else 'counted'}")
            rows[row-1]["excluded"] = mark
            store(ch, self.ledger.today(), record, "dataset", dict(old["data"], rows=rows))
        return self._write(reason or f"Row {row}: {mark}", "correct", dict(record=record, row=row, mark=mark), request,
                           preview, body, token)

    def _write(self, reason, kind, payload, request, preview, body, token=None, undoes=None):
        with self.ledger.change(reason, kind, self.actor, request, dict(kind=kind, payload=payload),
                                undoes=undoes, preview=preview) as ch:
            if ch.replayed:
                touched = [r["record"] for r in self.ledger.history() if r["change"] == ch.id]
                return Result(ch.id, list(dict.fromkeys(touched)), None, None, True)
            base = max([r["id"] for r in ch.rows.values()], default=0)
            ticket = sha(dumps([ch.project, base, kind, payload]))[:16]
            require(token in (None, ticket), "The project changed after this preview. Preview the correction again.")
            before = dict(ch.rows)
            body(ch)
            settle(ch, self.ledger.today())
            effect = impact(before, ch.rows, self.states)
        return Result(ch.id if ch.touched and not preview else None, ch.touched, effect, ticket, False)


class Result:
    def __init__(self, change, touched, effect, token, replayed):
        self.change, self.touched, self.impact = change, touched, effect
        self.token, self.replayed = token, replayed

    @property
    def record(self):
        return self.touched[0] if self.touched else None


def in_force(changes):
    """Ids of changes that no standing change has undone. Undoing an undo brings the first change back."""
    undone, result = set(), set()
    for entry in sorted(changes, key=lambda c: -c["id"]):
        if entry["id"] not in undone:
            result.add(entry["id"])
            if entry["undoes"]:
                undone.add(entry["undoes"])
    return result


def keep_body(row):
    return {k: row[k] for k in ("data", "computed", "inputs", "stable", "parents", "workflow") if k in row}


def _add(ch, today, type_, data, links):
    require(type_ in model.TYPES, f"Unknown record type {type_!r}. Use one of: {', '.join(model.TYPES)}")
    prefix = model.TYPES[type_]["prefix"]
    number = 1+sum(r["type"] == type_ for r in ch.rows.values())
    store(ch, today, f"{prefix}-{number}", type_, {k: v for k, v in data.items() if v is not None}, links)


def links_of(row):
    """The links a person made. The fixed ones between stages have no role."""
    return [{k: i[k] for k in ("from", "field", "to", "role") if k in i}
            for i in (row or {}).get("inputs", ()) if "role" in i]


def relink(row, add, drop):
    """The links of a record after adding some and dropping others."""
    kept = links_of(row)
    for origin in drop:
        found = [l for l in kept if l["from"] == origin]
        require(found, f"{row['record']} has no link to {origin}")
        require(not any("to" in l or l["role"] == "about" for l in found),
                f"{row['record']} takes a value from {origin}. Correct {origin}, or withdraw {row['record']} and add it again.")
        kept = [l for l in kept if l["from"] != origin]
    changed = {(l.get("from"), l.get("field")) for l in add}  # Naming a record again sets its side.
    kept = [l for l in kept if "to" in l or not changed & {(l["from"], None), (l["from"], l["field"])}]
    return kept+list(add)


def store(ch, today, record, type_, data, links=None, wording=False, expect=None):
    """Validate one record and append it, unless nothing changed."""
    old = ch.rows.get(record)
    stable = wording_prints(old, data) if wording else kept_prints(old, data)
    links = links_of(old) if links is None else links
    data = dict(data)
    if type_ == "stage":  # An optional field left blank is the same as one left out.
        data = {k: v for k, v in data.items() if v != "" or k not in stages.STEPS[record]["optional"]}
    inputs = connect(ch.rows, record, type_, data, links)
    computed = compute(record, type_, data, ch.rows, today, inputs, stable)
    body = dict(data=data, computed=computed, inputs=inputs, stable=stable)
    if type_ == "stage":
        body.update(workflow=stages.WORKFLOW, parents={p: ch.rows[p]["id"] for p in stages.STEPS[record]["parents"]})
    if old and old["op"] != "retract" and all(old.get(k) == body[k] for k in ("data", "computed", "inputs")):
        return old
    return ch.put(record, type_, body, expect=expect)


def compute(record, type_, data, rows, today, inputs=(), stable=()):
    if type_ == "stage":
        result = stages.validate(record, data, {k: r for k, r in rows.items() if k in stages.STEPS}, today, stable)
        return dict(result, basis=receipt_basis(data, rows, inputs)) if record == "verify" else result
    model.check(type_, data, today)
    if type_ == "experiment":
        require(data["min_sample"] > 0, "The minimum sample must be at least 1")
        seen = any(r["type"] == "measurement" and r["data"]["experiment"] == record for r in rows.values())
        return stages.register(rows.get(record), data, stable, today, seen)
    if "origin" in data and record in rows:
        _raise_origin(rows[record]["data"].get("origin"), data["origin"], rows, inputs)
    rule = RULES.get(type_)
    return rule(data, rows, today, rows.get(record)) if rule else {}


def _raise_origin(was, now, rows, inputs):
    """An inference or prediction becomes knowledge only with evidence that is linked to it."""
    guesses = ("inferred", "predicted")
    if was in guesses and now not in guesses:
        require(any(i.get("role") == "supports" and rows[i["from"]]["data"].get("origin") not in guesses for i in inputs),
                "This was an inference. Link the evidence that shows it (supports:SRC-1) before calling it anything stronger.")


def receipt_basis(data, rows, inputs):
    """Say whether a verification rests on a checked report or on someone's word."""
    used = sorted({i["from"] for i in inputs if i["from"] in rows and rows[i["from"]]["type"] == "receipt"})
    for key in used:
        for field in ("revision", "passed", "failed", "skipped"):
            require(data[field] == rows[key]["data"][field],
                    f"{key} says {field} is {rows[key]['data'][field]}, not {data[field]}")
    return "receipt "+", ".join(used) if used else "operator assertion"


def connect(rows, record, type_, data, links):
    """Turn links into recorded reads. Fills bound fields and refuses cycles."""
    links = [dict(link) for link in links]
    if type_ != "stage":
        for name, kind in ((n, k.rstrip("?")) for n, k in model.TYPES[type_]["fields"].items()):
            if kind == "ref" and data.get(name) and (type_ in model.ENTITIES or type_ == "share"):
                require(data[name] in rows and rows[data[name]]["op"] != "retract" and data[name] != record, f"No record {data[name]!r} to point to")
                require(type_ == "share" or rows[data[name]]["type"] == type_, f"{data[name]} is not a {type_}")
            elif kind == "ref" and data.get(name):
                links = [l for l in links if l.get("role") != "about"] + [{"from": data[name], "role": "about"}]
    inputs = stages.stage_inputs(record, rows) if type_ == "stage" else []
    seen = set()
    for link in links:
        origin, role = link.get("from"), link.get("role", "uses")
        require(set(link) <= {"from", "field", "to", "role"} and role in ROLES, f"Unusable link {link}")
        require(origin in rows, f"No record {origin!r} in this project")
        require(rows[origin]["op"] != "retract", f"{origin} was withdrawn and cannot be used")
        require(origin != record and (record not in rows or record not in graph.upstream(rows, origin)),
                f"{origin} already depends on {record}. That link would be circular.")
        names = [link["field"]] if link.get("field") else material(rows[origin])
        if link.get("to"):
            require(link.get("field"), "Name the field that supplies the bound value")
            require(type_ in AUTOMATIC or record in AUTOMATIC_STAGES,
                    f"A {record if type_ == 'stage' else type_} is a judgement, so its fields cannot be filled in automatically")
            supplied = graph.value(rows[origin], link["field"])
            require(supplied is not None, f"{origin} has no value for {link['field']}")
            set_path(data, link["to"], supplied)
        for name in names:
            key = (origin, name, link.get("to"), role)
            if key not in seen:
                seen.add(key)
                extra = dict(role=role, **({"to": link["to"]} if link.get("to") else {}))
                inputs.append(graph.reads(rows[origin], name, **extra))
    return inputs


def material(row):
    """Fields of a record that a dependent relies on when it does not say which."""
    if row["type"] == "stage":
        names = [f for f in row["data"] if f not in ("sources",) and f not in model.SILENT]
    else:
        names = [f for f in model.TYPES[row["type"]]["fields"] if f not in model.SILENT]
    return names+["computed."+k for k in row.get("computed", {}) if k not in ("notes", "formula")]


def set_path(data, path, value):
    parts = path.split(".")
    for part in parts[:-1]:
        data[part] = dict(data.get(part) or {})
        data = data[part]
    data[parts[-1]] = value


# Wording edits ----------------------------------------------------------------

NEGATIONS = {"not", "no", "never", "none", "without", "cannot", "neither", "nor", "nobody", "nothing", "less"}
OPPOSITES = ("un", "in", "il", "im", "ir", "dis", "non", "de", "mis", "anti")


def wording_prints(old, data):
    """Keep fingerprints across a spelling fix. Refuse edits that could change the meaning."""
    require(old, "Only an existing record can have a wording edit")
    stable = kept_prints(old, data)
    for name in sorted(set(old["data"]) | set(data)):
        was, now = old["data"].get(name), data.get(name)
        if was == now or name in model.SILENT:
            continue
        problem = meaning_changed(was, now)
        require(not problem, f"{name}: {problem}. Record this as a correction so dependents are reviewed.")
        stable[name] = graph.print_of(old, name)
    return stable


def meaning_changed(was, now):
    """Why an edit is more than spelling, or None. Real words can still be confused, so a person decides."""
    if not (isinstance(was, str) and isinstance(now, str)):
        return "only text can have a wording edit"
    marks = r"[-+−]?\d+(?:[.,]\d+)*|[^\w\s.,;:!?'\"’‘“”()\-–—]"
    if re.findall(marks, was) != re.findall(marks, now):
        return "a number, unit or symbol changed"
    words = [re.findall(r"[^\W\d_]+", re.sub("n['’]t\\b", " not", t.casefold())) for t in (was, now)]
    if [w for w in words[0] if w in NEGATIONS] != [w for w in words[1] if w in NEGATIONS]:
        return "a negation changed"
    if len(words[0]) != len(words[1]):
        return "a word was added or removed"
    for a, b in zip(*words):
        if a != b and not same_word(a, b):
            return f"{a!r} became {b!r}"
    return None


def same_word(a, b):
    """A likely typo: same first letter and one slip, or two slips in a long word."""
    short, long = sorted((a, b), key=len)
    if a[0] != b[0] or any(long == prefix+short for prefix in OPPOSITES):
        return False
    return slips(a, b) <= (2 if len(short) > 7 else 1)


def slips(a, b):
    """Edit distance that counts two swapped neighbours as one slip."""
    grid = [[i+j if not i*j else 0 for j in range(len(b)+1)] for i in range(len(a)+1)]
    for i in range(1, len(a)+1):
        for j in range(1, len(b)+1):
            grid[i][j] = min(grid[i-1][j]+1, grid[i][j-1]+1, grid[i-1][j-1]+(a[i-1] != b[j-1]))
            if i > 1 and j > 1 and a[i-1] == b[j-2] and a[i-2] == b[j-1]:
                grid[i][j] = min(grid[i][j], grid[i-2][j-2]+1)
    return grid[-1][-1]


def kept_prints(old, data):
    return {k: v for k, v in (old or {}).get("stable", {}).items() if old["data"].get(k) == data.get(k)}


# Consequences -----------------------------------------------------------------

def settle(ch, today):
    """Recompute arithmetic that follows from the change. Judgements are left alone."""
    for key in graph.order(ch.rows):
        row = ch.rows[key]
        if row["op"] == "retract" or not is_automatic(row):
            continue
        data, inputs, moved = dict(row["data"]), [], False
        for link in row.get("inputs", ()):
            source = ch.rows[link["from"]]
            if link.get("to") and source["op"] != "retract" and graph.print_of(source, link["field"]) != link["print"]:
                fresh = graph.value(source, link["field"])
                if fresh is not None:
                    set_path(data, link["to"], fresh)
                    link, moved = dict(link, **graph.reads(source, link["field"])), True
            inputs.append(link)
        if moved:
            try:
                computed = compute(key, row["type"], data, ch.rows, today, inputs)
            except ValueError:
                continue  # Left stale, so a person sees that the new value does not fit.
            ch.put(key, row["type"], dict(keep_body(row), data=data, computed=computed, inputs=inputs), op="recompute")


def impact(before, after, assess_rows):
    """What a change does to every record: values that moved and states that flipped."""
    states = [assess_rows(rows) for rows in (before, after)]
    affected, unaffected = [], []
    for key in graph.order(after):
        row, old = after[key], before.get(key)
        was = states[0][key]["state"] if old else "new"
        now = states[1][key]["state"]
        moved = differences(old, row)
        if moved or was != now or (old and old["op"] != row["op"]):
            affected.append(dict(record=key, type=row["type"], title=title(row), before=was, after=now,
                                 fields=moved, reasons=states[1][key]["reasons"],
                                 recomputed=row["op"] == "recompute" and row is not old))
        else:
            unaffected.append(dict(record=key, title=title(row), state=now))
    return dict(affected=affected, unaffected=unaffected,
                reopened=[a["record"] for a in affected if a["after"] == "stale" and a["before"] == "current"],
                restored=[a["record"] for a in affected if a["after"] == "current" and a["before"] == "stale"])


def differences(old, new):
    found = []
    for part, prefix in (("data", ""), ("computed", "computed.")):
        a, b = (old or {}).get(part) or {}, new.get(part) or {}
        for name in [*a, *(n for n in b if n not in a)]:
            if a.get(name) != b.get(name):
                found.append(dict(field=prefix+name, was=graph.brief(a[name]) if name in a else None,
                                  now=graph.brief(b[name]) if name in b else None))
    was, now = evidence_text(old), evidence_text(new)
    if old and was != now:
        found.append(dict(field="evidence", was=was, now=now))
    return found


def evidence_text(row):
    """The evidence linked to a record, with its side, as one line."""
    sides = {(i["role"], i["from"]) for i in (row or {}).get("inputs", ()) if i.get("role") in ("supports", "contradicts")}
    return ", ".join(f"{role} {origin}" for role, origin in sorted(sides, key=lambda s: (s[0] != "supports", s[1]))) or None


NOUNS = dict(decide="Decision", spec="Build plan", verify="Test run", finance="Finances")


def title(row):
    data = row["data"]
    if row["type"] == "stage":
        return NOUNS.get(row["record"], row["record"].title())
    if row["type"] == "fact" and data.get("attribute"):
        return f"{data['subject']} · {data['attribute']}: {data['value']}"+(f" {data['unit']}" if data.get("unit") else "")
    if row["type"] == "run":
        return data["goal"][:160]
    if row["type"] == "share":
        return f"{data.get('record')} is shared with other projects"
    for name in ("title", "statement", "question", "hypothesis", "name", "participant", "lesson", "subject"):
        if data.get(name):
            return data[name]
    return f"{row['type'].title()} for {data.get('experiment') or data.get('target') or row['record']}"


# Rules for computed fields, one per record type --------------------------------

def _dataset(data, rows, today, old):
    require(isinstance(data["rows"], list) and data["rows"], "A dataset needs at least one row")
    for n, r in enumerate(data["rows"], 1):
        require(isinstance(r, dict) and set(r) == {"values", "excluded"} and isinstance(r["values"], dict)
                and set(r["values"]) <= set(data["columns"]), f"Row {n} does not match the columns")
        require(r["excluded"] is None or isinstance(r["excluded"], str) and r["excluded"].strip(),
                f"Row {n} needs a reason for being excluded")
        odd = next((c for c, v in r["values"].items() if not isinstance(v, str)), None)
        require(odd is None or old, f"Row {n}: write the value of {odd} as text, such as \"20\"")
    left_out = sum(r["excluded"] is not None for r in data["rows"])
    return dict(counted=len(data["rows"])-left_out, excluded=left_out)


def _assumption(data, rows, today, old):
    return dict(priority=data["impact"]*data["uncertainty"])


def _measurement(data, rows, today, old):
    plan = rows.get(data["experiment"])
    require(plan and plan["type"] == "experiment", f"{data['experiment']} is not an experiment")
    require(data["sample"] > 0, "No observations")
    return dict(verdict=stages.judge(plan["data"], data["value"], data["sample"], data["observed"]),
                timing=stages.timing(plan["computed"], data["observed"]), **stages.bound(plan["computed"]))


def _decision(data, rows, today, old):
    require(len(data["options"]) > 1, "Name at least two options, including the one you gave up")
    require(data["choice"] in data["options"], "The choice must be one of the options")
    require(old or data["revisit"] >= today.isoformat(), "The review date is in the past")
    return {}


def _source(data, rows, today, old):
    require(data["kind"] != "ai_generated" or data["quality"] in ("inferred", "synthetic"),
            "AI-generated material is not firsthand or reported evidence. Mark its quality inferred or synthetic.")
    return {}


def _approval(data, rows, today, old):
    require(version(rows, data["target"]) == data["content"],
            f"{data['target']} changed during the review. Read it again.")
    return {}


def _calculation(data, rows, today, old):
    return finance.calculate(data["formula"], data["inputs"])


RULES = dict(approval=_approval, calculation=_calculation, dataset=_dataset, assumption=_assumption, measurement=_measurement,
             decision=_decision, source=_source)
