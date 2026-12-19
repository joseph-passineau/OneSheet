"""Tests for the idle updater's timing, wake-ups and stopping."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from datetime import datetime, timedelta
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

from onesheet.history import HistoryTitle
from onesheet.idle import IdleLists
from onesheet.settings import IdleKind, IdleSettings
from onesheet.titles import TitleKind

COMING_SOON = IdleKind.COMING_SOON
JUST_RELEASED = IdleKind.JUST_RELEASED
PREVIOUSLY_SHOWN = IdleKind.PREVIOUSLY_SHOWN
TWO_SECONDS = 2.0
SECOND_VIEW = 2
TEN_MINUTES_SECONDS = 600.0
ONE_HOUR_SECONDS = 3600.0


def test_after_a_catalog_error_old_entries_stay_and_retry_waits_ten_minutes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    clock = FakeClock()
    title_101 = make_title(101, "Film 101", release=release(10))
    catalog = FakeCatalog(error="network down")
    views: list[IdleLists] = []
    updater, cache = build_updater(
        tmp_path,
        catalog,
        UpdaterSetup(
            settings=lambda: IdleSettings(kinds=(COMING_SOON,)),
            history=lambda: [],
            on_lists=views.append,
            clock=clock,
        ),
    )
    cache.save_list(COMING_SOON.value, [101], clock.now - timedelta(hours=25))
    cache.save_title(title_101, "en-CA", clock.now - timedelta(days=8))
    waits: list[float] = []

    class StopUpdaterError(Exception):
        pass

    def fake_timeout(seconds: float) -> None:
        waits.append(seconds)
        raise StopUpdaterError()

    monkeypatch.setattr(asyncio, "timeout", fake_timeout)

    async def scenario() -> None:
        with pytest.raises(StopUpdaterError):
            await asyncio.wait_for(updater.run(), FIVE_SECONDS)

    with caplog.at_level(logging.WARNING):
        asyncio.run(scenario())
    assert waits == [TEN_MINUTES_SECONDS]
    assert catalog.calls == [("list", release(1), release(90))]
    assert len(views) == 1
    assert [title.tmdb_id for title in views[0].coming_soon] == [101]
    assert cache.get_list(COMING_SOON.value, clock.now) == [101]
    assert cache.get_title(TitleKind.MOVIE, 101, "en-CA", clock.now) == title_101
    assert "title cache" in caplog.text


def test_updater_survives_a_busy_database_and_waits_ten_minutes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    clock = FakeClock()
    catalog = FakeCatalog(
        {(release(1), release(90)): [candidate(101)]},
        {(TitleKind.MOVIE, 101): make_title(101, "Film 101", release=release(10))},
    )
    setup = UpdaterSetup(
        settings=lambda: IdleSettings(kinds=(COMING_SOON,)),
        history=lambda: [],
        clock=clock,
    )
    updater, cache = build_updater(tmp_path, catalog, setup)

    def busy_save_list(name: str, identifiers: list[int], now: datetime) -> None:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(cache, "save_list", busy_save_list)
    waits: list[float] = []

    class StopUpdaterError(Exception):
        pass

    def fake_timeout(seconds: float) -> None:
        waits.append(seconds)
        raise StopUpdaterError()

    monkeypatch.setattr(asyncio, "timeout", fake_timeout)

    async def scenario() -> None:
        with pytest.raises(StopUpdaterError):
            await asyncio.wait_for(updater.run(), FIVE_SECONDS)

    with caplog.at_level(logging.WARNING):
        asyncio.run(scenario())
    assert waits == [TEN_MINUTES_SECONDS]
    assert "database is locked" in caplog.text


def test_look_again_interval_is_one_hour(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    catalog = FakeCatalog()
    updater, _cache = build_updater(
        tmp_path,
        catalog,
        UpdaterSetup(settings=lambda: IdleSettings(kinds=()), history=lambda: []),
    )
    waits: list[float] = []

    class StopUpdaterError(Exception):
        pass

    def fake_timeout(seconds: float) -> None:
        waits.append(seconds)
        raise StopUpdaterError()

    monkeypatch.setattr(asyncio, "timeout", fake_timeout)

    async def scenario() -> None:
        with pytest.raises(StopUpdaterError):
            await asyncio.wait_for(updater.run(), FIVE_SECONDS)

    asyncio.run(scenario())
    assert waits == [ONE_HOUR_SECONDS]
    assert catalog.calls == []


def test_run_refreshes_at_once_after_settings_change(tmp_path: Path) -> None:
    catalog = FakeCatalog(
        {
            (release(1), release(90)): [candidate(101)],
            (release(-60), TODAY): [candidate(201)],
        },
        {
            (TitleKind.MOVIE, 101): make_title(101, "Film 101", release=release(10)),
            (TitleKind.MOVIE, 201): make_title(201, "Film 201", release=release(-1)),
        },
    )
    settings = [IdleSettings(kinds=(COMING_SOON,))]

    async def scenario() -> list[IdleLists]:
        views: list[IdleLists] = []
        first_seen = asyncio.Event()
        second_seen = asyncio.Event()

        def on_lists(lists: IdleLists) -> None:
            views.append(lists)
            if not first_seen.is_set():
                first_seen.set()
            if [title.tmdb_id for title in lists.just_released] == [201]:
                second_seen.set()

        updater, _cache = build_updater(
            tmp_path,
            catalog,
            UpdaterSetup(
                settings=lambda: settings[0],
                history=lambda: [],
                on_lists=on_lists,
            ),
        )
        task = asyncio.create_task(updater.run())
        try:
            async with asyncio.timeout(FIVE_SECONDS):
                await first_seen.wait()
                settings[0] = IdleSettings(kinds=(COMING_SOON, JUST_RELEASED))
                updater.notify_change()
                await second_seen.wait()
        finally:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        return views

    views = asyncio.run(scenario())
    assert [title.tmdb_id for title in views[-1].just_released] == [201]
    assert ("list", release(-60), TODAY) in catalog.calls


def test_run_refreshes_at_once_after_history_change(tmp_path: Path) -> None:
    history_title = make_title(10, "History Film")
    catalog = FakeCatalog(
        {},
        {(TitleKind.MOVIE, 10): history_title},
    )
    history: list[HistoryTitle] = []

    async def scenario() -> list[IdleLists]:
        views: list[IdleLists] = []
        first_seen = asyncio.Event()
        second_seen = asyncio.Event()

        def on_lists(lists: IdleLists) -> None:
            views.append(lists)
            if len(views) == 1:
                first_seen.set()
            elif len(views) >= SECOND_VIEW:
                second_seen.set()

        updater, _cache = build_updater(
            tmp_path,
            catalog,
            UpdaterSetup(
                settings=lambda: IdleSettings(kinds=(PREVIOUSLY_SHOWN,)),
                history=lambda: history,
                on_lists=on_lists,
            ),
        )
        task = asyncio.create_task(updater.run())
        try:
            async with asyncio.timeout(FIVE_SECONDS):
                await first_seen.wait()
                history.append(make_history(history_title))
                updater.notify_change()
                await second_seen.wait()
        finally:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        return views

    views = asyncio.run(scenario())
    assert (TitleKind.MOVIE, 10) in views[-1].details
    assert ("details", TitleKind.MOVIE, 10) in catalog.calls


def test_tmdb_that_never_answers_does_not_block_stopping(tmp_path: Path) -> None:
    catalog = FakeCatalog()
    catalog.block = True
    updater, _cache = build_updater(
        tmp_path,
        catalog,
        UpdaterSetup(
            settings=lambda: IdleSettings(kinds=(COMING_SOON,)),
            history=lambda: [],
        ),
    )

    async def scenario() -> float:
        task = asyncio.create_task(updater.run())
        try:
            assert await asyncio.to_thread(catalog.started.wait, FIVE_SECONDS)
            assert catalog.calls == [("list", release(1), release(90))]
            assert catalog.threads[0].daemon is True
            started = asyncio.get_running_loop().time()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                async with asyncio.timeout(TWO_SECONDS):
                    await task
            return asyncio.get_running_loop().time() - started
        finally:
            catalog.release.set()
            if not task.done():
                task.cancel()

    elapsed = asyncio.run(scenario())
    assert elapsed < TWO_SECONDS
