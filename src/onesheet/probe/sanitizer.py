"""Replace private values in a recording with numbered placeholders."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from onesheet.probe.recording import Entry, Kind

ALLOWED_PAYLOAD_KEYS = frozenset(
    {
        "type",
        "requestId",
        "playerState",
        "idleReason",
        "currentTime",
        "duration",
        "playbackRate",
        "streamType",
        "contentType",
        "metadataType",
        "season",
        "episode",
        "mediaSessionId",
        "supportedMediaCommands",
        "appId",
        "displayName",
        "isIdleScreen",
        "isActiveInput",
        "isStandBy",
    }
)
ALLOWED_NAMESPACE_PREFIX = "urn:x-cast:com.google.cast."
CUSTOM_DATA_KEY = "customData"
SHIFTED_START = datetime(2000, 1, 1, tzinfo=UTC)


class _Sanitizer:
    def __init__(self) -> None:
        self._texts: dict[str, str] = {}
        self._players: dict[str, str] = {}

    def text(self, value: str) -> str:
        replacement = self._texts.get(value)
        if replacement is None:
            replacement = f"text-{len(self._texts) + 1}"
            self._texts[value] = replacement
        return replacement

    def player(self, value: str) -> str:
        replacement = self._players.get(value)
        if replacement is None:
            number = len(self._players) + 1
            replacement = f"00000000-0000-0000-0000-{number:012d}"
            self._players[value] = replacement
        return replacement

    def plain(self, value: Any) -> Any:
        return self.payload_value(value, allowed=False)

    def payload_value(self, value: Any, *, allowed: bool) -> Any:
        if value is None or isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return value if allowed else 0
        if isinstance(value, str):
            return value if allowed else self.text(value)
        if isinstance(value, list):
            return [self.payload_value(item, allowed=False) for item in value]
        if isinstance(value, dict):
            return {
                key: self.payload_value(child, allowed=key in ALLOWED_PAYLOAD_KEYS)
                for key, child in value.items()
                if key != CUSTOM_DATA_KEY
            }
        return value

    def namespace(self, value: Any) -> Any:
        if isinstance(value, str) and value.startswith(ALLOWED_NAMESPACE_PREFIX):
            return value
        return self.plain(value)

    def message_data(self, data: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        if "namespace" in data:
            result["namespace"] = self.namespace(data["namespace"])
        if "payload" in data:
            result["payload"] = self.payload_value(data["payload"], allowed=False)
        return result

    def player_data(self, data: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        if "name" in data:
            result["name"] = self.plain(data["name"])
        for key in ("model", "manufacturer", "cast_type"):
            if key in data:
                result[key] = data[key]
        return result

    def start_data(self, data: dict[str, Any]) -> dict[str, Any]:
        return {
            key: self.plain(data[key]) for key in ("version", "python", "system") if key in data
        }

    def text_data(self, data: dict[str, Any]) -> dict[str, Any]:
        return {"text": self.plain(data["text"])} if "text" in data else {}

    def data(self, kind: Kind, data: dict[str, Any]) -> dict[str, Any]:
        if kind is Kind.MESSAGE:
            return self.message_data(data)
        if kind is Kind.PLAYER:
            return self.player_data(data)
        if kind is Kind.START:
            return self.start_data(data)
        if kind is Kind.CONNECTION:
            return {"status": self.plain(data["status"])} if "status" in data else {}
        return self.text_data(data)


def sanitize(entries: list[Entry]) -> list[Entry]:
    """Return new entries with private values replaced."""
    if not entries:
        return []
    sanitizer = _Sanitizer()
    first_time = entries[0].time
    return [
        Entry(
            time=SHIFTED_START + (entry.time - first_time),
            kind=entry.kind,
            player=None if entry.player is None else sanitizer.player(entry.player),
            data=sanitizer.data(entry.kind, entry.data),
        )
        for entry in entries
    ]
