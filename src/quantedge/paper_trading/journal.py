"""Single-session, append-only SQLite journal. One atomic batch per observation."""

import json
import os
import sqlite3
import stat
from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path


class JournalConflict(RuntimeError):
    """Divergent replay, stale writer or damaged history. Stop and investigate."""


@dataclass(frozen=True)
class Batch:
    key: str
    observation: dict
    events: list[dict]


def encode(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(previous, key, payload):
    return sha256(encode([previous, key, payload]).encode()).hexdigest()


class Journal:
    """Use a private local file per run. Never store credentials or transport data."""

    def __init__(self, path: Path, *, create: bool = False):
        if path.is_symlink():
            raise JournalConflict("Symlinked journal")
        self.path = path.absolute()
        if create:
            self.path.touch(mode=0o600, exist_ok=False)
            with closing(self._connect()) as db, db:
                db.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE batches (
                        seq INTEGER PRIMARY KEY, event_key TEXT NOT NULL UNIQUE,
                        payload TEXT NOT NULL, digest TEXT NOT NULL
                    );
                    CREATE TABLE checkpoint (
                        singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                        seq INTEGER NOT NULL, digest TEXT NOT NULL
                    );
                    INSERT INTO checkpoint VALUES (1, 0, '');
                    CREATE TRIGGER keep_updates BEFORE UPDATE ON batches
                        BEGIN SELECT RAISE(ABORT, 'immutable'); END;
                    CREATE TRIGGER keep_deletes BEFORE DELETE ON batches
                        BEGIN SELECT RAISE(ABORT, 'immutable'); END;
                    COMMIT;
                """)
        self.initial_batches = () if create else tuple(self.read())

    def _connect(self, *, readonly=False):
        # mode=rw prevents silent creation of a blank ledger during recovery.
        if self.path.exists():
            meta = self.path.lstat()
            if (not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1
                    or meta.st_uid != os.getuid() or meta.st_mode & 0o077):
                raise JournalConflict("Journal must be a private local file")
        mode = "ro" if readonly else "rw"
        db = sqlite3.connect(f"{self.path.as_uri()}?mode={mode}", uri=True)
        if not readonly:
            db.execute("PRAGMA synchronous=FULL")
        return db

    def read(self) -> list[Batch]:
        with closing(self._connect(readonly=True)) as db, db:
            db.execute("BEGIN")
            result = []
            previous = ""
            for seq, key, payload, digest in db.execute("SELECT * FROM batches ORDER BY seq"):
                if seq != len(result) + 1 or _digest(previous, key, payload) != digest:
                    raise JournalConflict("Invalid journal chain")
                result.append(Batch(key=key, **json.loads(payload)))
                previous = digest
            if db.execute("SELECT seq,digest FROM checkpoint").fetchall() != [(len(result), previous)]:
                raise JournalConflict("Invalid recovery checkpoint")
            return result

    def append(self, batch: Batch, *, expected: int) -> bool:
        payload = encode(dict(observation=batch.observation, events=batch.events))
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT payload FROM batches WHERE event_key=?", (batch.key,)).fetchone()
            if old:
                if old != (payload,):
                    raise JournalConflict("Conflicting duplicate")
                return False
            head = db.execute("SELECT seq,digest FROM checkpoint").fetchone()
            if not head or head[0] != expected:
                raise JournalConflict("Stale writer, reopen journal")
            digest = _digest(head[1], batch.key, payload)
            db.execute("INSERT INTO batches VALUES (?,?,?,?)",
                       (expected + 1, batch.key, payload, digest))
            db.execute("UPDATE checkpoint SET seq=?, digest=?", (expected + 1, digest))
            return True
