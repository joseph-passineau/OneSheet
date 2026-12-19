"""Tests for taking turns between a title's posters."""

from __future__ import annotations

from datetime import datetime, timedelta

from onesheet.poster_turns import PosterTurns
from onesheet.settings import PlayingSettings
from onesheet.titles import Title, TitleKind


def _title(
    paths: tuple[str, ...] = ("/p1.jpg", "/p2.jpg", "/p3.jpg", "/p4.jpg"),
) -> Title:
    return Title(
        kind=TitleKind.MOVIE,
        tmdb_id=10,
        name="The Last Lighthouse",
        poster_path="/p0.jpg",
        other_poster_paths=paths,
    )


def test_posters_change_every_chosen_interval_and_start_over() -> None:
    for minutes in (5, 10, 20, 30):
        turns = PosterTurns()
        settings = PlayingSettings(minutes_per_poster=minutes)
        title = _title()
        paths = ["/p0.jpg", "/p1.jpg", "/p2.jpg", "/p3.jpg", "/p4.jpg"]
        start = datetime(2026, 12, 19, 20, 0)
        assert turns.current(title, settings, start) == paths[0]
        for index in range(1, 15):
            before = start + timedelta(minutes=minutes * index - 1)
            assert turns.current(title, settings, before) == paths[(index - 1) % len(paths)]
            at = start + timedelta(minutes=minutes * index)
            assert turns.current(title, settings, at) == paths[index % len(paths)]


def test_posters_continue_during_a_pause_and_another_title_starts_over() -> None:
    turns = PosterTurns()
    settings = PlayingSettings()
    first = _title()
    start = datetime(2026, 12, 19, 20, 0)
    assert turns.current(first, settings, start) == "/p0.jpg"
    assert turns.current(first, settings, start + timedelta(minutes=9)) == "/p0.jpg"
    assert turns.current(first, settings, start + timedelta(minutes=10)) == "/p1.jpg"
    paused = start + timedelta(minutes=25)
    assert turns.current(first, settings, paused) == "/p2.jpg"
    assert turns.current(first, settings, paused + timedelta(minutes=5)) == "/p3.jpg"

    other = Title(
        kind=TitleKind.MOVIE,
        tmdb_id=11,
        name="Night Express",
        poster_path="/n0.jpg",
        other_poster_paths=("/n1.jpg",),
    )
    assert turns.current(other, settings, paused + timedelta(minutes=6)) == "/n0.jpg"


def test_the_next_episode_of_the_same_show_keeps_the_turn() -> None:
    turns = PosterTurns()
    settings = PlayingSettings()
    start = datetime(2026, 12, 19, 20, 0)
    first_episode = Title(
        kind=TitleKind.TV,
        tmdb_id=20,
        name="Hollow Orbit",
        poster_path="/s0.jpg",
        other_poster_paths=("/s1.jpg", "/s2.jpg"),
    )
    assert turns.current(first_episode, settings, start) == "/s0.jpg"
    assert turns.current(first_episode, settings, start + timedelta(minutes=10)) == "/s1.jpg"
    next_episode = Title(
        kind=TitleKind.TV,
        tmdb_id=20,
        name="Hollow Orbit",
        poster_path="/s0.jpg",
        other_poster_paths=("/s1.jpg", "/s2.jpg"),
    )
    at_15 = start + timedelta(minutes=15)
    assert turns.current(next_episode, settings, at_15) == "/s1.jpg"
    assert turns.current(next_episode, settings, at_15 + timedelta(minutes=5)) == "/s2.jpg"


def test_turning_off_other_posters_or_having_one_always_shows_the_first() -> None:
    turns = PosterTurns()
    start = datetime(2026, 12, 19, 20, 0)
    title = _title()
    off = PlayingSettings(other_posters=False)
    for minutes in (0, 10, 30, 120):
        assert turns.current(title, off, start + timedelta(minutes=minutes)) == "/p0.jpg"

    single = _title(())
    on = PlayingSettings()
    for minutes in (0, 10, 30, 120):
        assert turns.current(single, on, start + timedelta(minutes=minutes)) == "/p0.jpg"
    assert (
        turns.current(
            Title(kind=TitleKind.MOVIE, tmdb_id=10, name="No poster"),
            on,
            start,
        )
        is None
    )


def test_a_whole_two_hour_ten_minute_film_takes_its_turns() -> None:
    turns = PosterTurns()
    settings = PlayingSettings(minutes_per_poster=10)
    title = _title()
    start = datetime(2026, 12, 19, 20, 0)
    paths = ["/p0.jpg", "/p1.jpg", "/p2.jpg", "/p3.jpg", "/p4.jpg"]
    seen = []
    for minute in range(0, 131):
        now = start + timedelta(minutes=minute)
        path = turns.current(title, settings, now)
        expected = paths[(minute // 10) % len(paths)]
        assert path == expected
        if minute % 10 == 0:
            seen.append(path)
    assert seen == [
        "/p0.jpg",
        "/p1.jpg",
        "/p2.jpg",
        "/p3.jpg",
        "/p4.jpg",
        "/p0.jpg",
        "/p1.jpg",
        "/p2.jpg",
        "/p3.jpg",
        "/p4.jpg",
        "/p0.jpg",
        "/p1.jpg",
        "/p2.jpg",
        "/p3.jpg",
    ]
