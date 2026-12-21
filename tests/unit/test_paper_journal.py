"""Synthetic persistence probes. No market or account data."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from quantedge.paper_trading.journal import Batch, Journal, JournalConflict


def test_duplicate_restart_and_immutable_events(tmp_path):
    path = tmp_path / "session.sqlite"
    journal = Journal(path, create=True)
    batch = Batch("one", {"id": 1}, [{"type": "signal"}])
    assert journal.append(batch, expected=0)
    assert not Journal(path).append(batch, expected=0)
    with pytest.raises(JournalConflict):
        journal.append(Batch("one", {}, []), expected=1)
    with pytest.raises(JournalConflict):
        journal.append(Batch("two", {}, []), expected=0)
    with closing(sqlite3.connect(path)) as db, db:
        for sql in ("UPDATE batches SET digest=''", "DELETE FROM batches"):
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(sql)
    assert Journal(path).read() == [batch]
    with pytest.raises(FileExistsError):
        Journal(path, create=True)


def test_checkpoint_failure_rolls_back_whole_fill(tmp_path):
    path = tmp_path / "test.sqlite"
    j = Journal(path, create=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TRIGGER crash BEFORE UPDATE ON checkpoint
                      BEGIN SELECT RAISE(ABORT, 'crash'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        j.append(Batch("fill", {}, [{"order": 1}, {"fill": 1}]), expected=0)
    assert j.read() == []
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DROP TRIGGER crash")
        db.execute("UPDATE checkpoint SET seq=9")
    with pytest.raises(JournalConflict):
        Journal(path)


def test_two_writers_same_observation(tmp_path):
    journal = Journal(tmp_path / "concurrent.db", create=True)
    def write(_):
        return journal.append(Batch("open", {}, []), expected=0)
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(write, range(2))) == [False, True]
    assert len(journal.read()) == 1


def test_missing_file_never_creates_fresh_account(tmp_path):
    with pytest.raises(sqlite3.OperationalError):
        Journal(tmp_path / "absent.sqlite")


def test_private_recovery_target(tmp_path):
    path = tmp_path / "private.db"
    run = Journal(path, create=True)
    link = tmp_path / "redirect.db"
    link.symlink_to(path)
    with pytest.raises(JournalConflict):
        Journal(link)
    path.chmod(0o644)
    with pytest.raises(JournalConflict):
        run.read()
