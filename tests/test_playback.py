"""Tests for playback position."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from onesheet.playback import Playback, PlaybackState, ReportedTitle

START = datetime(2026, 12, 20, 20, 0, tzinfo=UTC)


def make_playback(
    *,
    state: PlaybackState = PlaybackState.PLAYING,
    position: timedelta | None = timedelta(minutes=10),
    duration: timedelta | None = timedelta(minutes=100),
) -> Playback:
    return Playback(
        player="00000000-0000-0000-0000-000000000001",
        app_name="Example Movies",
        reported=ReportedTitle(name="The Last Lighthouse"),
        state=state,
        position=position,
        duration=duration,
        updated_at=START,
        first_seen_at=START,
        position_when_first_seen=position,
    )


def test_position_advances_while_playing() -> None:
    playback = make_playback()
    assert playback.position_at(START + timedelta(minutes=5)) == timedelta(minutes=15)


def test_position_stays_put_while_paused() -> None:
    playback = make_playback(state=PlaybackState.PAUSED)
    assert playback.position_at(START + timedelta(minutes=5)) == timedelta(minutes=10)


def test_position_never_passes_the_duration() -> None:
    playback = make_playback(duration=timedelta(minutes=20))
    assert playback.position_at(START + timedelta(hours=1)) == timedelta(minutes=20)


def test_position_without_position_is_unknown() -> None:
    playback = make_playback(position=None)
    assert playback.position_at(START + timedelta(minutes=5)) is None


def test_position_without_duration_still_advances() -> None:
    playback = make_playback(duration=None)
    assert playback.position_at(START + timedelta(minutes=5)) == timedelta(minutes=15)


def test_reported_title_allows_unknown_kind_and_extras() -> None:
    reported = ReportedTitle(name="Paper Foxes")
    assert reported.kind is None
    assert reported.year is None
    assert reported.season is None
    assert reported.episode is None
