"""Shared made-up titles, history entries and posters for idle tests."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

from display_helpers import movie, show

from onesheet.history import HistoryTitle
from onesheet.idle import IdlePoster
from onesheet.settings import IdleKind
from onesheet.titles import Title, TitleKind

START = datetime(2026, 12, 20, 19, 30, tzinfo=UTC)
TODAY = date(2026, 12, 20)


def make_title(
    tmdb_id: int = 10,
    name: str = "The Last Lighthouse",
    **changes: Any,
) -> Title:
    kind = changes.pop("kind", TitleKind.MOVIE)
    certification = changes.pop("certification", "PG")
    poster = changes.pop("poster", "/lighthouse.svg")
    release_date = changes.pop("release", None)
    if kind is TitleKind.TV:
        base = show(name=name, certification=certification, poster_path=poster)
    else:
        base = movie(name=name, certification=certification, poster_path=poster)
    return replace(
        base,
        tmdb_id=tmdb_id,
        release_date=release_date,
        **changes,
    )


def make_history(
    title: Title,
    *,
    last_played: datetime | None = None,
    play_count: int = 1,
) -> HistoryTitle:
    return HistoryTitle(
        kind=title.kind,
        tmdb_id=title.tmdb_id,
        reported_name=title.name,
        play_count=play_count,
        last_played=START if last_played is None else last_played,
    )


def make_poster(
    title: Title,
    kind: IdleKind = IdleKind.PREVIOUSLY_SHOWN,
    date: date = TODAY,
) -> IdlePoster:
    return IdlePoster(kind=kind, title=title, date=date)


def release(offset_days: int) -> date:
    return TODAY + timedelta(days=offset_days)
