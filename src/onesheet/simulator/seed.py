"""Put made-up history and lists into the simulator's in-memory database."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import date, datetime, timedelta

from onesheet.cast.entries import Entry, Kind
from onesheet.engine import Engine
from onesheet.history import History
from onesheet.play_counter import Play, PlaySource
from onesheet.settings import IdleKind, IdleSettings, SettingsStore, SetupSettings
from onesheet.simulator.catalog import (
    COPPER_TIDE,
    HOLLOW_ORBIT,
    INK_AND_EMBER,
    LIGHTHOUSE,
    NIGHT_EXPRESS,
    NORTHBOUND,
    PAPER_FOXES,
    PAPER_MOON,
    QUIET_MERIDIAN,
    SMALL_HOURS,
    TITLES,
    VELVET_STATIC,
)
from onesheet.simulator.scenarios import PLAYER_ONE, PLAYER_TWO
from onesheet.title_cache import TitleCache
from onesheet.titles import Title
from onesheet.tmdb import POSTER_LANGUAGE

HISTORY_TITLES = (
    PAPER_FOXES,
    LIGHTHOUSE,
    HOLLOW_ORBIT,
    NIGHT_EXPRESS,
    VELVET_STATIC,
    QUIET_MERIDIAN,
    PAPER_MOON,
)
COMING_SOON = (
    (INK_AND_EMBER, 20),
    (NORTHBOUND, 45),
    (QUIET_MERIDIAN, 70),
)
JUST_RELEASED = (
    (VELVET_STATIC, -5),
    (PAPER_FOXES, -10),
    (LIGHTHOUSE, -20),
    (SMALL_HOURS, -30),
    (COPPER_TIDE, -40),
)
PLAYER_THREE = "00000000-0000-0000-0000-000000000003"
SIMULATED_PLAYERS = (
    (PLAYER_ONE, "Living room TV", "cast"),
    (PLAYER_TWO, "Basement projector", "cast"),
    (PLAYER_THREE, "Kitchen speaker", "audio"),
)


def seed_simulator_players(engine: Engine, now: datetime) -> None:
    """Teach the engine three made-up players, one of them a speaker."""
    for identifier, name, cast_type in SIMULATED_PLAYERS:
        entry = Entry(
            time=now,
            kind=Kind.PLAYER,
            player=identifier,
            data={"name": name, "cast_type": cast_type},
        )
        engine.handle(entry)


def _seed_titles(today: date, now: datetime) -> dict[int, Title]:
    releases = {title.tmdb_id: offset for title, offset in (*COMING_SOON, *JUST_RELEASED)}
    titles: dict[int, Title] = {}
    for title in TITLES:
        offset = releases.get(title.tmdb_id)
        release = None if offset is None else today + timedelta(days=offset)
        titles[title.tmdb_id] = replace(title, release_date=release)
    return titles


def _save_history(history: History, now: datetime) -> None:
    for index, title in enumerate(HISTORY_TITLES):
        last_shown = now - timedelta(days=index, hours=2)
        runtime = title.runtime or timedelta(minutes=30)
        play = Play(
            identifier=f"sim-history-{title.tmdb_id}",
            kind=title.kind,
            tmdb_id=title.tmdb_id,
            started_at=last_shown - runtime,
            last_shown_at=last_shown,
            counted=runtime,
            source=PlaySource.CAST,
            reported_title=title.name,
            app_name="Simulator",
            player_name="Living room TV",
        )
        history.save(play)


def _save_lists(cache: TitleCache, now: datetime) -> None:
    cache.save_list(
        IdleKind.COMING_SOON.value,
        [title.tmdb_id for title, _offset in COMING_SOON],
        now,
    )
    cache.save_list(
        IdleKind.JUST_RELEASED.value,
        [title.tmdb_id for title, _offset in JUST_RELEASED],
        now,
    )


def seed_simulator(
    connection: sqlite3.Connection,
    now: datetime,
    *,
    real_titles: bool = False,
    empty: bool = False,
    setup: bool = False,
) -> None:
    """Fill the simulator database with made-up history and lists."""
    SettingsStore(connection).save_setup(SetupSettings(done=not setup))
    if empty:
        return
    titles = _seed_titles(now.date(), now)
    cache = TitleCache(connection)
    for title in titles.values():
        cache.save_title(title, POSTER_LANGUAGE, now)
    _save_history(History(connection), now)
    if real_titles:
        SettingsStore(connection).save_idle(
            IdleSettings(
                kinds=(
                    IdleKind.PREVIOUSLY_SHOWN,
                    IdleKind.COMING_SOON,
                    IdleKind.JUST_RELEASED,
                )
            )
        )
        return
    _save_lists(cache, now)
