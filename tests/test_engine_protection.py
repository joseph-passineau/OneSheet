"""Tests for the display table with darkness, other posters and burn-in settings."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from random import Random

import pytest
from engine_helpers import start_unknown
from idle_helpers import make_poster, make_title

from onesheet.darkness import DarkReason
from onesheet.display_content import DisplayContent, DisplayState, Timing
from onesheet.engine import Engine
from onesheet.idle import IdlePoster
from onesheet.settings import (
    Dimming,
    IdleKind,
    IdleSettings,
    PlayingSettings,
    ProtectionSettings,
    Settings,
)
from onesheet.titles import Title

DAY = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
NIGHT = datetime(2026, 12, 20, 23, 30, tzinfo=UTC)
SECOND = timedelta(seconds=1)
PREVIOUSLY_SHOWN = IdleKind.PREVIOUSLY_SHOWN


def _protection(
    *,
    dim: Dimming = Dimming.PLAYING,
    night: bool = False,
    dark_after: int | None = None,
) -> ProtectionSettings:
    return ProtectionSettings.model_validate(
        {
            "dim": dim,
            "shift": False,
            "night": night,
            "dark_after_minutes": dark_after,
        }
    )


def _settings(protection: ProtectionSettings, playing: PlayingSettings | None = None) -> Settings:
    return Settings(
        idle=IdleSettings(kinds=(PREVIOUSLY_SHOWN,)),
        playing=PlayingSettings() if playing is None else playing,
        protection=protection,
    )


def _poster(tmdb_id: int, path: str) -> IdlePoster:
    title = make_title(tmdb_id, f"Film {tmdb_id}", poster=path, certification="G")
    return make_poster(title, PREVIOUSLY_SHOWN)


def _known_title() -> Title:
    return make_title(
        10,
        "The Last Lighthouse",
        poster="/p0.jpg",
        other_poster_paths=("/p1.jpg",),
    )


def test_a_known_title_takes_its_posters_on_the_chosen_schedule() -> None:
    playing = PlayingSettings(other_posters=True, minutes_per_poster=5)
    engine = Engine(
        timing=Timing(first_minute=timedelta(0), minute=timedelta(seconds=1)),
        random_source=Random(1),
    )
    engine.set_idle({}, _settings(_protection(), playing))
    engine.pick(_known_title(), DAY)

    first = engine.state(DAY)
    unchanged = engine.state(DAY + timedelta(seconds=4))
    changed = engine.state(DAY + timedelta(seconds=5))

    assert first.content.state is DisplayState.NOW_PLAYING
    assert first.content.shift is False
    assert first.content.poster is not None
    assert first.content.poster.path == "/p0.jpg"
    assert unchanged.content.poster is not None
    assert unchanged.content.poster.path == "/p0.jpg"
    assert changed.content.poster is not None
    assert changed.content.poster.path == "/p1.jpg"


def test_a_title_starts_from_its_first_poster_each_time_it_starts() -> None:
    settings = _settings(_protection(), PlayingSettings(minutes_per_poster=5))
    engine = Engine(
        timing=Timing(first_minute=timedelta(0), minute=timedelta(seconds=1)),
        random_source=Random(1),
    )
    engine.set_idle({}, settings)
    title = _known_title()
    start = DAY
    engine.pick(title, start)
    content = engine.state(start).content
    assert content.poster is not None and content.poster.path == "/p0.jpg"
    for offset in range(1, 6):
        content = engine.state(start + timedelta(seconds=offset)).content
    poster = content.poster
    assert poster is not None
    assert poster.path == "/p1.jpg"

    engine.end_pick()
    assert engine.state(start + timedelta(seconds=7)).content.state is DisplayState.NOTICE
    next_evening = start + timedelta(days=1)
    engine.pick(title, next_evening)
    restarted = engine.state(next_evening).content
    assert restarted.poster is not None and restarted.poster.path == "/p0.jpg"

    engine.end_pick()
    assert engine.state(next_evening + timedelta(seconds=1)).content.state is DisplayState.NOTICE
    unknown_at = next_evening + timedelta(seconds=2)
    start_unknown(engine, unknown_at)
    engine.state(unknown_at)
    unknown = engine.state(unknown_at + timedelta(seconds=10)).content
    assert unknown.state is DisplayState.NOTICE
    engine.pick(title, unknown_at + timedelta(seconds=20))
    after_unknown = engine.state(unknown_at + timedelta(seconds=20)).content
    assert after_unknown.poster is not None and after_unknown.poster.path == "/p0.jpg"


def test_turning_other_posters_off_keeps_the_main_poster() -> None:
    playing = PlayingSettings(other_posters=False, minutes_per_poster=5)
    engine = Engine(
        timing=Timing(first_minute=timedelta(0), minute=timedelta(seconds=1)),
        random_source=Random(1),
    )
    engine.set_idle({}, _settings(_protection(), playing))
    engine.pick(_known_title(), DAY)
    first = engine.state(DAY)
    assert first.content.poster is not None
    assert first.content.poster.path == "/p0.jpg"
    later = engine.state(DAY + timedelta(minutes=10))
    assert later.content.poster is not None
    assert later.content.poster.path == "/p0.jpg"


def test_an_unknown_title_lights_a_dark_night_screen() -> None:
    protection = _protection(night=True, dark_after=120)
    engine = Engine(timing=Timing(first_minute=timedelta(0)), random_source=Random(1))
    engine.set_idle({PREVIOUSLY_SHOWN: [_poster(1, "/i.jpg")]}, _settings(protection))
    dark = engine.state(NIGHT)
    assert dark.content.state is DisplayState.DARK
    assert dark.dark_reason is DarkReason.NIGHT

    start_unknown(engine, NIGHT)
    engine.state(NIGHT)
    lit = engine.state(NIGHT + timedelta(seconds=10))
    assert lit.content.state is DisplayState.IDLE
    assert lit.content.ask is not None
    assert lit.dark_reason is None


def test_the_first_minute_is_welcome_even_at_night() -> None:
    protection = _protection(night=True, dark_after=120)
    engine = Engine(random_source=Random(1))
    engine.set_idle(
        {PREVIOUSLY_SHOWN: [_poster(1, "/i.jpg")]},
        _settings(protection),
    )
    welcome = engine.state(NIGHT)
    assert welcome.content.state is DisplayState.NOTICE
    assert welcome.content.marquee == "Welcome"
    assert welcome.dark_reason is None
    after = engine.state(NIGHT + timedelta(minutes=1))
    assert after.content.state is DisplayState.DARK
    assert after.dark_reason is DarkReason.NIGHT


def test_no_idle_kind_chosen_stays_dark_even_after_light_up() -> None:
    settings = Settings(
        idle=IdleSettings(kinds=()),
        protection=_protection(night=False, dark_after=None),
    )
    engine = Engine(timing=Timing(first_minute=timedelta(0)), random_source=Random(1))
    engine.set_idle({}, settings)
    dark = engine.state(DAY)
    assert dark.content.state is DisplayState.DARK
    assert dark.dark_reason is None

    engine.light_up()
    still_dark = engine.state(DAY + SECOND)
    assert still_dark.content.state is DisplayState.DARK
    assert still_dark.dark_reason is None


def test_quiet_and_light_up_use_the_shortened_minute_and_pause_the_rotation() -> None:
    settings = Settings(
        idle=IdleSettings(kinds=(PREVIOUSLY_SHOWN,)),
        playing=PlayingSettings(),
        protection=_protection(night=False, dark_after=30),
    )
    posters = [_poster(1, "/a.jpg"), _poster(2, "/b.jpg")]
    engine = Engine(
        timing=Timing(first_minute=timedelta(0), minute=timedelta(seconds=1)),
        random_source=Random(1),
    )
    engine.set_idle({PREVIOUSLY_SHOWN: posters}, settings)
    first = engine.state(DAY)
    assert first.content.state is DisplayState.IDLE
    assert first.content.poster is not None
    first_path = first.content.poster.path

    for offset in range(1, 30):
        assert engine.state(DAY + SECOND * offset).content.state is DisplayState.IDLE
    dark = engine.state(DAY + SECOND * 30)
    assert dark.content.state is DisplayState.DARK
    assert dark.dark_reason is DarkReason.QUIET

    engine.light_up()
    lit = engine.state(DAY + SECOND * 31)
    assert lit.content.state is DisplayState.IDLE
    assert lit.content.poster is not None
    assert lit.content.poster.path != first_path
    for offset in range(32, 60):
        assert engine.state(DAY + SECOND * offset).content.state is DisplayState.IDLE
    dark_again = engine.state(DAY + SECOND * 60)
    assert dark_again.content.state is DisplayState.DARK
    assert dark_again.dark_reason is DarkReason.QUIET


def _content_for(scenario: str, protection: ProtectionSettings) -> DisplayContent:
    night_scenario = scenario == "dark"
    if night_scenario:
        protection = ProtectionSettings(
            shift=protection.shift,
            dim=protection.dim,
            dark_after_minutes=protection.dark_after_minutes,
            night=True,
            night_from=time(0, 0),
            night_to=time(23, 59),
        )
    timing = Timing(
        first_minute=timedelta(minutes=1) if scenario == "welcome" else timedelta(0),
        minute=SECOND,
    )
    engine = Engine(timing=timing, random_source=Random(1))
    engine.set_idle(
        {PREVIOUSLY_SHOWN: [_poster(1, "/i.jpg")]},
        _settings(protection),
    )
    if scenario == "known":
        engine.pick(_known_title(), DAY)
    elif scenario == "intermission":
        engine.pick(_known_title(), DAY)
        engine.pause_pick(DAY)
    elif scenario == "unknown":
        start_unknown(engine, DAY)
        engine.state(DAY)
        return engine.state(DAY + timedelta(seconds=10)).content
    return engine.state(DAY).content


@pytest.mark.parametrize("dim", [Dimming.NEVER, Dimming.PLAYING, Dimming.ALWAYS])
def test_each_dimming_value_on_each_kind_of_screen(dim: Dimming) -> None:
    scenarios = ("known", "intermission", "idle", "welcome", "unknown", "dark")
    for scenario in scenarios:
        protection = _protection(dim=dim, night=False, dark_after=None)
        content = _content_for(scenario, protection)
        if dim is Dimming.NEVER:
            expected = False
        elif dim is Dimming.ALWAYS:
            expected = True
        else:
            expected = scenario in ("known", "intermission")
        assert content.dimmed is expected, (dim, scenario)
        assert content.shift is False
