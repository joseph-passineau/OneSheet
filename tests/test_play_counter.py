"""Tests for counting plays and deciding when to save one."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from display_helpers import make_playback, matched, movie, pick, reported_episode, show

from onesheet.now_playing import Choice
from onesheet.play_counter import Play, PlayCounter, PlaySource
from onesheet.playback import PlaybackState, ReportedTitle
from onesheet.titles import TitleKind

START = datetime(2026, 12, 20, 19, 30, tzinfo=UTC)
SECOND = timedelta(seconds=1)
TEN_MINUTES = timedelta(minutes=10)
LIGHTHOUSE_ID = 10
NIGHT_EXPRESS_ID = 11
HOLLOW_ORBIT_ID = 20
NIGHT_EXPRESS = replace(movie(), tmdb_id=NIGHT_EXPRESS_ID, name="Night Express")


def _walk(
    counter: PlayCounter,
    choice: Choice,
    start: datetime,
    duration: timedelta,
    *,
    player_name: str | None = None,
) -> Play | None:
    last = None
    seconds = int(duration.total_seconds())
    for offset in range(1, seconds + 1):
        result = counter.update(choice, start + SECOND * offset, player_name=player_name)
        if result is not None:
            last = result
    return last


def test_a_play_is_saved_at_nine_minutes_fifty_nine_and_ten_minutes() -> None:
    counter = PlayCounter()
    choice = matched(movie(), make_playback())
    assert counter.update(choice, START) is None
    for offset in range(1, 600):
        assert counter.update(choice, START + SECOND * offset) is None
    assert counter.update(choice, START + SECOND * 599) is None

    play = counter.update(choice, START + SECOND * 600)

    assert play is not None
    assert play.kind is TitleKind.MOVIE
    assert play.tmdb_id == LIGHTHOUSE_ID
    assert play.started_at == START
    assert play.last_shown_at == START + TEN_MINUTES
    assert play.counted == TEN_MINUTES
    assert play.source is PlaySource.CAST
    assert play.reported_title is None
    assert play.app_name == "Example Movies"
    assert play.player_name is None


def test_the_play_carries_what_the_player_reported_and_the_player_name() -> None:
    title = movie()
    playback = make_playback(reported=ReportedTitle(name="The Last Lighthouse"))
    counter = PlayCounter()
    choice = matched(title, playback)
    counter.update(choice, START, player_name="Living room TV")
    play = _walk(counter, choice, START, TEN_MINUTES, player_name="Living room TV")

    assert play is not None
    assert play.reported_title == "The Last Lighthouse"
    assert play.app_name == "Example Movies"
    assert play.player_name == "Living room TV"
    assert play.source is PlaySource.CAST


def test_a_manual_pick_is_counted_with_manual_source() -> None:
    counter = PlayCounter()
    choice = pick(movie())
    counter.update(choice, START)
    play = _walk(counter, choice, START, TEN_MINUTES)

    assert play is not None
    assert play.source is PlaySource.MANUAL
    assert play.reported_title is None
    assert play.app_name is None
    assert play.player_name is None


def test_a_pause_does_not_count_and_does_not_start_over() -> None:
    counter = PlayCounter()
    playing = matched(movie(), make_playback())
    paused = matched(movie(), make_playback(state=PlaybackState.PAUSED))
    assert counter.update(playing, START) is None
    assert _walk(counter, playing, START, timedelta(minutes=5)) is None
    five_minutes = START + timedelta(minutes=5)
    assert counter.update(paused, five_minutes) is None
    pause_end = five_minutes + timedelta(minutes=20)
    assert counter.update(paused, pause_end) is None
    assert counter.update(playing, pause_end) is None
    play = _walk(counter, playing, pause_end, timedelta(minutes=5))

    assert play is not None
    assert play.started_at == START
    assert play.counted == TEN_MINUTES
    assert play.last_shown_at == START + timedelta(minutes=30)


def test_a_time_jump_adds_at_most_five_seconds_to_a_play() -> None:
    counter = PlayCounter()
    choice = matched(movie(), make_playback())
    counter.update(choice, START)
    jumped = START + timedelta(hours=3)
    assert counter.update(choice, jumped) is None
    play = _walk(counter, choice, jumped, TEN_MINUTES)

    assert play is not None
    assert play.started_at == START
    assert play.counted < timedelta(minutes=11)
    assert play.counted >= TEN_MINUTES


def test_a_stop_does_not_count_a_three_hour_jump_as_a_play() -> None:
    counter = PlayCounter()
    choice = matched(movie(), make_playback())
    counter.update(choice, START)
    assert counter.finish(START + timedelta(hours=3)) is None


def test_the_same_title_continues_one_play_across_episodes_and_a_gap() -> None:
    counter = PlayCounter()
    title = show()
    first_episode = matched(title, make_playback(reported=reported_episode(2, 4)))
    second_episode = matched(title, make_playback(reported=reported_episode(2, 5)))
    counter.update(first_episode, START)
    saved = _walk(counter, first_episode, START, TEN_MINUTES)
    assert saved is not None
    gap_start = START + TEN_MINUTES
    assert counter.update(None, gap_start) is None
    assert counter.update(None, gap_start + timedelta(minutes=5)) is None
    resumed_at = gap_start + timedelta(minutes=10)
    assert counter.update(second_episode, resumed_at) is None
    ended = counter.finish(resumed_at)

    assert ended is not None
    assert ended.identifier == saved.identifier
    assert ended.kind is TitleKind.TV
    assert ended.tmdb_id == HOLLOW_ORBIT_ID


def test_a_play_ends_when_another_title_is_shown() -> None:
    counter = PlayCounter()
    first = matched(movie(), make_playback())
    counter.update(first, START)
    saved = _walk(counter, first, START, TEN_MINUTES)
    assert saved is not None
    second = matched(NIGHT_EXPRESS, make_playback())
    ended = counter.update(second, START + TEN_MINUTES)

    assert ended is not None
    assert ended.identifier == saved.identifier
    assert ended.kind is TitleKind.MOVIE
    assert ended.counted == TEN_MINUTES
    second_saved = _walk(counter, second, START + TEN_MINUTES, TEN_MINUTES)
    assert second_saved is not None
    assert second_saved.identifier != saved.identifier
    assert second_saved.tmdb_id == NIGHT_EXPRESS_ID


def test_an_unsaved_play_that_ends_is_not_returned() -> None:
    counter = PlayCounter()
    first = matched(movie(), make_playback())
    counter.update(first, START)
    assert _walk(counter, first, START, timedelta(minutes=5)) is None
    second = matched(NIGHT_EXPRESS, make_playback())
    assert counter.update(second, START + timedelta(minutes=5)) is None


def test_a_play_ends_after_thirty_minutes_not_shown() -> None:
    counter = PlayCounter()
    choice = matched(movie(), make_playback())
    counter.update(choice, START)
    saved = _walk(counter, choice, START, TEN_MINUTES)
    assert saved is not None
    last_shown = START + TEN_MINUTES
    assert counter.update(None, last_shown) is None
    assert counter.update(None, last_shown + timedelta(minutes=29, seconds=59)) is None

    ended = counter.update(None, last_shown + timedelta(minutes=30))

    assert ended == saved


def test_finish_saves_a_play_at_ten_minutes_and_forgets_it_before() -> None:
    counter = PlayCounter()
    choice = matched(movie(), make_playback())
    counter.update(choice, START)
    assert _walk(counter, choice, START, timedelta(minutes=9, seconds=59)) is None
    assert counter.finish(START + timedelta(minutes=9, seconds=59)) is None

    counter = PlayCounter()
    counter.update(choice, START)
    assert _walk(counter, choice, START, timedelta(minutes=9, seconds=59)) is None
    play = counter.finish(START + TEN_MINUTES)
    assert play is not None
    assert play.counted == TEN_MINUTES


def test_finish_returns_the_final_state_of_an_already_saved_play() -> None:
    counter = PlayCounter()
    choice = matched(movie(), make_playback())
    counter.update(choice, START)
    saved = _walk(counter, choice, START, TEN_MINUTES)
    assert saved is not None
    assert _walk(counter, choice, START + TEN_MINUTES, timedelta(minutes=1)) is None
    ended = counter.finish(START + TEN_MINUTES + timedelta(minutes=1))

    assert ended is not None
    assert ended.identifier == saved.identifier
    assert ended.counted == timedelta(minutes=11)


def test_finish_after_a_paused_manual_pick_does_not_count_the_pause() -> None:
    counter = PlayCounter()
    playing = pick(movie())
    paused = pick(movie(), paused_at=START)
    counter.update(playing, START)
    assert _walk(counter, playing, START, timedelta(minutes=5)) is None
    five_minutes = START + timedelta(minutes=5)
    assert counter.update(paused, five_minutes) is None
    assert counter.finish(START + timedelta(minutes=20)) is None


def test_current_title_is_the_play_in_progress_until_it_finishes() -> None:
    counter = PlayCounter()
    choice = matched(movie(), make_playback())
    assert counter.current_title is None
    counter.update(choice, START)
    assert counter.current_title == (TitleKind.MOVIE, LIGHTHOUSE_ID)
    counter.finish(START + TEN_MINUTES)
    assert counter.current_title is None
