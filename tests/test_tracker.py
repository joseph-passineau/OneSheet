"""Tests for turning one player's raw messages into a playback."""

from __future__ import annotations

from datetime import timedelta

from tracker_helpers import (
    PLAYER,
    T0,
    T1,
    item,
    movie_media,
    movie_metadata,
    send_media,
    send_receiver,
    start_movie,
)

from onesheet.playback import PlaybackState, ReportedTitle
from onesheet.probe.recording import RECEIVER_NAMESPACE
from onesheet.titles import TitleKind
from onesheet.tracker import PlayerTracker


def test_same_app_without_media_status_has_no_playback() -> None:
    tracker = PlayerTracker(PLAYER)
    send_receiver(tracker)
    assert tracker.playback is None
    send_media(
        tracker,
        [item(mediaSessionId=1, currentTime=30.0, media=movie_media(movie_metadata()))],
    )
    playback = tracker.playback
    assert playback is not None
    assert playback.player == PLAYER
    assert playback.app_name == "Example Movies"
    assert playback.reported == ReportedTitle(
        name="The Last Lighthouse", kind=TitleKind.MOVIE, year=2024
    )
    assert playback.state is PlaybackState.PLAYING
    assert playback.position == timedelta(seconds=30)
    assert playback.duration == timedelta(seconds=6000)
    assert playback.updated_at == T0
    assert playback.first_seen_at == T0
    assert playback.position_when_first_seen == timedelta(seconds=30)


def test_no_app_idle_screen_or_different_app_clears_playback() -> None:
    tracker = PlayerTracker(PLAYER)
    start_movie(tracker)
    tracker.apply(
        RECEIVER_NAMESPACE,
        {"type": "RECEIVER_STATUS", "status": {"applications": []}},
        T1,
    )
    assert tracker.playback is None

    start_movie(tracker)
    send_receiver(tracker, idle=True, at=T1)
    assert tracker.playback is None

    start_movie(tracker)
    send_receiver(tracker, app_id="app-other", name="Other App", at=T1)
    assert tracker.playback is None


def test_youtube_app_is_always_ignored() -> None:
    tracker = PlayerTracker(PLAYER)
    send_receiver(tracker, app_id="app-youtube", name="YouTube")
    send_media(
        tracker,
        [item(mediaSessionId=1, media=movie_media(movie_metadata(title="Movie Trailer")))],
    )
    assert tracker.playback is None

    start_movie(tracker)
    send_receiver(tracker, app_id="app-youtube", name="YouTube Kids", at=T1)
    assert tracker.playback is None
    send_media(tracker, [item(mediaSessionId=2, media=movie_media())], at=T1)
    assert tracker.playback is None


def test_music_and_photos_are_ignored() -> None:
    tracker = PlayerTracker(PLAYER)
    start_movie(tracker)
    send_media(
        tracker,
        [
            item(
                mediaSessionId=2,
                media=movie_media(movie_metadata(title="A Song", metadataType=3)),
            )
        ],
    )
    assert tracker.playback is None
    send_media(tracker, [item(mediaSessionId=2)], at=T1)
    assert tracker.playback is None

    start_movie(tracker)
    send_media(
        tracker,
        [
            item(
                mediaSessionId=3,
                media=movie_media(movie_metadata(title="A Photo", metadataType=4)),
            )
        ],
    )
    assert tracker.playback is None


def test_playback_states_and_clearing() -> None:
    tracker = PlayerTracker(PLAYER)
    start_movie(tracker)
    send_media(
        tracker,
        [item("PAUSED", mediaSessionId=1, currentTime=60.0, media=movie_media())],
        at=T1,
    )
    paused = tracker.playback
    assert paused is not None
    assert paused.state is PlaybackState.PAUSED
    assert paused.position == timedelta(seconds=60)

    for state_name in ("BUFFERING", "LOADING"):
        send_media(
            tracker,
            [item(state_name, mediaSessionId=1, currentTime=70.0, media=movie_media())],
            at=T1,
        )
        playback = tracker.playback
        assert playback is not None
        assert playback.state is PlaybackState.PLAYING

    send_media(
        tracker,
        [
            item(
                "STOPPED",
                mediaSessionId=1,
                currentTime=90.0,
                media=movie_media(movie_metadata(title="Another Title")),
            )
        ],
        at=T1,
    )
    assert tracker.playback == playback

    send_media(tracker, [item("IDLE", mediaSessionId=1)], at=T1)
    assert tracker.playback is None

    start_movie(tracker)
    send_media(tracker, [], at=T1)
    assert tracker.playback is None


def test_same_media_keeps_missing_fields_and_first_seen_position() -> None:
    tracker = PlayerTracker(PLAYER)
    start_movie(tracker)
    first = tracker.playback
    assert first is not None

    send_media(tracker, [item(mediaSessionId=1)], at=T1)
    kept = tracker.playback
    assert kept is not None
    assert kept.reported == first.reported
    assert kept.position == first.position_at(T1)
    assert kept.duration == first.duration
    assert kept.first_seen_at == T0
    assert kept.position_when_first_seen == timedelta(seconds=30)
    assert kept.updated_at == T1

    send_media(
        tracker,
        [item(mediaSessionId=1, currentTime=120.0, media={"contentId": "movie-1"})],
        at=T1,
    )
    updated = tracker.playback
    assert updated is not None
    assert updated.position == timedelta(seconds=120)
    assert updated.duration == timedelta(seconds=6000)
    assert updated.reported == first.reported
    assert updated.position_when_first_seen == timedelta(seconds=30)
    assert updated.first_seen_at == T0


def test_new_media_without_metadata_does_not_keep_old_title() -> None:
    tracker = PlayerTracker(PLAYER)
    start_movie(tracker)
    send_media(
        tracker,
        [
            item(
                mediaSessionId=2,
                currentTime=0.0,
                media={"contentId": "movie-2", "duration": 5400.0},
            )
        ],
        at=T1,
    )
    playback = tracker.playback
    assert playback is not None
    assert playback.reported is None
    assert playback.duration == timedelta(seconds=5400)
    assert playback.position == timedelta(0)
    assert playback.position_when_first_seen == timedelta(0)
    assert playback.first_seen_at == T1


def test_changed_content_id_starts_new_media() -> None:
    tracker = PlayerTracker(PLAYER)
    start_movie(tracker)
    send_media(
        tracker,
        [item(mediaSessionId=1, media={"contentId": "movie-2"})],
        at=T1,
    )
    playback = tracker.playback
    assert playback is not None
    assert playback.reported is None
    assert playback.duration is None


def test_new_session_without_media_does_not_keep_old_title() -> None:
    tracker = PlayerTracker(PLAYER)
    start_movie(tracker)
    send_media(tracker, [item(mediaSessionId=2)], at=T1)
    playback = tracker.playback
    assert playback is not None
    assert playback.reported is None
    assert playback.position is None
    assert playback.duration is None
    assert playback.position_when_first_seen is None


def test_missing_current_time_keeps_elapsed_position_while_playing_and_paused() -> None:
    tracker = PlayerTracker(PLAYER)
    send_receiver(tracker)
    send_media(
        tracker,
        [item(mediaSessionId=1, currentTime=100.0, media=movie_media())],
        at=T0,
    )
    send_media(tracker, [item(mediaSessionId=1, media={})], at=T1)
    playing = tracker.playback
    assert playing is not None
    assert playing.position == timedelta(seconds=160)
    assert playing.position_at(T1) == timedelta(seconds=160)

    pause_time = T1 + timedelta(seconds=30)
    send_media(tracker, [item("PAUSED", mediaSessionId=1, media={})], at=pause_time)
    paused = tracker.playback
    assert paused is not None
    assert paused.state is PlaybackState.PAUSED
    assert paused.position == timedelta(seconds=190)
    assert paused.position_at(T1 + timedelta(seconds=120)) == timedelta(seconds=190)
