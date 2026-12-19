"""Keep copies of TMDB titles and identifier lists, with their fetch time."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import Any

from onesheet.dates import as_utc, parse_utc, utc_text
from onesheet.titles import Title, TitleKind

MAX_AGE = timedelta(days=150)
TITLE_KEYS = frozenset(
    {
        "kind",
        "tmdb_id",
        "name",
        "year",
        "runtime_seconds",
        "certification",
        "poster_path",
        "release_date",
        "other_poster_paths",
    }
)


def _title_to_json(title: Title) -> str:
    data = {
        "kind": title.kind.value,
        "tmdb_id": title.tmdb_id,
        "name": title.name,
        "year": title.year,
        "runtime_seconds": (title.runtime.total_seconds() if title.runtime is not None else None),
        "certification": title.certification,
        "poster_path": title.poster_path,
        "release_date": (
            title.release_date.isoformat() if title.release_date is not None else None
        ),
        "other_poster_paths": list(title.other_poster_paths),
    }
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _optional_text(data: dict[str, Any], key: str) -> str | None:
    value = data.get(key)
    if value is None or isinstance(value, str):
        return value
    raise ValueError(key)


def _optional_int(data: dict[str, Any], key: str) -> int | None:
    value = data.get(key)
    if value is None:
        return None
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise ValueError(key)


def _runtime(data: dict[str, Any]) -> timedelta | None:
    value = data.get("runtime_seconds")
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ValueError("runtime_seconds")
    return timedelta(seconds=float(value))


def _release_date(data: dict[str, Any]) -> date | None:
    value = data.get("release_date")
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("release_date")
    return date.fromisoformat(value)


def _other_poster_paths(data: dict[str, Any]) -> tuple[str, ...]:
    value = data.get("other_poster_paths")
    if not isinstance(value, list):
        raise ValueError("other_poster_paths")
    paths: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("other_poster_paths")
        paths.append(item)
    return tuple(paths)


def _title_from_json(text: str) -> Title | None:
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict) or set(data) != TITLE_KEYS:
        return None
    try:
        kind_text = data["kind"]
        name = data["name"]
        if not isinstance(kind_text, str) or not isinstance(name, str):
            return None
        tmdb_id = _optional_int(data, "tmdb_id")
        if tmdb_id is None:
            return None
        return Title(
            kind=TitleKind(kind_text),
            tmdb_id=tmdb_id,
            name=name,
            year=_optional_int(data, "year"),
            runtime=_runtime(data),
            certification=_optional_text(data, "certification"),
            poster_path=_optional_text(data, "poster_path"),
            release_date=_release_date(data),
            other_poster_paths=_other_poster_paths(data),
        )
    except (TypeError, ValueError):
        return None


def _fresh(fetched_text: str, now: datetime) -> bool:
    try:
        fetched = parse_utc(fetched_text)
    except (TypeError, ValueError):
        return False
    return as_utc(now) - fetched < MAX_AGE


def _identifiers_from_json(text: str) -> list[int] | None:
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, list):
        return None
    identifiers: list[int] = []
    for item in data:
        if not isinstance(item, int) or isinstance(item, bool):
            return None
        identifiers.append(item)
    return identifiers


class TitleCache:
    """Store TMDB titles and the lists of their identifiers."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def save_title(self, title: Title, language: str, now: datetime) -> None:
        """Store a title as fetched now."""
        self._connection.execute(
            "INSERT INTO title_cache (kind, tmdb_id, language, value, fetched_at) "
            "VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(kind, tmdb_id, language) DO UPDATE SET "
            "value = excluded.value, fetched_at = excluded.fetched_at",
            (
                title.kind.value,
                title.tmdb_id,
                language,
                _title_to_json(title),
                utc_text(now),
            ),
        )

    def get_title(
        self, kind: TitleKind, tmdb_id: int, language: str, now: datetime
    ) -> Title | None:
        """Return a fresh, readable title, or None."""
        row = self._connection.execute(
            "SELECT value, fetched_at FROM title_cache "
            "WHERE kind = ? AND tmdb_id = ? AND language = ?",
            (kind.value, tmdb_id, language),
        ).fetchone()
        if row is None or not isinstance(row[0], str) or not _fresh(row[1], now):
            return None
        return _title_from_json(row[0])

    def get_title_in_any_language(
        self, kind: TitleKind, tmdb_id: int, now: datetime
    ) -> Title | None:
        """Return a fresh title in any language, newest first, or None."""
        rows = self._connection.execute(
            "SELECT value, fetched_at FROM title_cache "
            "WHERE kind = ? AND tmdb_id = ? ORDER BY fetched_at DESC",
            (kind.value, tmdb_id),
        ).fetchall()
        for value, fetched in rows:
            if not isinstance(value, str) or not _fresh(fetched, now):
                continue
            title = _title_from_json(value)
            if title is not None:
                return title
        return None

    def title_fetched_at(self, kind: TitleKind, tmdb_id: int, language: str) -> datetime | None:
        """Return when a title was fetched, or None when that cannot be read."""
        row = self._connection.execute(
            "SELECT fetched_at FROM title_cache WHERE kind = ? AND tmdb_id = ? AND language = ?",
            (kind.value, tmdb_id, language),
        ).fetchone()
        if row is None or not isinstance(row[0], str):
            return None
        try:
            return parse_utc(row[0])
        except (TypeError, ValueError):
            return None

    def save_list(self, name: str, identifiers: Sequence[int], now: datetime) -> None:
        """Store a list of TMDB identifiers as fetched now."""
        values: list[int] = []
        for item in identifiers:
            if not isinstance(item, int) or isinstance(item, bool):
                raise ValueError("A cached list holds only TMDB identifiers.")
            values.append(item)
        self._connection.execute(
            "INSERT INTO list_cache (name, identifiers, fetched_at) VALUES (?, ?, ?) "
            "ON CONFLICT(name) DO UPDATE SET "
            "identifiers = excluded.identifiers, fetched_at = excluded.fetched_at",
            (name, json.dumps(values, separators=(",", ":")), utc_text(now)),
        )

    def get_list(self, name: str, now: datetime) -> list[int] | None:
        """Return a fresh, readable list of identifiers, or None."""
        row = self._connection.execute(
            "SELECT identifiers, fetched_at FROM list_cache WHERE name = ?", (name,)
        ).fetchone()
        if row is None or not isinstance(row[0], str) or not _fresh(row[1], now):
            return None
        return _identifiers_from_json(row[0])

    def list_fetched_at(self, name: str) -> datetime | None:
        """Return when a list was fetched, or None when that cannot be read."""
        row = self._connection.execute(
            "SELECT fetched_at FROM list_cache WHERE name = ?", (name,)
        ).fetchone()
        if row is None or not isinstance(row[0], str):
            return None
        try:
            return parse_utc(row[0])
        except (TypeError, ValueError):
            return None

    def purge(self, now: datetime) -> None:
        """Delete entries that are 150 days old or more."""
        threshold = utc_text(as_utc(now) - MAX_AGE)
        self._connection.execute("DELETE FROM title_cache WHERE fetched_at <= ?", (threshold,))
        self._connection.execute("DELETE FROM list_cache WHERE fetched_at <= ?", (threshold,))
