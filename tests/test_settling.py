"""Tests for holding a player's last playback through short gaps."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from onesheet.now_playing import MatchedPlayback
from onesheet.playback import Playback, PlaybackState
from onesheet.settling import HOLD_TIME, Settling
from onesheet.titles import Title, TitleKind

NOW = datetime(2026, 12, 20, 20, 0, tzinfo=UTC)
PLAYER_ONE = "00000000-0000-0000-0000-000000000001"
PLAYER_TWO = "00000000-0000-0000-0000-000000000002"
TITLE = Title(kind=TitleKind.MOVIE, tmdb_id=1, name="The Last Lighthouse")
OTHER_TITLE = Title(kind=TitleKind.MOVIE, tmdb_id=2, name="Night Express")


def matched(
    player: str,
    title: Title | None,
    *,
    position: timedelta | None = None,
    state: PlaybackState = PlaybackState.PLAYING,
) -> MatchedPlayback:
    playback = Playback(
        player=player,
        state=state,
        updated_at=NOW,
        first_seen_at=NOW,
        position=position,
        duration=timedelta(hours=2),
    )
    return MatchedPlayback(playback=playback, title=title)


def test_title_is_settled_at_once() -> None:
    settling = Settling()
    film = matched(PLAYER_ONE, TITLE)

    assert settling.update([film], NOW) == [film]


def test_unknown_holds_previous_title_until_ten_seconds() -> None:
    settling = Settling()
    film = matched(PLAYER_ONE, TITLE)
    settling.update([film], NOW)
    unknown = matched(PLAYER_ONE, None)
    unknown_since = NOW + timedelta(seconds=1)
    settling.update([unknown], unknown_since)

    assert settling.update([unknown], unknown_since + HOLD_TIME - timedelta(seconds=1)) == [film]
    assert settling.update([unknown], unknown_since + HOLD_TIME) == [unknown]


def test_stop_holds_previous_title_for_nine_seconds_then_removes_at_ten() -> None:
    settling = Settling()
    film = matched(PLAYER_ONE, TITLE)
    settling.update([film], NOW)
    settling.update([], NOW)

    assert settling.update([], NOW + timedelta(seconds=9)) == [film]
    assert settling.update([], NOW + timedelta(seconds=10)) == []


def test_unknown_with_no_previous_value_waits_ten_seconds() -> None:
    settling = Settling()
    unknown = matched(PLAYER_ONE, None)

    assert settling.update([unknown], NOW) == []
    assert settling.update([unknown], NOW + timedelta(seconds=9)) == []
    assert settling.update([unknown], NOW + timedelta(seconds=10)) == [unknown]


def test_settled_unknown_stays_through_changing_unknown_and_short_stop() -> None:
    settling = Settling()
    unknown = matched(PLAYER_ONE, None)
    settling.update([unknown], NOW)
    settled = settling.update([unknown], NOW + HOLD_TIME)
    assert settled == [unknown]

    changed = matched(PLAYER_ONE, None, position=timedelta(seconds=30))
    assert settling.update([changed], NOW + HOLD_TIME + timedelta(seconds=1)) == [changed]

    stop = NOW + HOLD_TIME + timedelta(seconds=5)
    assert settling.update([], stop) == [changed]
    assert settling.update([], stop + timedelta(seconds=9)) == [changed]
    assert settling.update([], stop + timedelta(seconds=10)) == []
    assert settling.update([], stop + timedelta(seconds=20)) == []


def test_update_to_same_title_with_new_position_or_pause_is_settled_at_once() -> None:
    settling = Settling()
    film = matched(PLAYER_ONE, TITLE)
    settling.update([film], NOW)

    moved = matched(PLAYER_ONE, TITLE, position=timedelta(minutes=5))
    assert settling.update([moved], NOW + timedelta(seconds=1)) == [moved]
    paused = matched(PLAYER_ONE, TITLE, position=timedelta(minutes=5), state=PlaybackState.PAUSED)
    assert settling.update([paused], NOW + timedelta(seconds=2)) == [paused]


def test_two_players_are_settled_independently() -> None:
    settling = Settling()
    first = matched(PLAYER_ONE, TITLE)
    second = matched(PLAYER_TWO, OTHER_TITLE)
    settling.update([first, second], NOW)

    # Player one stops while player two changes to an unknown title.
    gap_start = NOW + timedelta(seconds=4)
    unknown = matched(PLAYER_TWO, None)
    assert settling.update([unknown], gap_start) == [first, second]

    # After nine seconds both are still holding their previous value.
    assert settling.update([unknown], gap_start + timedelta(seconds=9)) == [first, second]

    # At ten seconds player two settles as unknown and player one is removed.
    assert settling.update([unknown], gap_start + timedelta(seconds=10)) == [unknown]
