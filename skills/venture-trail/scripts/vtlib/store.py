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


def utcnow():
    return dt.datetime.now(dt.timezone.utc)


def slugify(name):
    return re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")


class Ledger:
    """One database file, viewed through one selected project."""

    def __init__(self, path, project=None, clock=utcnow):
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


def _statements(script):
    part = ""
    for line in script.splitlines(True):
        part += line
        if sqlite3.complete_statement(part):
            yield part
            part = ""
