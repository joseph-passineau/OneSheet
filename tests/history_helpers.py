"""Shared made-up plays and times for history tests."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

from onesheet.play_counter import Play, PlaySource
from onesheet.titles import TitleKind

START = datetime(2026, 12, 20, 19, 30, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
LIGHTHOUSE_ID = 10
NIGHT_EXPRESS_ID = 11
HOLLOW_ORBIT_ID = 20
TWO_TITLES = 2

_DEFAULT = Play(
    identifier="play-1",
    kind=TitleKind.MOVIE,
    tmdb_id=LIGHTHOUSE_ID,
    started_at=START,
    last_shown_at=START + 10 * MINUTE,
    counted=timedelta(minutes=10),
    source=PlaySource.CAST,
    reported_title="The Last Lighthouse",
    app_name="Example Movies",
    player_name="Living room TV",
)


def make_play(identifier: str = "play-1", **changes: Any) -> Play:
    return replace(_DEFAULT, identifier=identifier, **changes)
