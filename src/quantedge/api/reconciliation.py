"""Private evidence for completed-minute checks. Never serialize provider data."""

from dataclasses import asdict, dataclass
from datetime import datetime
from enum import StrEnum
import json
import os
from pathlib import Path
from secrets import token_hex
from contextlib import contextmanager


class Outcome(StrEnum):
    WRITE_FAILED = "EVIDENCE_WRITE_FAILED"
    VERIFIED = "VERIFIED"
    PENDING = "PENDING_HISTORY"
    OVERDUE = "HISTORY_OVERDUE"
    INCOMPLETE = "INCOMPLETE_HISTORY"
    UNAVAILABLE = "HISTORY_UNAVAILABLE"
    TIMEOUT = "HISTORY_TIMEOUT"
    DENIED = "HISTORY_DENIED"
    INVALID = "INVALID_HISTORY_PAYLOAD"
    BINDING = "INVALID_HISTORY_BINDING"
    OFF_GRID = "MISALIGNED_MINUTE"
    DUPLICATE = "DUPLICATE_MINUTE"
    NO_VOLUME = "MISSING_VOLUME"
    REVISION = "CONFLICTING_MINUTE"


@dataclass(frozen=True, slots=True)
class HistoryCheck:
    outcome: Outcome
    requested_at: datetime | None
    checked_at: datetime
    expected: int | None = None
    rest_eligible: int | None = None
    merged: int = 0
    missing: int | None = None
    first_missing: datetime | None = None
    last_missing: datetime | None = None
    latest_rest_open: datetime | None = None
    outside_session: int | None = None
    not_closed: int | None = None
    offending_open: datetime | None = None
    pending_open: datetime | None = None
    pending_deadline: datetime | None = None
    verified_through: datetime | None = None

    # Private transport diagnostics only. No raw URLs, headers or market payload.
    sent_at: datetime | None = None
    headers_at: datetime | None = None
    body_at: datetime | None = None
    cache_age_seconds: int | None = None
    server_date: datetime | None = None
    elapsed_us: int | None = None

    def fields(self):
        values = asdict(self)
        values["outcome"] = self.outcome.value
        if self.requested_at and self.expected:
            # Session minutes start at :00. Report dispatch offset, never infer publication time.
            values["request_offset_us"] = self.requested_at.second * 1_000_000 + self.requested_at.microsecond
        return {key: value.isoformat() if isinstance(value, datetime) else value
                for key, value in values.items()}


@contextmanager
def private_recorder(directory: Path):
    """Pin the private directory and exclusive file before any connection."""
    parent = directory.parent
    parent.mkdir(mode=0o700, exist_ok=True)
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    root = os.open(parent, flags)
    try:
        info = os.fstat(root)
        if info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise PermissionError("Unsafe evidence parent")
        try:
            os.mkdir(directory.name, 0o700, dir_fd=root)
        except FileExistsError:
            pass
        folder = os.open(directory.name, flags, dir_fd=root)
    finally:
        os.close(root)
    try:
        info = os.fstat(folder)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError("Unsafe reconciliation evidence directory")
        name = f"history-{token_hex(16)}.jsonl"
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=folder)
    finally:
        os.close(folder)

    with os.fdopen(fd, "a") as stream:
        def record(check: HistoryCheck):
            stream.write(json.dumps(check.fields(), allow_nan=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())

        yield record
