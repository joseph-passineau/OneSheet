"""Tests for local dates in local time zones."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone

from idle_helpers import make_history, make_title

from onesheet.database import open_memory_database
from onesheet.dates import local_date
from onesheet.idle import IdleLists, idle_posters
from onesheet.settings import IdleKind, IdleSettings, Settings
from onesheet.title_cache import TitleCache
from onesheet.web.settings_view import HistoryViewSource, build_history_view

UTC_MINUS_FIVE = timezone(timedelta(hours=-5))
NOW = datetime(2026, 12, 20, 19, 30, tzinfo=UTC_MINUS_FIVE)
LATE_PLAY = datetime(2026, 12, 15, 3, 0, tzinfo=UTC)


def _poster_url(path: str, size: str) -> str:
    return f"https://images.test/{size}{path}"


def test_local_date_uses_the_time_zone_of_now() -> None:
    assert local_date(LATE_PLAY, NOW) == date(2026, 12, 14)


def test_previously_shown_uses_the_local_date_of_the_last_play() -> None:
    title = make_title(10, "The Last Lighthouse", certification="PG")
    history = [make_history(title, last_played=LATE_PLAY)]
    details = {(title.kind, title.tmdb_id): title}
    settings = IdleSettings.model_validate({"kinds": ["previously-shown"], "rating_limit": "any"})

    posters = idle_posters(settings, history, IdleLists(details=details), NOW)[
        IdleKind.PREVIOUSLY_SHOWN
    ]

    assert posters[0].date == date(2026, 12, 14)


def test_history_line_uses_the_local_date_of_the_last_play() -> None:
    title = make_title(10, "The Last Lighthouse", certification="PG")
    history = [make_history(title, last_played=LATE_PLAY)]
    connection = open_memory_database()
    try:
        cache = TitleCache(connection)
        cache.save_title(title, "en-CA", NOW)
        settings = IdleSettings.model_validate(
            {"kinds": ["previously-shown"], "rating_limit": "any"}
        )
        view = build_history_view(
            history,
            HistoryViewSource(
                settings=Settings(idle=settings),
                cache=cache,
                now=NOW,
                poster_url=_poster_url,
                language="en-CA",
            ),
        )
    finally:
        connection.close()

    assert view.lines[0].played == "Played December 14"
