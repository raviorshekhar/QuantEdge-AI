"""Read-only economics-free playback of an explicitly selected local IST day."""

from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path
from threading import Lock
from zoneinfo import ZoneInfo

from quantedge.market_data.parquet_store import read_candles


class History:
    actions = frozenset({"TICK", "STEP", "FAST", "FINISH", "RESET", "RELOAD"})

    def __init__(self, path: Path, day: date, directory: Path):
        tz = ZoneInfo("Asia/Kolkata")
        self.bars = sorted((bar for bar in read_candles(path)
                            if bar.open_time.astimezone(tz).date() == day), key=lambda b: b.open_time)
        if not self.bars or len({bar.instrument_id for bar in self.bars}) != 1:
            raise ValueError("Select a nonempty, single-contract IST date")
        first = self.bars[0].open_time
        if first.second or first.microsecond or any(
            bar.open_time != first + timedelta(minutes=i) or bar.volume is None
            for i, bar in enumerate(self.bars)
        ):
            raise ValueError("Historical input requires a complete contiguous minute grid")
        digest = sha256()
        for bar in self.bars:
            digest.update(bar.model_dump_json().encode())
        self.cursor = directory / (digest.hexdigest() + ".cursor")
        self.lock = Lock()
        self.index = self._restore()
        self.revision = 0

    def _restore(self):
        index = int(self.cursor.read_text()) if self.cursor.exists() else 1
        if not 1 <= index <= len(self.bars):
            raise ValueError("Invalid saved replay cursor")
        return index

    def apply(self, action, revision, signal_id):
        with self.lock:
            if revision != self.revision or signal_id is not None or action not in self.actions:
                return None
            if action == "RELOAD":
                index = self._restore()
            elif action == "RESET":
                index = 1
            else:
                jumps = {"STEP": 1, "TICK": 1, "FAST": 30, "FINISH": len(self.bars)}
                index = min(len(self.bars), self.index + jumps[action])
            from tempfile import NamedTemporaryFile
            with NamedTemporaryFile(dir=self.cursor.parent, delete=False) as fp:
                fp.write(str(index).encode())
            Path(fp.name).replace(self.cursor)
            self.index = index
            self.revision += 1
            return self._read()

    def read(self):
        with self.lock:
            return self._read()

    def _read(self):
        last = self.bars[self.index - 1]
        return dict(historical=True, demo=False, revision=self.revision, total=len(self.bars),
                    now=last.close_time, source="Historical replay · local data · prices only",
                    health=dict(status="HISTORICAL", fresh=False, price=last.close,
                                last_received=last.close_time),
                    candles=[b.model_dump(mode="json") for b in self.bars[:self.index]],
                    recovery="Saved cursor")
