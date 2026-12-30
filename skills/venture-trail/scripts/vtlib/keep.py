"""Keeping data safe: integrity checks, backup and restore."""
import os
import sqlite3
from pathlib import Path

from .store import Ledger, seal
from .values import require


def verify(ledger):
    """Recompute every seal. Returns counts, raises on damage.

    This finds accidental damage and casual edits. Someone who can rewrite the
    whole file can also recompute the seals, so it does not prove authorship.
    """
    result = ledger.db.execute("PRAGMA integrity_check").fetchone()[0]
    require(result == "ok", f"SQLite reports damage: {result}")
    require(not ledger.db.execute("PRAGMA foreign_key_check").fetchall(), "A revision refers to a missing change")
    count = 0
    for project in ledger.projects():
        prev, revs = "", {}
        query = ("SELECT record, type, rev, change, op, body, recorded, prev, sha FROM revisions "
                 "WHERE project=? ORDER BY id")
        for record, type_, rev, change, op, body, at, stored_prev, stored in ledger.db.execute(query, (project["id"],)):
            where = f"{project['slug']}: {record} revision {rev}"
            require(rev == revs.get(record, 0)+1, f"{where} is out of sequence")
            require(stored_prev == prev, f"{where} does not follow the revision before it")
            require(seal(project["id"], record, type_, rev, change, op, body, at, prev) == stored,
                    f"{where} was altered outside VentureTrail")
            prev, revs[record] = stored, rev
            count += 1
    return dict(projects=len(ledger.projects()), revisions=count)


def backup(source, target):
    """Copy a database, including one in use, and check the copy before naming it."""
    target = Path(target)
    require(Path(source).is_file(), f"No database at {source}")
    require(not target.exists(), f"{target} already exists. Choose another name.")
    require(target.parent.is_dir(), f"No folder {target.parent}")
    partial = target.with_name(target.name+".partial")
    require(not partial.exists(), f"Remove the unfinished {partial} first")
    try:
        os.close(os.open(partial, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        reader, writer = sqlite3.connect(str(source)), sqlite3.connect(str(partial))
        try:
            reader.backup(writer)
        finally:
            writer.close()
            reader.close()
        counts = check(partial)
        os.replace(partial, target)
    finally:
        if partial.exists():
            partial.unlink()
    return counts


def check(path):
    ledger = Ledger(path)
    try:
        return verify(ledger)
    finally:
        ledger.close()


def restore(source, target):
    """Replace a database with a verified backup. The replaced file is kept beside it."""
    source, target = Path(source), Path(target)
    require(source.is_file(), f"No backup at {source}")
    require(not target.exists() or not target.samefile(source), "The backup and the database are the same file")
    check(source)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    kept = None
    fresh = target.with_name(target.name+".incoming")
    if fresh.exists():
        fresh.unlink()
    counts = backup(source, fresh)
    if target.exists():
        kept = free_name(target, "before-restore")
        os.replace(target, kept)
    os.replace(fresh, target)
    return dict(counts, kept=str(kept) if kept else None)


def free_name(path, tag):
    for n in range(1, 1000):
        name = path.with_name(f"{path.name}.{tag}-{n}")
        if not name.exists():
            return name
    raise ValueError(f"Too many saved copies beside {path}")
