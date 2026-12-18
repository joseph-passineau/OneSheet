"""Read and write probe recordings as JSON Lines."""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

RECEIVER_NAMESPACE = "urn:x-cast:com.google.cast.receiver"
MEDIA_NAMESPACE = "urn:x-cast:com.google.cast.media"


class Kind(StrEnum):
    """The kinds of entry a recording can hold."""

    START = "start"
    PLAYER = "player"
    CONNECTION = "connection"
    MESSAGE = "message"
    NOTE = "note"
    ERROR = "error"


@dataclass(frozen=True)
class Entry:
    """One recorded event."""

    time: datetime
    kind: Kind
    player: str | None
    data: dict[str, Any]


class RecordingReadError(ValueError):
    """A recording line could not be read."""


def _entry_to_json(entry: Entry) -> str:
    return json.dumps(
        {
            "time": entry.time.isoformat(),
            "kind": entry.kind.value,
            "player": entry.player,
            "data": entry.data,
        },
        ensure_ascii=False,
    )


def _entry_from_json(line: str) -> Entry:
    raw: Any = json.loads(line)
    if not isinstance(raw, dict):
        raise ValueError("line is not a JSON object")
    parsed_time = datetime.fromisoformat(raw["time"])
    if parsed_time.tzinfo is None:
        raise ValueError("time is not timezone-aware")
    player = raw["player"]
    if player is not None and not isinstance(player, str):
        raise ValueError("player must be text or null")
    data = raw["data"]
    if not isinstance(data, dict):
        raise ValueError("data must be an object")
    return Entry(
        time=parsed_time,
        kind=Kind(raw["kind"]),
        player=player,
        data=data,
    )


class RecordingWriter:
    """Append entries to a recording file immediately."""

    def __init__(self, path: Path) -> None:
        self._file = path.open("a", encoding="utf-8")
        self._lock = threading.Lock()
        self._closed = False

    def write(self, entry: Entry) -> None:
        """Write one entry and flush it to disk."""
        with self._lock:
            if self._closed:
                return
            line = _entry_to_json(entry) + "\n"
            self._file.write(line)
            self._file.flush()
            os.fsync(self._file.fileno())

    def close(self) -> None:
        """Close the recording file."""
        with self._lock:
            if self._closed:
                return
            self._file.close()
            self._closed = True

    def __enter__(self) -> RecordingWriter:
        return self

    def __exit__(self, *_exc_info: object) -> None:
        self.close()


def read_recording(path: Path) -> list[Entry]:
    """Read all entries, skipping a damaged last line."""
    entries: list[Entry] = []
    lines = path.read_bytes().split(b"\n")
    for number, raw_line in enumerate(lines, start=1):
        try:
            entries.append(_entry_from_json(raw_line.decode("utf-8")))
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
            if number == len(lines):
                break
            raise RecordingReadError(f"line {number}: {error}") from error
    return entries
