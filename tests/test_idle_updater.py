"""Tests for fetching and refreshing the idle poster cache."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from pathlib import Path

import pytest
from idle_helpers import TODAY, make_history, make_title, release
from idle_updater_helpers import (
    FIVE_SECONDS,
    FakeCatalog,
    FakeClock,
    UpdaterSetup,
    build_updater,
    candidate,
)

from onesheet.idle import IdleLists
from onesheet.settings import IdleKind, IdleSettings
from onesheet.titles import TitleKind

START = make_history(make_title()).last_played
PREVIOUSLY_SHOWN = IdleKind.PREVIOUSLY_SHOWN
COMING_SOON = IdleKind.COMING_SOON
JUST_RELEASED = IdleKind.JUST_RELEASED


def test_fetches_chosen_lists_and_details_one_request_at_a_time(
    tmp_path: Path,
) -> None:
    history_title = make_title(10, "History Film", certification="PG")
    catalog = FakeCatalog(
        {
            (release(1), release(90)): [candidate(101), candidate(102)],
            (release(-60), TODAY): [candidate(201)],
        },
        {
            (TitleKind.MOVIE, 10): history_title,
            (TitleKind.MOVIE, 101): make_title(101, "Film 101", release=release(10)),
            (TitleKind.MOVIE, 102): make_title(102, "Film 102", release=release(20)),
            (TitleKind.MOVIE, 201): make_title(201, "Film 201", release=release(-1)),
        },
    )
    chosen = IdleSettings(kinds=(PREVIOUSLY_SHOWN, COMING_SOON, JUST_RELEASED))
    views: list[IdleLists] = []
    updater, _cache = build_updater(
        tmp_path,
        catalog,
        UpdaterSetup(
            settings=lambda: chosen,
            history=lambda: [make_history(history_title)],
            on_lists=views.append,
        ),
    )

    async def scenario() -> None:
        async with asyncio.timeout(FIVE_SECONDS):
            await updater.refresh()

    asyncio.run(scenario())
    assert ("list", release(1), release(90)) in catalog.calls
    assert ("list", release(-60), TODAY) in catalog.calls
    assert {call for call in catalog.calls if call[0] == "details"} == {
        ("details", TitleKind.MOVIE, 10),
        ("details", TitleKind.MOVIE, 101),
        ("details", TitleKind.MOVIE, 102),
        ("details", TitleKind.MOVIE, 201),
    }
    assert catalog.max_active == 1
    assert all(thread.daemon for thread in catalog.threads)
    last_view = views[-1]
    assert [title.tmdb_id for title in last_view.coming_soon] == [101, 102]
    assert [title.tmdb_id for title in last_view.just_released] == [201]
    assert (TitleKind.MOVIE, 10) in last_view.details


def test_lists_are_fetched_only_for_chosen_kinds(tmp_path: Path) -> None:
    history_title = make_title(10, "History Film")
    just = make_title(201, "Film 201", release=release(-1))
    catalog = FakeCatalog(
        {(release(-60), TODAY): [candidate(201)]},
        {(TitleKind.MOVIE, 10): history_title, (TitleKind.MOVIE, 201): just},
    )
    settings = [IdleSettings(kinds=(JUST_RELEASED,))]
    updater, _cache = build_updater(
        tmp_path,
        catalog,
        UpdaterSetup(
            settings=lambda: settings[0],
            history=lambda: [make_history(history_title)],
        ),
    )

    async def scenario() -> None:
        async with asyncio.timeout(FIVE_SECONDS):
            await updater.refresh()

    asyncio.run(scenario())
    assert catalog.calls == [
        ("list", release(-60), TODAY),
        ("details", TitleKind.MOVIE, 201),
    ]

    catalog.calls.clear()
    settings[0] = IdleSettings(kinds=(PREVIOUSLY_SHOWN,))
    asyncio.run(scenario())
    assert catalog.calls == [("details", TitleKind.MOVIE, 10)]


def test_a_list_older_than_24_hours_is_fetched_again_but_not_before(
    tmp_path: Path,
) -> None:
    clock = FakeClock(START)
    refresh_day = (START + timedelta(hours=24)).date()
    first = refresh_day + timedelta(days=1)
    last = refresh_day + timedelta(days=90)
    title_101 = make_title(101, "Film 101", release=release(10))
    title_102 = make_title(102, "Film 102", release=release(20))
    catalog = FakeCatalog(
        {(first, last): [candidate(101), candidate(102)]},
        {(TitleKind.MOVIE, 101): title_101, (TitleKind.MOVIE, 102): title_102},
    )
    updater, cache = build_updater(
        tmp_path,
        catalog,
        UpdaterSetup(
            settings=lambda: IdleSettings(kinds=(COMING_SOON,)),
            history=lambda: [],
            clock=clock,
        ),
    )
    cache.save_list(COMING_SOON.value, [101], START)
    cache.save_title(title_101, "en-CA", START)

    async def scenario() -> None:
        clock.now = START + timedelta(hours=23, minutes=59)
        async with asyncio.timeout(FIVE_SECONDS):
            await updater.refresh()
        assert catalog.calls == []
        clock.now = START + timedelta(hours=24)
        async with asyncio.timeout(FIVE_SECONDS):
            await updater.refresh()

    asyncio.run(scenario())
    assert catalog.calls == [
        ("list", first, last),
        ("details", TitleKind.MOVIE, 102),
    ]
    assert cache.get_list(COMING_SOON.value, clock.now) == [101, 102]


def test_a_missing_title_is_skipped_and_lists_still_refresh(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    history_title = make_title(10, "Removed Film", certification="PG")
    catalog = FakeCatalog(
        {
            (release(1), release(90)): [candidate(101)],
            (release(-60), TODAY): [],
        },
        {(TitleKind.MOVIE, 101): make_title(101, "Film 101", release=release(10))},
    )
    chosen = IdleSettings(kinds=(PREVIOUSLY_SHOWN, COMING_SOON))
    views: list[IdleLists] = []
    updater, _cache = build_updater(
        tmp_path,
        catalog,
        UpdaterSetup(
            settings=lambda: chosen,
            history=lambda: [make_history(history_title)],
            on_lists=views.append,
        ),
    )

    async def scenario() -> None:
        async with asyncio.timeout(FIVE_SECONDS):
            for _ in range(3):
                await updater.refresh()

    with caplog.at_level(logging.WARNING):
        asyncio.run(scenario())
    assert ("list", release(1), release(90)) in catalog.calls
    assert ("details", TitleKind.MOVIE, 101) in catalog.calls
    assert [title.tmdb_id for title in views[-1].coming_soon] == [101]
    assert "missing fake title" in caplog.text


def test_another_catalog_error_still_stops_the_refresh(tmp_path: Path) -> None:
    history_title = make_title(10, "History Film")
    catalog = FakeCatalog(
        {(release(1), release(90)): [candidate(101)]},
        error="network down",
    )
    chosen = IdleSettings(kinds=(PREVIOUSLY_SHOWN, COMING_SOON))
    updater, _cache = build_updater(
        tmp_path,
        catalog,
        UpdaterSetup(
            settings=lambda: chosen,
            history=lambda: [make_history(history_title)],
        ),
    )

    async def scenario() -> None:
        async with asyncio.timeout(FIVE_SECONDS):
            await updater.refresh()

    asyncio.run(scenario())
    assert catalog.calls == [("details", TitleKind.MOVIE, 10)]


def test_lists_are_given_after_the_first_title_of_each_kind(tmp_path: Path) -> None:
    catalog = FakeCatalog(
        {
            (release(1), release(90)): [candidate(101), candidate(102)],
            (release(-60), TODAY): [candidate(201), candidate(202)],
        },
        {
            (TitleKind.MOVIE, 101): make_title(101, "Film 101", release=release(10)),
            (TitleKind.MOVIE, 102): make_title(102, "Film 102", release=release(20)),
            (TitleKind.MOVIE, 201): make_title(201, "Film 201", release=release(-1)),
            (TitleKind.MOVIE, 202): make_title(202, "Film 202", release=release(-2)),
        },
    )
    chosen = IdleSettings(kinds=(COMING_SOON, JUST_RELEASED))
    views: list[IdleLists] = []
    updater, _cache = build_updater(
        tmp_path,
        catalog,
        UpdaterSetup(
            settings=lambda: chosen,
            history=lambda: [],
            on_lists=views.append,
        ),
    )

    async def scenario() -> None:
        async with asyncio.timeout(FIVE_SECONDS):
            await updater.refresh()

    asyncio.run(scenario())
    coming_ids = [[title.tmdb_id for title in view.coming_soon] for view in views]
    just_ids = [[title.tmdb_id for title in view.just_released] for view in views]
    assert [101] in coming_ids
    assert [201] in just_ids


def test_details_older_than_7_days_are_fetched_again_but_not_before(
    tmp_path: Path,
) -> None:
    clock = FakeClock(START)
    history_title = make_title(10, "History Film")
    catalog = FakeCatalog(titles={(TitleKind.MOVIE, 10): history_title})
    updater, cache = build_updater(
        tmp_path,
        catalog,
        UpdaterSetup(
            settings=lambda: IdleSettings(kinds=(PREVIOUSLY_SHOWN,)),
            history=lambda: [make_history(history_title)],
            clock=clock,
        ),
    )
    cache.save_title(history_title, "en-CA", START)

    async def scenario() -> None:
        clock.now = START + timedelta(days=6, hours=23, minutes=59)
        async with asyncio.timeout(FIVE_SECONDS):
            await updater.refresh()
        assert catalog.calls == []
        clock.now = START + timedelta(days=7)
        async with asyncio.timeout(FIVE_SECONDS):
            await updater.refresh()

    asyncio.run(scenario())
    assert catalog.calls == [("details", TitleKind.MOVIE, 10)]
