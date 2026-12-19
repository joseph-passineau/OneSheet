"""Tests for taking turns between a title's posters."""

from __future__ import annotations

from datetime import datetime, timedelta

from onesheet.poster_turns import PosterTurns
from onesheet.settings import PlayingSettings
from onesheet.titles import Title, TitleKind

STEP = timedelta(seconds=5)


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


def _advance(
    turns: PosterTurns,
    title: Title,
    settings: PlayingSettings,
    start: datetime,
    end: datetime,
) -> str | None:
    path = turns.current(title, settings, start)
    now = start
    while now < end:
        now = min(now + STEP, end)
        path = turns.current(title, settings, now)
    return path


def test_posters_change_every_chosen_interval_and_start_over() -> None:
    for minutes in (5, 10, 20, 30):
        turns = PosterTurns()
        settings = PlayingSettings(minutes_per_poster=minutes)
        title = _title()
        paths = ["/p0.jpg", "/p1.jpg", "/p2.jpg", "/p3.jpg", "/p4.jpg"]
        start = datetime(2026, 12, 19, 20, 0)
        total = start + timedelta(minutes=minutes * 14)
        now = start
        while now <= total:
            elapsed = now - start
            expected = paths[int(elapsed // timedelta(minutes=minutes)) % len(paths)]
            assert turns.current(title, settings, now) == expected
            now += STEP


def test_posters_continue_during_a_pause_and_another_title_starts_over() -> None:
    turns = PosterTurns()
    settings = PlayingSettings()
    first = _title()
    start = datetime(2026, 12, 19, 20, 0)
    assert turns.current(first, settings, start) == "/p0.jpg"
    nine = start + timedelta(minutes=9)
    assert _advance(turns, first, settings, start, nine) == "/p0.jpg"
    ten = start + timedelta(minutes=10)
    assert _advance(turns, first, settings, nine, ten) == "/p1.jpg"
    paused = start + timedelta(minutes=25)
    assert _advance(turns, first, settings, ten, paused) == "/p2.jpg"
    assert _advance(turns, first, settings, paused, paused + timedelta(minutes=5)) == "/p3.jpg"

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
    ten = start + timedelta(minutes=10)
    assert _advance(turns, first_episode, settings, start, ten) == "/s1.jpg"
    next_episode = Title(
        kind=TitleKind.TV,
        tmdb_id=20,
        name="Hollow Orbit",
        poster_path="/s0.jpg",
        other_poster_paths=("/s1.jpg", "/s2.jpg"),
    )
    at_15 = start + timedelta(minutes=15)
    assert _advance(turns, next_episode, settings, ten, at_15) == "/s1.jpg"
    assert _advance(turns, next_episode, settings, at_15, at_15 + timedelta(minutes=5)) == "/s2.jpg"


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


def test_time_while_other_posters_are_off_still_counts() -> None:
    turns = PosterTurns()
    start = datetime(2026, 12, 19, 20, 0)
    title = _title()
    off = PlayingSettings(other_posters=False, minutes_per_poster=10)
    on = PlayingSettings(other_posters=True, minutes_per_poster=10)
    assert turns.current(title, off, start) == "/p0.jpg"
    assert _advance(turns, title, off, start, start + timedelta(minutes=10)) == "/p0.jpg"
    assert turns.current(title, on, start + timedelta(minutes=10)) == "/p1.jpg"


def test_forward_and_backward_clock_jumps_follow_added_time() -> None:
    start = datetime(2026, 12, 19, 20, 0)
    settings = PlayingSettings(minutes_per_poster=10)
    title = _title()

    forward = PosterTurns()
    assert forward.current(title, settings, start) == "/p0.jpg"
    jumped = start.replace(year=2029)
    assert forward.current(title, settings, jumped) == "/p0.jpg"

    backward = PosterTurns()
    assert _advance(backward, title, settings, start, start + timedelta(minutes=10)) == "/p1.jpg"
    assert backward.current(title, settings, start + timedelta(minutes=5)) == "/p1.jpg"
    assert (
        _advance(
            backward,
            title,
            settings,
            start + timedelta(minutes=5),
            start + timedelta(minutes=14, seconds=55),
        )
        == "/p1.jpg"
    )
    assert (
        _advance(
            backward,
            title,
            settings,
            start + timedelta(minutes=15),
            start + timedelta(minutes=15),
        )
        == "/p2.jpg"
    )


def test_a_title_is_forgotten_between_plays() -> None:
    turns = PosterTurns()
    settings = PlayingSettings(minutes_per_poster=10)
    title = _title()
    start = datetime(2026, 12, 19, 20, 0)
    assert _advance(turns, title, settings, start, start + timedelta(minutes=10)) == "/p1.jpg"
    turns.forget()
    assert turns.current(title, settings, start + timedelta(days=1)) == "/p0.jpg"


def test_a_whole_two_hour_ten_minute_film_takes_its_turns() -> None:
    turns = PosterTurns()
    settings = PlayingSettings(minutes_per_poster=10)
    title = _title()
    start = datetime(2026, 12, 19, 20, 0)
    paths = ["/p0.jpg", "/p1.jpg", "/p2.jpg", "/p3.jpg", "/p4.jpg"]
    seen = []
    total_seconds = 130 * 60
    for seconds in range(0, total_seconds + 1, 5):
        now = start + timedelta(seconds=seconds)
        path = turns.current(title, settings, now)
        expected = paths[(seconds // 600) % len(paths)]
        assert path == expected
        if seconds % 600 == 0:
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
