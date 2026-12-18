"""The entries a title source records."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any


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
