"""Keep the history of played titles and hide or remove them."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta

from onesheet.play_counter import Play
from onesheet.titles import TitleKind

PURGE_DELAY = timedelta(minutes=10)


@dataclass(frozen=True)
class HistoryTitle:
    """One line of the history page: a title and its visible plays."""

    kind: TitleKind
    tmdb_id: int
    reported_name: str | None
    play_count: int
    last_played: datetime


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _to_text(value: datetime) -> str:
    return _as_utc(value).isoformat()


def _from_text(value: str) -> datetime:
    return _as_utc(datetime.fromisoformat(value))


class History:
    """Read, hide and delete history rows in the database."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def save(self, play: Play) -> None:
        """Add the play, or update it when its identifier was already saved."""
        existing = self._connection.execute(
            "SELECT removed_at FROM history WHERE id = ?", (play.identifier,)
        ).fetchone()
        if existing is not None:
            self._update(play)
            return
        marker = self._connection.execute(
            "SELECT removed_at FROM hidden_titles WHERE kind = ? AND tmdb_id = ?",
            (play.kind.value, play.tmdb_id),
        ).fetchone()
        if marker is not None and _as_utc(play.started_at) <= _from_text(marker[0]):
            return
        self._connection.execute(
            "INSERT INTO history ("
            "id, kind, tmdb_id, started_at, last_shown_at, counted_seconds, "
            "source, reported_title, app_name, player_name, removed_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)",
            (
                play.identifier,
                play.kind.value,
                play.tmdb_id,
                _to_text(play.started_at),
                _to_text(play.last_shown_at),
                play.counted.total_seconds(),
                play.source.value,
                play.reported_title,
                play.app_name,
                play.player_name,
            ),
        )

    def _update(self, play: Play) -> None:
        self._connection.execute(
            "UPDATE history SET "
            "kind = ?, tmdb_id = ?, started_at = ?, last_shown_at = ?, "
            "counted_seconds = ?, source = ?, reported_title = ?, "
            "app_name = ?, player_name = ? "
            "WHERE id = ?",
            (
                play.kind.value,
                play.tmdb_id,
                _to_text(play.started_at),
                _to_text(play.last_shown_at),
                play.counted.total_seconds(),
                play.source.value,
                play.reported_title,
                play.app_name,
                play.player_name,
                play.identifier,
            ),
        )

    def titles(self) -> list[HistoryTitle]:
        """Return one line per visible title, latest played first."""
        rows = self._connection.execute(
            "SELECT kind, tmdb_id, reported_title, last_shown_at "
            "FROM history WHERE removed_at IS NULL "
            "ORDER BY last_shown_at DESC, rowid DESC"
        ).fetchall()
        by_title: dict[tuple[TitleKind, int], HistoryTitle] = {}
        for kind_text, tmdb_id, reported_name, last_shown_at in rows:
            key = (TitleKind(kind_text), int(tmdb_id))
            current = by_title.get(key)
            if current is None:
                by_title[key] = HistoryTitle(
                    kind=key[0],
                    tmdb_id=key[1],
                    reported_name=reported_name,
                    play_count=1,
                    last_played=_from_text(last_shown_at),
                )
                continue
            name = current.reported_name
            if name is None and reported_name is not None:
                name = reported_name
            by_title[key] = replace(
                current,
                reported_name=name,
                play_count=current.play_count + 1,
            )
        return list(by_title.values())

    def remove(self, kind: TitleKind, tmdb_id: int, now: datetime) -> None:
        """Hide all plays of a title."""
        when = _to_text(now)
        cursor = self._connection.execute(
            "UPDATE history SET removed_at = ? WHERE kind = ? AND tmdb_id = ?",
            (when, kind.value, tmdb_id),
        )
        if cursor.rowcount == 0:
            return
        self._connection.execute(
            "INSERT INTO hidden_titles (kind, tmdb_id, removed_at) VALUES (?, ?, ?) "
            "ON CONFLICT(kind, tmdb_id) DO UPDATE SET removed_at = excluded.removed_at",
            (kind.value, tmdb_id, when),
        )

    def restore(self, kind: TitleKind, tmdb_id: int) -> bool:
        """Show a hidden title again; false when there is nothing to restore."""
        cursor = self._connection.execute(
            "UPDATE history SET removed_at = NULL "
            "WHERE kind = ? AND tmdb_id = ? AND removed_at IS NOT NULL",
            (kind.value, tmdb_id),
        )
        if cursor.rowcount == 0:
            return False
        self._connection.execute(
            "DELETE FROM hidden_titles WHERE kind = ? AND tmdb_id = ?",
            (kind.value, tmdb_id),
        )
        return True

    def clear(self) -> None:
        """Delete all history at once."""
        self._connection.execute("BEGIN")
        try:
            self._connection.execute("DELETE FROM history")
            self._connection.execute("DELETE FROM hidden_titles")
            self._connection.execute("COMMIT")
        except BaseException:
            self._connection.execute("ROLLBACK")
            raise

    def purge(self, now: datetime) -> None:
        """Really delete plays hidden for ten minutes or more."""
        threshold = _to_text(now - PURGE_DELAY)
        self._connection.execute(
            "DELETE FROM history WHERE removed_at IS NOT NULL AND removed_at <= ?",
            (threshold,),
        )
