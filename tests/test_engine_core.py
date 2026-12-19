"""Tests for the engine: players, lookups, picking and being forgotten."""

from __future__ import annotations

from datetime import timedelta

from engine_helpers import (
    HOLLOW_ORBIT,
    LIGHTHOUSE,
    NIGHT_EXPRESS,
    PLAYER,
    T0,
    connection_entry,
    film_media,
    matched,
    media_entry,
    player_entry,
    receiver_entry,
    resolve_film,
    start_film,
    tv_media,
)

from onesheet.cast.entries import Entry, Kind
from onesheet.display_content import DisplayState
from onesheet.engine import Engine
from onesheet.match_results import CATALOG_ERROR_RETRY, MatchRequest
from onesheet.matching import MatchReason, MatchResult
from onesheet.now_playing import ManualPick, MatchedPlayback
from onesheet.playback import ReportedTitle
from onesheet.titles import TitleKind


def test_player_name_is_learned_and_defaults_to_a_player() -> None:
    engine = Engine()
    engine.handle(receiver_entry(T0))
    engine.handle(media_entry(T0))
    assert engine.state(T0).choice is None

    before_name = engine.state(T0 + timedelta(seconds=10))
    assert before_name.player_name == "A player"
    assert before_name.reported_name == "The Last Lighthouse"

    engine.handle(player_entry(T0 + timedelta(seconds=11), "Living Room TV"))
    after_name = engine.state(T0 + timedelta(seconds=11))
    assert after_name.player_name == "Living Room TV"


def test_request_strips_episode_and_uses_whole_minutes() -> None:
    engine = Engine()
    engine.handle(receiver_entry(T0, "app-tv", "Example TV"))
    engine.handle(media_entry(T0, media=tv_media(2, 4, duration=1815.0)))

    requests = engine.match_requests(T0)
    assert requests == [
        MatchRequest(
            reported=ReportedTitle(name="Hollow Orbit", kind=TitleKind.TV),
            duration_minutes=30,
        )
    ]
    assert requests[0].reported.season is None
    assert requests[0].reported.episode is None


def test_lookup_runs_once_and_waits_for_result() -> None:
    engine = Engine()
    start_film(engine)

    assert engine.state(T0).choice is None
    requests = engine.match_requests(T0)
    assert len(requests) == 1
    assert engine.match_requests(T0) == []
    unknown = engine.state(T0 + timedelta(seconds=10))
    assert isinstance(unknown.choice, MatchedPlayback)
    assert unknown.choice.title is None
    engine.match_finished(requests[0], matched(LIGHTHOUSE), T0 + timedelta(seconds=10))
    assert engine.match_requests(T0 + timedelta(seconds=10)) == []

    found = engine.state(T0 + timedelta(seconds=10))
    assert isinstance(found.choice, MatchedPlayback)
    assert found.choice.title == LIGHTHOUSE


def test_new_episode_or_new_position_reuses_lookup() -> None:
    engine = Engine()
    engine.handle(receiver_entry(T0, "app-tv", "Example TV"))
    engine.handle(media_entry(T0, media=tv_media(2, 4), session=1))
    first = engine.match_requests(T0)
    engine.match_finished(first[0], matched(HOLLOW_ORBIT), T0)

    engine.handle(
        media_entry(T0 + timedelta(seconds=5), media=tv_media(2, 4), current=60.0, session=1)
    )
    assert engine.match_requests(T0 + timedelta(seconds=5)) == []

    engine.handle(media_entry(T0 + timedelta(seconds=10), media=tv_media(2, 5), session=2))
    assert engine.match_requests(T0 + timedelta(seconds=10)) == []
    state = engine.state(T0 + timedelta(seconds=10))
    assert isinstance(state.choice, MatchedPlayback)
    assert state.choice.title == HOLLOW_ORBIT


def test_results_are_reused_for_24_hours_then_forgotten() -> None:
    engine = Engine()
    start_film(engine)
    requests = engine.match_requests(T0)
    engine.match_finished(requests[0], matched(LIGHTHOUSE), T0)

    just_before = T0 + timedelta(hours=24) - timedelta(seconds=1)
    engine.handle(media_entry(just_before, current=3600.0))
    assert engine.match_requests(just_before) == []

    at_expiry = T0 + timedelta(hours=24)
    assert engine.match_requests(at_expiry) == [
        MatchRequest(
            reported=ReportedTitle(name="The Last Lighthouse", kind=TitleKind.MOVIE, year=2024),
            duration_minutes=132,
        )
    ]


def test_catalog_error_retried_after_one_minute_only_if_still_needed() -> None:
    engine = Engine()
    start_film(engine)
    request = engine.match_requests(T0)[0]
    error = MatchResult(
        title=None,
        reason=MatchReason.CATALOG_ERROR,
        candidates=[],
        suggestions=[],
        error="offline",
    )
    engine.match_finished(request, error, T0)
    assert engine.match_requests(T0 + CATALOG_ERROR_RETRY - timedelta(seconds=1)) == []
    assert engine.match_requests(T0 + CATALOG_ERROR_RETRY) == [request]
    assert engine.match_requests(T0 + CATALOG_ERROR_RETRY) == []

    engine2 = Engine()
    start_film(engine2)
    request2 = engine2.match_requests(T0)[0]
    engine2.match_finished(request2, error, T0)
    engine2.handle(media_entry(T0 + timedelta(seconds=10), media={}, state="IDLE"))
    assert engine2.match_requests(T0 + CATALOG_ERROR_RETRY) == []


def test_short_connection_loss_keeps_display_and_long_loss_stops_player() -> None:
    engine = Engine()
    start_film(engine)
    resolve_film(engine)
    film = engine.state(T0).content
    assert film.state is DisplayState.NOW_PLAYING

    engine.handle(connection_entry(T0 + timedelta(seconds=1), "DISCONNECTED"))
    at_one_minute = T0 + timedelta(minutes=1)
    held = engine.state(at_one_minute).content
    assert (held.state, held.marquee, held.poster) == (film.state, film.marquee, film.poster)
    engine.handle(connection_entry(at_one_minute, "CONNECTED"))
    later = T0 + timedelta(minutes=5)
    engine.handle(media_entry(later, current=300.0))
    assert engine.state(later).content.state is DisplayState.NOW_PLAYING

    lost = later + timedelta(seconds=1)
    engine.handle(connection_entry(lost, "DISCONNECTED"))
    before_two_minutes = lost + timedelta(minutes=2) - timedelta(seconds=1)
    assert engine.state(before_two_minutes).content.poster is not None
    at_two_minutes = lost + timedelta(minutes=2)
    assert engine.match_requests(at_two_minutes) == []
    assert engine.state(at_two_minutes).content.poster is not None
    stopped = engine.state(at_two_minutes + timedelta(seconds=10))
    assert stopped.content.state is DisplayState.NOTICE
    assert stopped.content.marquee == "Welcome"


def test_non_text_connection_status_counts_as_disconnected() -> None:
    statuses: list[object] = [[], {}]
    for status in statuses:
        engine = Engine()
        start_film(engine)
        resolve_film(engine)
        assert engine.state(T0).content.poster is not None
        lost = T0 + timedelta(seconds=1)
        engine.handle(
            Entry(
                time=lost,
                kind=Kind.CONNECTION,
                player=PLAYER,
                data={"status": status},
            )
        )
        assert engine.state(lost + timedelta(minutes=2)).content.poster is not None
        stopped = engine.state(lost + timedelta(minutes=2) + timedelta(seconds=10))
        assert stopped.content.state is DisplayState.NOTICE


def test_connecting_again_clears_a_disconnection() -> None:
    engine = Engine()
    start_film(engine)
    resolve_film(engine)
    engine.handle(connection_entry(T0 + timedelta(seconds=1), "DISCONNECTED"))
    engine.handle(connection_entry(T0 + timedelta(minutes=1), "CONNECTING"))

    at_three_minutes = T0 + timedelta(minutes=3)
    assert engine.state(at_three_minutes).content.poster is not None
    assert engine.match_requests(at_three_minutes) == []


def test_manual_pick_snapshot_pause_resume_end_and_no_pick_noop() -> None:
    engine = Engine()
    engine.pause_pick(T0)
    engine.resume_pick(T0)
    engine.end_pick()
    assert engine.state(T0).content.marquee == "Welcome"

    start_film(engine)
    resolve_film(engine)
    assert engine.state(T0).content.state is DisplayState.NOW_PLAYING
    netflix_time = T0 + timedelta(seconds=20)
    engine.handle(receiver_entry(netflix_time, "app-netflix", "Netflix"))
    engine.handle(media_entry(netflix_time, media={"contentId": "netflix-1"}, session=2))
    assert engine.state(netflix_time).content.state is DisplayState.NOW_PLAYING
    unknown_time = netflix_time + timedelta(seconds=10)
    assert engine.state(unknown_time).content.state is DisplayState.NOTICE

    engine.pick(NIGHT_EXPRESS, unknown_time)
    picked = engine.state(unknown_time)
    assert isinstance(picked.choice, ManualPick)
    assert picked.choice.title == NIGHT_EXPRESS
    assert picked.choice.player_snapshot == {PLAYER: None}

    paused_at = unknown_time + timedelta(seconds=5)
    engine.pause_pick(paused_at)
    assert engine.state(paused_at).content.state is DisplayState.INTERMISSION
    resumed_at = paused_at + timedelta(seconds=5)
    engine.resume_pick(resumed_at)
    assert engine.state(resumed_at).content.state is DisplayState.NOW_PLAYING
    engine.end_pick()
    ended = engine.state(resumed_at)
    assert ended.content.marquee == "Now playing"
    assert ended.content.notice is not None


def test_pick_is_forgotten_when_choose_returns_something_else() -> None:
    engine = Engine()
    start_film(engine)
    resolve_film(engine)
    pick_at = T0 + timedelta(seconds=5)
    engine.pick(NIGHT_EXPRESS, pick_at)
    active = engine.state(pick_at)
    assert isinstance(active.choice, ManualPick)

    changed = T0 + timedelta(seconds=25)
    engine.handle(receiver_entry(changed, "app-other", "Other Movies"))
    engine.handle(media_entry(changed, film_media("Hollow Orbit", metadata_type=2), session=2))
    other_request = engine.match_requests(changed)[0]
    engine.match_finished(other_request, matched(HOLLOW_ORBIT), changed)
    state = engine.state(changed + timedelta(seconds=1))
    assert isinstance(state.choice, MatchedPlayback)
    assert state.choice.title == HOLLOW_ORBIT

    back = changed + timedelta(seconds=2)
    engine.handle(receiver_entry(back, "app-movies", "Example Movies"))
    engine.handle(media_entry(back, film_media(), session=3))
    assert engine.match_requests(back) == []
    back_state = engine.state(back + timedelta(seconds=1))
    assert isinstance(back_state.choice, MatchedPlayback)
    assert back_state.choice.title == LIGHTHOUSE
