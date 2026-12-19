"""Keep recent raw player data in memory and build a report archive."""

from __future__ import annotations

import json
import platform
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from onesheet.cast.entries import Entry, Kind
from onesheet.cast.messages import as_dict, media_for_item, text
from onesheet.history import History
from onesheet.poster_store import PosterStore, poster_filename
from onesheet.settings import PinSettings, SettingsStore

MAX_MESSAGE_BYTES = 100 * 1024
UNKNOWN_PLAYER_NAME = "A player"
UNSAFE_REPORT_MESSAGE = "The report could not be made safely."
DEVICE_MODEL_PATH = Path("/proc/device-tree/model")
RECEIVER_STATUS = "RECEIVER_STATUS"
MEDIA_STATUS = "MEDIA_STATUS"
_UNCHANGED = object()


@dataclass
class _PlayerDiagnostic:
    id: str
    name: str | None = None
    app: str | None = None
    last_message_at: datetime | None = None
    title_reported: bool = False
    messages: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class PlayerDiagnosticView:
    id: str
    name: str
    app: str | None
    seconds_since_message: int | None
    title_reported: bool
    messages: tuple[tuple[str, str], ...]

    def to_report(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "app": self.app,
            "last_message_seconds_ago": self.seconds_since_message,
            "title_reported": self.title_reported,
            "messages": [
                {"type": message_type, "text": message_text}
                for message_type, message_text in self.messages
            ],
        }


class UnsafeReportError(RuntimeError):
    """Raised when an archive contains a secret and must not be sent."""


def _raw_text(payload: object) -> str:
    try:
        encoded_text = json.dumps(payload, ensure_ascii=False, indent=2)
    except (TypeError, ValueError):
        encoded_text = str(payload)
    encoded = encoded_text.encode("utf-8")
    if len(encoded) <= MAX_MESSAGE_BYTES:
        return encoded_text
    return encoded[:MAX_MESSAGE_BYTES].decode("utf-8", errors="ignore")


def _message_type(namespace: str, payload: object) -> str:
    data = as_dict(payload)
    if data is not None:
        label = text(data.get("type"))
        if label is not None:
            return label
    return namespace or "message"


def _receiver_app(payload: object) -> object:
    data = as_dict(payload)
    if data is None or data.get("type") != RECEIVER_STATUS:
        return _UNCHANGED
    status = as_dict(data.get("status"))
    applications = status.get("applications") if status is not None else None
    if not isinstance(applications, list):
        return None
    for raw_app in applications:
        app = as_dict(raw_app)
        if app is None or app.get("isIdleScreen") is True:
            continue
        name = text(app.get("displayName"))
        if name is not None:
            return name
    return None


def _title_reported(payload: object) -> object:
    data = as_dict(payload)
    if data is None or data.get("type") != MEDIA_STATUS:
        return _UNCHANGED
    items = data.get("status")
    if not isinstance(items, list):
        return False
    for raw_item in items:
        item = as_dict(raw_item)
        if item is None:
            continue
        media = media_for_item(item)
        metadata = as_dict(media.get("metadata")) if media is not None else None
        if metadata is None:
            continue
        if text(metadata.get("title")) is not None or text(metadata.get("seriesTitle")) is not None:
            return True
    return False


class Diagnostics:
    """Remember the last raw message of each type for every known player."""

    def __init__(self) -> None:
        self._players: dict[str, _PlayerDiagnostic] = {}

    def handle(self, entry: Entry) -> None:
        """Learn one player entry, message or connection without keeping its history."""
        if entry.player is None:
            return
        player = self._players.get(entry.player)
        if player is None:
            player = _PlayerDiagnostic(id=entry.player)
            self._players[entry.player] = player
        if entry.kind is Kind.PLAYER:
            name = text(entry.data.get("name"))
            if name is not None:
                player.name = name
            return
        if entry.kind is not Kind.MESSAGE:
            return
        namespace = entry.data.get("namespace")
        namespace_text = namespace if isinstance(namespace, str) else ""
        payload = entry.data.get("payload")
        player.last_message_at = entry.time
        app = _receiver_app(payload)
        if app is not _UNCHANGED:
            player.app = app if isinstance(app, str) else None
        reported = _title_reported(payload)
        if reported is not _UNCHANGED:
            player.title_reported = bool(reported)
        message_type = _message_type(namespace_text, payload)
        player.messages[message_type] = _raw_text(payload)

    def views(self, now: datetime) -> list[PlayerDiagnosticView]:
        """Return every known player sorted by name, with the latest raw data."""
        result: list[PlayerDiagnosticView] = []
        for player in sorted(
            self._players.values(),
            key=lambda item: ((item.name or UNKNOWN_PLAYER_NAME).casefold(), item.id),
        ):
            elapsed = (
                None
                if player.last_message_at is None
                else max(0, int((now - player.last_message_at).total_seconds()))
            )
            result.append(
                PlayerDiagnosticView(
                    id=player.id,
                    name=player.name or UNKNOWN_PLAYER_NAME,
                    app=player.app,
                    seconds_since_message=elapsed,
                    title_reported=player.title_reported,
                    messages=tuple(sorted(player.messages.items())),
                )
            )
        return result


def device_model(path: Path | None = None) -> str | None:
    """Read the device model when the system file exists."""
    model_path = DEVICE_MODEL_PATH if path is None else path
    try:
        content = model_path.read_bytes().decode("utf-8", errors="ignore").strip("\x00 \r\n\t")
    except OSError:
        return None
    return content or None


def poster_stats(store: PosterStore) -> tuple[int, int]:
    """Return the number and total size of the stored posters."""
    folder = store.folder
    if not folder.is_dir():
        return 0, 0
    count = 0
    total = 0
    for item in folder.iterdir():
        if not item.is_file() or poster_filename(f"/{item.name}") is None:
            continue
        try:
            total += item.stat().st_size
        except OSError:
            continue
        count += 1
    return count, total


@dataclass(frozen=True)
class ReportContext:
    app_version: str
    started_at: datetime
    clock: Callable[[], datetime]
    settings_store: SettingsStore
    history: History
    poster_store: PosterStore
    diagnostics: Diagnostics
    token: str | None
    pin: PinSettings | None


def build_report(context: ReportContext) -> dict[str, object]:
    """Build report.json before the archive is written in a daemon thread."""
    now = context.clock()
    report: dict[str, object] = {
        "app_version": context.app_version,
        "python_version": platform.python_version(),
        "system": platform.platform(),
        "time_since_start_seconds": max(0, int((now - context.started_at).total_seconds())),
        "settings": context.settings_store.settings.model_dump(mode="json"),
        "players": [view.to_report() for view in context.diagnostics.views(now)],
        "history_titles": len(context.history.titles()),
    }
    model = device_model()
    if model is not None:
        report["device_model"] = model
    count, size = poster_stats(context.poster_store)
    report["posters"] = {"count": count, "bytes": size}
    return report
