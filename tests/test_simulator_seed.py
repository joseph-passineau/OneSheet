"""Tests for the simulator's made-up history, lists and extra posters."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from onesheet.database import open_memory_database
from onesheet.history import History
from onesheet.rating import RatingLevel, rating_level
from onesheet.settings import IdleKind, IdleSettings, SettingsStore
from onesheet.simulator.routes import SIMULATOR_POSTERS
from onesheet.simulator.seed import seed_simulator
from onesheet.title_cache import TitleCache
from onesheet.titles import Title, TitleKind

NOW = datetime(2026, 12, 20, 19, 30, tzinfo=UTC)
LANGUAGE = "en-CA"
COMING_SOON = IdleKind.COMING_SOON
JUST_RELEASED = IdleKind.JUST_RELEASED
PREVIOUSLY_SHOWN = IdleKind.PREVIOUSLY_SHOWN


def _details(cache: TitleCache, ids: list[int], kind: TitleKind = TitleKind.MOVIE) -> list[Title]:
    found: list[Title] = []
    for tmdb_id in ids:
        title = cache.get_title(kind, tmdb_id, LANGUAGE, NOW)
        assert title is not None
        found.append(title)
    return found


def test_seed_covers_each_kind_each_level_unrated_and_no_poster() -> None:
    connection = open_memory_database()
    seed_simulator(connection, NOW)
    history_titles = History(connection).titles()
    cache = TitleCache(connection)
    history_details = [
        cache.get_title(item.kind, item.tmdb_id, LANGUAGE, NOW) for item in history_titles
    ]
    assert all(title is not None for title in history_details)
    history_titles_only = [title for title in history_details if title is not None]
    levels = {rating_level(title.certification) for title in history_titles_only}
    assert levels == set(RatingLevel) | {None}
    assert any(title.poster_path is None for title in history_titles_only)

    coming_ids = cache.get_list(COMING_SOON.value, NOW)
    just_ids = cache.get_list(JUST_RELEASED.value, NOW)
    assert coming_ids
    assert just_ids
    coming = _details(cache, coming_ids)
    just = _details(cache, just_ids)
    today = NOW.date()
    assert all(
        title.release_date is not None and today < title.release_date <= today + timedelta(days=90)
        for title in coming
    )
    assert all(
        title.release_date is not None and today - timedelta(days=60) <= title.release_date <= today
        for title in just
    )
    assert len(history_titles) > 0
    all_titles = [*history_titles_only, *coming, *just]
    for title in all_titles:
        if title.poster_path is None:
            continue
        assert (SIMULATOR_POSTERS / title.poster_path.lstrip("/")).is_file()


def test_seed_real_titles_keeps_history_and_leaves_lists_for_tmdb() -> None:
    connection = open_memory_database()
    seed_simulator(connection, NOW, real_titles=True)
    cache = TitleCache(connection)

    assert History(connection).titles()
    assert cache.get_list(COMING_SOON.value, NOW) is None
    assert cache.get_list(JUST_RELEASED.value, NOW) is None
    assert SettingsStore(connection).settings.idle.kinds == (
        PREVIOUSLY_SHOWN,
        COMING_SOON,
        JUST_RELEASED,
    )


def test_empty_seed_starts_a_new_simulator_database() -> None:
    connection = open_memory_database()
    seed_simulator(connection, NOW, empty=True)
    cache = TitleCache(connection)

    assert History(connection).titles() == []
    assert cache.get_list(COMING_SOON.value, NOW) is None
    assert cache.get_list(JUST_RELEASED.value, NOW) is None
    assert SettingsStore(connection).settings.idle == IdleSettings()
