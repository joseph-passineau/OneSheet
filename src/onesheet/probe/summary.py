"""Summarize recordings by note, player and app."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from onesheet.probe.recording import Entry, Kind

NO_NOTE = "(no note)"
NO_TITLE = "none"
NO_SERIES = ""
RECEIVER_NAMESPACE = "urn:x-cast:com.google.cast.receiver"
MEDIA_NAMESPACE = "urn:x-cast:com.google.cast.media"


@dataclass(frozen=True)
class SummaryRow:
    """One line of a probe summary."""

    note: str
    player: str
    app: str
    title: str
    series: str
    duration: str
    titles_seen: int


@dataclass
class _RowState:
    note: str
    player: str
    app: str
    title: str = NO_TITLE
    series: str = NO_SERIES
    duration: bool = False
    titles: set[str] = field(default_factory=set)


def _as_dict(value: Any) -> dict[str, Any] | None:
    return value if isinstance(value, dict) else None


def _applications(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if payload.get("type") != "RECEIVER_STATUS":
        return []
    status = _as_dict(payload.get("status"))
    if status is None:
        return []
    raw_applications = status.get("applications")
    if not isinstance(raw_applications, list):
        return []
    return [app for raw in raw_applications if (app := _as_dict(raw)) is not None]


def _running_app(payload: dict[str, Any]) -> str | None:
    for app in _applications(payload):
        if app.get("isIdleScreen") is True:
            continue
        name = app.get("displayName")
        if isinstance(name, str):
            return name
    return None


def _media_for_item(item: dict[str, Any]) -> dict[str, Any] | None:
    media = _as_dict(item.get("media"))
    if media is not None:
        return media
    extended = _as_dict(item.get("extendedStatus"))
    if extended is None:
        return None
    return _as_dict(extended.get("media"))


def _status_items(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if payload.get("type") != "MEDIA_STATUS":
        return []
    raw_status = payload.get("status")
    if not isinstance(raw_status, list):
        return []
    return [item for raw in raw_status if (item := _as_dict(raw)) is not None]


def _format_series(metadata: dict[str, Any]) -> str | None:
    series_title = metadata.get("seriesTitle")
    if not isinstance(series_title, str) or not series_title.strip():
        return None
    parts = [series_title]
    season = metadata.get("season")
    episode = metadata.get("episode")
    if season is not None:
        parts.append(f"S{season}")
    if episode is not None:
        parts.append(f"E{episode}")
    return " ".join(parts)


def _update_row(row: _RowState, media: dict[str, Any]) -> None:
    if "duration" in media and media["duration"] is not None:
        row.duration = True
    metadata = _as_dict(media.get("metadata"))
    if metadata is None:
        return
    title = metadata.get("title")
    if isinstance(title, str) and title.strip():
        row.title = title
        row.titles.add(title)
    series = _format_series(metadata)
    if series is not None:
        row.series = series


def _player_names(entries: list[Entry]) -> dict[str, str]:
    names: dict[str, str] = {}
    for entry in entries:
        if entry.kind is Kind.PLAYER and entry.player is not None:
            name = entry.data.get("name")
            if isinstance(name, str):
                names[entry.player] = name
    return names


class _SummaryBuilder:
    def __init__(self, player_names: dict[str, str]) -> None:
        self.player_names = player_names
        self.rows: dict[tuple[str, str, str], _RowState] = {}
        self.current_apps: dict[str, str] = {}
        self.note = NO_NOTE

    def row_for(self, player: str, app: str) -> _RowState:
        key = (self.note, player, app)
        row = self.rows.get(key)
        if row is None:
            row = _RowState(note=self.note, player=player, app=app)
            self.rows[key] = row
        return row

    def add_receiver(self, player: str, payload: dict[str, Any]) -> None:
        app = _running_app(payload)
        if app is None:
            self.current_apps.pop(player, None)
            return
        self.current_apps[player] = app
        self.row_for(player, app)

    def add_media(self, player: str, payload: dict[str, Any]) -> None:
        app = self.current_apps.get(player)
        if app is None:
            return
        for item in _status_items(payload):
            media = _media_for_item(item)
            if media is not None:
                _update_row(self.row_for(player, app), media)

    def add(self, entry: Entry) -> None:
        if entry.kind is Kind.NOTE:
            text = entry.data.get("text")
            if isinstance(text, str):
                self.note = text
            return
        if entry.kind is not Kind.MESSAGE or entry.player is None:
            return
        namespace = entry.data.get("namespace")
        payload = _as_dict(entry.data.get("payload"))
        if payload is None:
            return
        if namespace == RECEIVER_NAMESPACE:
            self.add_receiver(entry.player, payload)
        elif namespace == MEDIA_NAMESPACE:
            self.add_media(entry.player, payload)

    def to_rows(self) -> list[SummaryRow]:
        return [
            SummaryRow(
                note=state.note,
                player=self.player_names.get(state.player, state.player),
                app=state.app,
                title=state.title,
                series=state.series,
                duration="yes" if state.duration else "no",
                titles_seen=len(state.titles),
            )
            for state in self.rows.values()
        ]


def summarize(entries: list[Entry]) -> list[SummaryRow]:
    """Return one row per note, player and app, in order of first appearance."""
    builder = _SummaryBuilder(_player_names(entries))
    for entry in entries:
        builder.add(entry)
    return builder.to_rows()


def format_summary(rows: list[SummaryRow]) -> str:
    """Format summary rows as an aligned plain text table."""
    headers = ["Note", "Player", "App", "Title", "Series", "Duration", "Titles seen"]
    body = [
        [
            row.note,
            row.player,
            row.app,
            row.title,
            row.series,
            row.duration,
            str(row.titles_seen),
        ]
        for row in rows
    ]
    widths = [
        max(len(values) for values in column) for column in zip(*[headers, *body], strict=True)
    ]
    lines = ["  ".join(cell.ljust(width) for cell, width in zip(headers, widths, strict=True))]
    for cells in body:
        lines.append(
            "  ".join(cell.ljust(width) for cell, width in zip(cells, widths, strict=True))
        )
    return "\n".join(lines)
