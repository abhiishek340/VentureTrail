"""Append-only project ledger on SQLite.

A project holds records. A record has immutable revisions. Every write belongs
to one change, which either lands completely or not at all.
"""
import datetime as dt
import difflib
import json
import os
import re
import sqlite3
import uuid
from pathlib import Path

from . import stages
from .values import dumps, is_text, require, sha

SCHEMA = 2
APP_ID = 0x56545231  # "VTR1": lets us refuse an unrelated SQLite file.

TABLES = """
CREATE TABLE projects(
  id TEXT PRIMARY KEY, slug TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
  path TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE changes(
  id INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
  at TEXT NOT NULL, kind TEXT NOT NULL, reason TEXT NOT NULL, actor TEXT NOT NULL,
  request TEXT, request_sha TEXT, undoes INTEGER REFERENCES changes(id),
  UNIQUE(project, request));
CREATE TABLE revisions(
  id INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
  record TEXT NOT NULL, type TEXT NOT NULL, rev INTEGER NOT NULL,
  change INTEGER NOT NULL REFERENCES changes(id), op TEXT NOT NULL,
  body TEXT NOT NULL, recorded TEXT NOT NULL, prev TEXT NOT NULL, sha TEXT NOT NULL,
  UNIQUE(project, record, rev));
CREATE INDEX revisions_by_project ON revisions(project, record, rev);
CREATE TRIGGER revisions_no_update BEFORE UPDATE ON revisions
  BEGIN SELECT RAISE(ABORT, 'Revisions are immutable'); END;
CREATE TRIGGER revisions_no_delete BEFORE DELETE ON revisions
  BEGIN SELECT RAISE(ABORT, 'Revisions are immutable'); END;
CREATE TRIGGER changes_no_update BEFORE UPDATE ON changes
  BEGIN SELECT RAISE(ABORT, 'Changes are immutable'); END;
CREATE TRIGGER changes_no_delete BEFORE DELETE ON changes
  BEGIN SELECT RAISE(ABORT, 'Changes are immutable'); END;
"""


def now():
    """The time here, with its distance from UTC. Days are then the days of the person, not those of London."""
    return dt.datetime.now(dt.timezone.utc).astimezone()


def slugify(name):
    return re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")


class Ledger:
    """One database file, viewed through one selected project."""

    def __init__(self, path, project=None, clock=now):
        self.path = str(path)
        self.clock = clock
        self.wanted = project
        self.db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        self.db.execute("PRAGMA foreign_keys=ON")
        try:
            self._prepare()
        except BaseException:
            self.db.close()
            raise

    def _prepare(self):
        tables = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        app = self.db.execute("PRAGMA application_id").fetchone()[0]
        if not tables:
            self._create()
            return
        require(app == APP_ID, f"{self.path} is not a VentureTrail database")
        require(version <= SCHEMA, f"{self.path} uses schema {version}. This version reads up to "
                                   f"{SCHEMA}. Upgrade VentureTrail before opening it.")
        require(version == SCHEMA, f"{self.path} uses unsupported schema {version}")

    def _create(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            for statement in _statements(TABLES):
                self.db.execute(statement)
            self.db.execute(f"PRAGMA user_version={SCHEMA}")
            self.db.execute(f"PRAGMA application_id={APP_ID}")
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        if self.path != ":memory:":
            os.chmod(self.path, 0o600)

    def close(self):
        self.db.close()

    def today(self):
        return self.clock().date()

    # Projects ---------------------------------------------------------------

    def projects(self):
        rows = self.db.execute("SELECT id, slug, name, path, created FROM projects ORDER BY created, id")
        return [dict(zip(("id", "slug", "name", "path", "created"), r)) for r in rows]

    def create_project(self, name, path="new-idea"):
        require(is_text(name) and slugify(name), "Give the project a name with letters or digits")
        slug = slugify(name)
        clash = next((p for p in self.projects() if p["slug"] == slug), None)
        require(not clash, f"A project called {clash['name']!r} already uses the short name {slug!r}. "
                           "Choose a more distinct name." if clash else "")
        project = dict(id=uuid.uuid4().hex, slug=slug, name=name.strip(), path=path,
                       created=self.clock().isoformat())
        self.db.execute("INSERT INTO projects(id, slug, name, path, created) VALUES(:id,:slug,:name,:path,:created)",
                        project)
        return project

    def project(self):
        """The selected project, or None when the file has no project yet."""
        found = self.projects()
        if self.wanted:
            match = next((p for p in found if self.wanted in (p["slug"], p["id"])), None)
            if not match:
                near = difflib.get_close_matches(self.wanted, [p["slug"] for p in found], 3, 0.5)
                hint = "Did you mean " + " or ".join(near) + "?" if near else "Run `projects` to list them."
                raise ValueError(f"No project {self.wanted!r}. {hint}")
            return match
        require(len(found) < 2, "This file holds several projects. Choose one with --project: "
                                + ", ".join(p["slug"] for p in found))
        return found[0] if found else None

    # Reading ----------------------------------------------------------------

    def rows(self, as_of=None):
        """Latest revision of every record, oldest record first.

        With as_of (a date), only revisions recorded by the end of that day are
        visible, by the calendar where they were recorded, so later knowledge
        cannot leak into the view.
        """
        project = self.project()
        if not project:
            return {}
        end = (as_of+dt.timedelta(days=1)).isoformat() if as_of else "9999"
        query = ("SELECT r.id, r.record, r.type, r.rev, r.change, r.op, r.body, r.recorded FROM revisions r JOIN "
                 "(SELECT MAX(id) AS last, MIN(id) AS first FROM revisions WHERE project=? AND recorded<? GROUP BY record) m "
                 "ON r.id=m.last ORDER BY m.first")
        rows = {r[1]: _row(r) for r in self.db.execute(query, (project["id"], end))}
        return stages.inherit(rows, lambda record: [r for r in self._revisions(project["id"], record) if r["recorded"] < end])

    def history(self, record=None):
        project = self.project()
        return list(self._revisions(project["id"], record)) if project else []

    def _revisions(self, project_id, record=None):
        query = ("SELECT id, record, type, rev, change, op, body, recorded FROM revisions "
                 f"WHERE project=?{'' if record is None else ' AND record=?'} ORDER BY id")
        for r in self.db.execute(query, (project_id, *(() if record is None else (record,)))):
            yield _row(r)

    def changes(self):
        project = self.project()
        names = ("id", "at", "kind", "reason", "actor", "request", "undoes")
        query = "SELECT id, at, kind, reason, actor, request, undoes FROM changes WHERE project=? ORDER BY id"
        return [dict(zip(names, r)) for r in self.db.execute(query, (project["id"],))] if project else []

    # Writing ----------------------------------------------------------------

    def change(self, reason, kind="edit", actor="operator", request=None, payload=None,
               undoes=None, preview=False):
        return Change(self, reason, kind, actor, request, payload, undoes, preview)


class Change:
    """One atomic group of revisions. Use as a context manager.

    A request key makes a retry safe: the same key and payload returns the
    first result (`replayed` is True and the body should be skipped), while the
    same key with a different payload is an error. A preview always rolls back.
    """

    def __init__(self, ledger, reason, kind, actor, request, payload, undoes, preview):
        require(is_text(reason), "Give a reason for the change")
        require(is_text(actor), "Say who is making the change")
        self.ledger, self.preview, self.replayed = ledger, preview, False
        self.meta = dict(kind=kind, reason=reason.strip(), actor=actor.strip(), request=request, undoes=undoes,
                         request_sha=sha(dumps(payload)) if request else None)
        self.id = self.seal = None
        self.touched = []

    def __enter__(self):
        ledger = self.ledger
        ledger.db.execute("BEGIN IMMEDIATE")
        try:
            project = ledger.project() or ledger.create_project(ledger.wanted or "default")
            self.project = project["id"]
            self.at = ledger.clock().isoformat()
            if self.meta["request"]:
                seen = ledger.db.execute("SELECT id, request_sha FROM changes WHERE project=? AND request=?",
                                         (self.project, self.meta["request"])).fetchone()
                if seen:
                    require(seen[1] == self.meta["request_sha"],
                            f"Request key {self.meta['request']!r} was already used for a different change")
                    self.id, self.replayed = seen[0], True
                    return self
            self.id = ledger.db.execute(
                "INSERT INTO changes(project, at, kind, reason, actor, request, request_sha, undoes) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (self.project, self.at, self.meta["kind"], self.meta["reason"], self.meta["actor"],
                 self.meta["request"], self.meta["request_sha"], self.meta["undoes"])).lastrowid
            self.rows = ledger.rows()
        except BaseException:
            ledger.db.execute("ROLLBACK")
            raise
        return self

    def put(self, record, type_, body, op="set", expect=None):
        """Append a revision. `expect` is the revision id the caller last read."""
        old = self.rows.get(record)
        if expect is not None:
            require((old["id"] if old else 0) == expect,
                    f"{record} changed since you read it. Review the current version and try again.")
        require(not old or old["type"] == type_, f"{record} is a {old['type'] if old else ''}, not a {type_}")
        if self.seal is None:  # Read once. This change holds the write lock, so nobody else can add one.
            last = self.ledger.db.execute("SELECT sha FROM revisions WHERE id=(SELECT MAX(id) FROM revisions WHERE project=?)",
                                          (self.project,)).fetchone()
            self.seal = last[0] if last else ""
        prev = self.seal
        rev = old["rev"]+1 if old else 1
        text = dumps(body)
        self.seal = digest = seal(self.project, record, type_, rev, self.id, op, text, self.at, prev)
        id_ = self.ledger.db.execute(
            "INSERT INTO revisions(project, record, type, rev, change, op, body, recorded, prev, sha) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (self.project, record, type_, rev, self.id, op, text, self.at, prev, digest)).lastrowid
        row = dict(id=id_, record=record, type=type_, rev=rev, change=self.id, op=op, recorded=self.at)
        row.update(json.loads(text))
        self.rows[record] = row
        if record not in self.touched:
            self.touched.append(record)
        return row

    def __exit__(self, kind, value, trace):
        keep = kind is None and not self.preview and self.touched
        self.ledger.db.execute("COMMIT" if keep else "ROLLBACK")
        return False


def _row(found):
    row = dict(zip(("id", "record", "type", "rev", "change", "op"), found))
    row.update(json.loads(found[6]), recorded=found[7])
    return row


def seal(*parts):
    """Hash a revision together with the previous seal, so edits and gaps show."""
    return sha(dumps(list(parts)))


def _statements(script):
    part = ""
    for line in script.splitlines(True):
        part += line
        if sqlite3.complete_statement(part):
            yield part
            part = ""
