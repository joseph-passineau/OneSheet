"""One test that follows an evening through the engine."""

from __future__ import annotations

from datetime import datetime, timedelta

from engine_helpers import (
    HOLLOW_ORBIT,
    NIGHT_EXPRESS,
    T0,
    matched,
    media_entry,
    receiver_entry,
    resolve_film,
    start_film,
    tv_media,
)

from onesheet.display_content import DisplayState
from onesheet.engine import Engine
from onesheet.now_playing import ManualPick


def _film_pause_and_unknown_app(engine: Engine) -> datetime:
    start_film(engine)
    resolve_film(engine)
    assert engine.state(T0).content.poster is not None

    pause_time = T0 + timedelta(minutes=45)
    engine.handle(media_entry(pause_time, state="PAUSED", current=2700.0))
    paused = engine.state(pause_time)
    assert paused.content.state is DisplayState.INTERMISSION

    netflix_time = T0 + timedelta(minutes=130)
    engine.handle(receiver_entry(netflix_time, "app-netflix", "Netflix"))
    engine.handle(
        media_entry(netflix_time, media={"contentId": "netflix-1"}, current=10.0, session=2)
    )
    assert engine.state(netflix_time).content.state is DisplayState.INTERMISSION
    held = engine.state(netflix_time + timedelta(seconds=5))
    assert held.content.state is DisplayState.INTERMISSION
    unknown_time = netflix_time + timedelta(seconds=10)
    unknown = engine.state(unknown_time)
    assert unknown.content.state is DisplayState.NOTICE
    assert unknown.content.notice is not None
    assert "Netflix is playing" in unknown.content.notice.lines[0]
    return unknown_time


def _pick_then_end_pick(engine: Engine, unknown_time: datetime) -> datetime:
    pick_time = unknown_time + timedelta(minutes=11)
    engine.pick(NIGHT_EXPRESS, pick_time)
    picked = engine.state(pick_time)
    assert isinstance(picked.choice, ManualPick)
    assert picked.content.poster is not None
    assert picked.content.poster.title == "Night Express"

    end_time = pick_time + timedelta(minutes=5)
    engine.end_pick()
    ended = engine.state(end_time)
    assert ended.content.state is DisplayState.NOTICE
    assert ended.content.notice is not None
    assert "Netflix is playing" in ended.content.notice.lines[0]
    return end_time


def _start_tv(engine: Engine, after: datetime) -> datetime:
    tv_time = after + timedelta(minutes=1)
    engine.handle(receiver_entry(tv_time, "app-tv", "Example TV"))
    engine.handle(media_entry(tv_time, media=tv_media(2, 4), session=3))
    requests = engine.match_requests(tv_time)
    assert len(requests) == 1
    engine.match_finished(requests[0], matched(HOLLOW_ORBIT), tv_time)
    episode = engine.state(tv_time)
    assert episode.content.marquee == "Now playing"
    assert episode.content.poster is not None
    assert episode.content.poster.title == "Hollow Orbit"
    assert ("Season 2", "Episode 4") in episode.content.facts
    return tv_time


def _two_tv_episodes(engine: Engine, tv_time: datetime) -> None:
    episode_end = tv_time + timedelta(minutes=30)
    engine.handle(media_entry(episode_end, media={}, state="IDLE", current=1800.0, session=3))
    assert engine.match_requests(episode_end) == []
    for offset in (0, 2, 4):
        during_gap = engine.state(episode_end + timedelta(seconds=offset))
        assert during_gap.content.marquee == "Now playing"
        assert during_gap.content.poster is not None
        assert during_gap.content.poster.title == "Hollow Orbit"
        assert during_gap.content.notice is None

    next_start = episode_end + timedelta(seconds=5)
    engine.handle(media_entry(next_start, media=tv_media(2, 5), session=4))
    assert engine.match_requests(next_start) == []
    second = engine.state(next_start)
    assert second.content.marquee == "Now playing"
    assert second.content.poster is not None
    assert second.content.poster.title == "Hollow Orbit"
    assert ("Season 2", "Episode 5") in second.content.facts
    assert second.content.notice is None


def test_evening_film_pause_unknown_pick_end_and_two_tv_episodes() -> None:
    engine = Engine()
    unknown_time = _film_pause_and_unknown_app(engine)
    end_time = _pick_then_end_pick(engine, unknown_time)
    tv_time = _start_tv(engine, end_time)
    _two_tv_episodes(engine, tv_time)
