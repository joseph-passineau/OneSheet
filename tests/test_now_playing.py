"""Tests for choosing what is Now Playing."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from onesheet.now_playing import (
    ManualPick,
    MatchedPlayback,
    choose,
    estimated_end,
    pause,
    resume,
)
from onesheet.playback import Playback, PlaybackState
from onesheet.titles import Candidate, Title, TitleKind

T0 = datetime(2026, 12, 20, 20, 0, tzinfo=UTC)
MOVIE = Title(
    kind=TitleKind.MOVIE,
    tmdb_id=10,
    name="The Last Lighthouse",
    runtime=timedelta(minutes=100),
    certification="PG",
)
OTHER = Title(kind=TitleKind.MOVIE, tmdb_id=11, name="Night Express", runtime=timedelta(minutes=95))
SHOW = Title(kind=TitleKind.TV, tmdb_id=20, name="Hollow Orbit")
LONG = Title(
    kind=TitleKind.MOVIE,
    tmdb_id=12,
    name="A Very Long Film",
    runtime=timedelta(hours=8),
)
NEAR = Candidate(
    kind=TitleKind.MOVIE, tmdb_id=99, name="The Last Light", original_name="The Last Light"
)


def minutes(count: int) -> timedelta:
    return timedelta(minutes=count)


def make_playback(
    player: str = "p1",
    state: PlaybackState = PlaybackState.PLAYING,
    first_seen: datetime = T0,
) -> Playback:
    return Playback(
        player=player,
        state=state,
        updated_at=first_seen,
        first_seen_at=first_seen,
    )


def matched(
    title: Title | None,
    player: str = "p1",
    state: PlaybackState = PlaybackState.PLAYING,
    first_seen: datetime = T0,
) -> MatchedPlayback:
    suggestions = [NEAR] if title is None else []
    return MatchedPlayback(
        playback=make_playback(player, state, first_seen),
        title=title,
        suggestions=suggestions,
    )


def make_pick(
    title: Title = MOVIE,
    snapshot: dict[str, Title | None] | None = None,
) -> ManualPick:
    return ManualPick(title=title, picked_at=T0, player_snapshot=snapshot or {})


def test_pause_and_resume_twice_moves_the_estimated_end() -> None:
    pick = make_pick()
    assert estimated_end(pick, T0) == T0 + minutes(100)

    paused = pause(pick, T0 + minutes(10))
    assert pause(paused, T0 + minutes(12)) == paused
    assert estimated_end(paused, T0 + minutes(15)) == T0 + minutes(105)

    resumed = resume(paused, T0 + minutes(20))
    assert resume(resumed, T0 + minutes(21)) == resumed
    assert resumed.paused_at is None
    assert resumed.total_paused == minutes(10)
    assert estimated_end(resumed, T0 + minutes(40)) == T0 + minutes(110)

    paused_again = pause(resumed, T0 + minutes(30))
    assert estimated_end(paused_again, T0 + minutes(45)) == T0 + minutes(125)
    resumed_again = resume(paused_again, T0 + minutes(45))
    assert resumed_again.total_paused == minutes(25)
    assert estimated_end(resumed_again, T0 + minutes(50)) == T0 + minutes(125)


def test_estimated_end_is_unknown_without_runtime() -> None:
    assert estimated_end(make_pick(SHOW), T0) is None


def test_manual_pick_wins_until_its_estimated_end() -> None:
    pick = make_pick(snapshot={"p1": OTHER})
    cast = [matched(OTHER)]
    assert choose(cast, pick, T0 + minutes(99)) is pick
    assert choose(cast, pick, T0 + minutes(100)) is cast[0]


def test_paused_pick_does_not_end_at_the_original_end_time() -> None:
    pick = pause(make_pick(), T0 + minutes(90))
    assert choose([], pick, T0 + minutes(200)) is pick


def test_pick_without_runtime_ends_after_six_hours() -> None:
    pick = make_pick(SHOW)
    assert choose([], pick, T0 + timedelta(hours=6) - minutes(1)) is pick
    assert choose([], pick, T0 + timedelta(hours=6)) is None


def test_long_runtime_pick_is_not_limited_to_six_hours() -> None:
    pick = make_pick(LONG)
    assert choose([], pick, T0 + timedelta(hours=7)) is pick


def test_paused_pick_ends_after_six_hours_paused() -> None:
    pick = pause(make_pick(), T0 + minutes(10))
    almost_six = timedelta(hours=6) - minutes(1)
    assert choose([], pick, T0 + minutes(10) + almost_six) is pick
    assert choose([], pick, T0 + minutes(10) + timedelta(hours=6)) is None


def test_pick_ends_when_a_matched_player_changes_to_a_different_title() -> None:
    pick = make_pick(snapshot={"p1": MOVIE})
    same = [matched(MOVIE)]
    assert choose(same, pick, T0 + minutes(1)) is pick
    different = [matched(OTHER)]
    assert choose(different, pick, T0 + minutes(1)) is different[0]
    new_player = [matched(OTHER, player="p2")]
    assert choose(new_player, pick, T0 + minutes(1)) is new_player[0]


def test_pick_ends_when_an_unknown_title_player_stops() -> None:
    pick = make_pick(snapshot={"netflix": None})
    still_playing = [matched(None, player="netflix")]
    assert choose(still_playing, pick, T0 + minutes(1)) is pick
    assert choose([], pick, T0 + minutes(1)) is None


def test_pick_survives_a_matched_player_stopping() -> None:
    pick = make_pick(snapshot={"p1": MOVIE})
    assert choose([], pick, T0 + minutes(1)) is pick


def test_among_matched_playbacks_playing_wins_then_latest_first_seen() -> None:
    playing_early = matched(MOVIE, player="p1", first_seen=T0)
    paused_late = matched(
        OTHER,
        player="p2",
        state=PlaybackState.PAUSED,
        first_seen=T0 + minutes(5),
    )
    assert choose([paused_late, playing_early], None, T0) is playing_early

    playing_late = matched(OTHER, player="p2", first_seen=T0 + minutes(5))
    assert choose([playing_early, playing_late], None, T0) is playing_late

    paused_early = matched(
        MOVIE,
        player="p1",
        state=PlaybackState.PAUSED,
        first_seen=T0,
    )
    paused_latest = matched(
        OTHER,
        player="p2",
        state=PlaybackState.PAUSED,
        first_seen=T0 + minutes(5),
    )
    assert choose([paused_early, paused_latest], None, T0) is paused_latest


def test_matched_beats_unknown_and_unknown_follows_the_same_order() -> None:
    unknown_late = matched(None, player="p1", first_seen=T0 + minutes(5))
    matched_paused = matched(
        MOVIE,
        player="p2",
        state=PlaybackState.PAUSED,
        first_seen=T0,
    )
    assert choose([unknown_late, matched_paused], None, T0) is matched_paused

    unknown_early = matched(None, player="p1", first_seen=T0)
    picked = choose([unknown_late, unknown_early], None, T0)
    assert picked is unknown_late
    assert picked is not None
    assert picked.suggestions == [NEAR]

    unknown_paused = matched(
        None,
        player="p2",
        state=PlaybackState.PAUSED,
        first_seen=T0,
    )
    assert choose([unknown_paused, unknown_late], None, T0) is unknown_late


def test_nothing_is_chosen_when_there_are_no_players() -> None:
    assert choose([], None, T0) is None
    pick = make_pick()
    assert choose([], pick, T0 + minutes(100)) is None
