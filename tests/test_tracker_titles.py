"""Tests for titles and extendedStatus in tracker messages."""

from __future__ import annotations

from datetime import timedelta

from tracker_helpers import (
    PLAYER,
    T1,
    item,
    movie_metadata,
    send_media,
    send_receiver,
)

from onesheet.playback import ReportedTitle
from onesheet.titles import TitleKind
from onesheet.tracker import PlayerTracker


def test_series_title_takes_priority_and_year_is_for_movies_only() -> None:
    tracker = PlayerTracker(PLAYER)
    send_receiver(tracker)
    send_media(
        tracker,
        [
            item(
                mediaSessionId=1,
                media={
                    "contentId": "show-1",
                    "metadata": {
                        "seriesTitle": "Hollow Orbit",
                        "title": "The Episode",
                        "metadataType": 2,
                        "releaseDate": "2020-01-01",
                        "season": 2,
                        "episode": 4,
                    },
                },
            )
        ],
    )
    playback = tracker.playback
    assert playback is not None
    assert playback.reported == ReportedTitle(
        name="Hollow Orbit", kind=TitleKind.TV, season=2, episode=4
    )

    send_media(
        tracker,
        [
            item(
                mediaSessionId=2,
                media={
                    "metadata": {
                        "seriesTitle": "   ",
                        "title": "Hollow Orbit",
                        "metadataType": 2,
                        "releaseDate": "2020-01-01",
                    }
                },
            )
        ],
    )
    playback = tracker.playback
    assert playback is not None
    assert playback.reported == ReportedTitle(name="Hollow Orbit", kind=TitleKind.TV)


def test_unknown_metadata_type_and_blank_title_are_unknown_title() -> None:
    tracker = PlayerTracker(PLAYER)
    send_receiver(tracker)
    send_media(
        tracker,
        [
            item(
                mediaSessionId=1,
                media={"metadata": {"title": "Paper Foxes", "releaseDate": "2021-01-01"}},
            )
        ],
    )
    playback = tracker.playback
    assert playback is not None
    assert playback.reported == ReportedTitle(name="Paper Foxes")

    send_media(
        tracker,
        [item(mediaSessionId=2, media={"metadata": {"title": "   ", "metadataType": 1}})],
        at=T1,
    )
    playback = tracker.playback
    assert playback is not None
    assert playback.reported is None


def test_title_in_extended_status_is_used_when_media_is_missing_or_empty() -> None:
    tracker = PlayerTracker(PLAYER)
    send_receiver(tracker)
    extended = {
        "media": {
            "contentId": "movie-1",
            "duration": 3000.0,
            "metadata": movie_metadata(),
        }
    }
    send_media(
        tracker,
        [item(mediaSessionId=1, currentTime=15.0, extendedStatus=extended)],
    )
    playback = tracker.playback
    assert playback is not None
    assert playback.reported is not None
    assert playback.reported.name == "The Last Lighthouse"
    assert playback.duration == timedelta(seconds=3000)

    send_media(
        tracker,
        [
            item(
                mediaSessionId=2,
                media={},
                extendedStatus={
                    "media": {
                        "contentId": "movie-2",
                        "metadata": {
                            "title": "Night Express",
                            "metadataType": 1,
                            "releaseDate": "2019-01-01",
                        },
                    }
                },
            )
        ],
        at=T1,
    )
    playback = tracker.playback
    assert playback is not None
    assert playback.reported == ReportedTitle(name="Night Express", kind=TitleKind.MOVIE, year=2019)


def test_media_takes_priority_over_extended_status() -> None:
    tracker = PlayerTracker(PLAYER)
    send_receiver(tracker)
    send_media(
        tracker,
        [
            item(
                mediaSessionId=1,
                media={
                    "metadata": {"title": "The Last Lighthouse", "metadataType": 1},
                },
                extendedStatus={
                    "media": {
                        "metadata": {"title": "Night Express", "metadataType": 1},
                    }
                },
            )
        ],
    )
    playback = tracker.playback
    assert playback is not None
    assert playback.reported == ReportedTitle(name="The Last Lighthouse", kind=TitleKind.MOVIE)


def test_episode_title_does_not_replace_the_series_title() -> None:
    tracker = PlayerTracker(PLAYER)
    send_receiver(tracker)
    first_media = {
        "contentId": "show-1",
        "metadata": {
            "seriesTitle": "Hollow Orbit",
            "title": "The Episode",
            "metadataType": 2,
            "season": 2,
            "episode": 4,
        },
    }
    send_media(tracker, [item(mediaSessionId=1, media=first_media)])
    send_media(
        tracker,
        [
            item(
                mediaSessionId=1,
                media={
                    "metadata": {
                        "title": "The Next Episode",
                        "metadataType": 2,
                    }
                },
            )
        ],
    )
    playback = tracker.playback
    assert playback is not None
    assert playback.reported == ReportedTitle(
        name="Hollow Orbit", kind=TitleKind.TV, season=2, episode=4
    )
    send_media(
        tracker,
        [
            item(
                mediaSessionId=1,
                media={
                    "metadata": {
                        "title": "The Next Episode",
                        "metadataType": 2,
                        "season": 3,
                        "episode": 5,
                    }
                },
            )
        ],
        at=T1,
    )
    playback = tracker.playback
    assert playback is not None
    assert playback.reported == ReportedTitle(
        name="Hollow Orbit", kind=TitleKind.TV, season=3, episode=5
    )


def test_new_series_title_replaces_and_new_media_starts_from_nothing() -> None:
    tracker = PlayerTracker(PLAYER)
    send_receiver(tracker)
    send_media(
        tracker,
        [
            item(
                mediaSessionId=1,
                media={
                    "contentId": "show-1",
                    "metadata": {
                        "seriesTitle": "Hollow Orbit",
                        "title": "The Episode",
                        "metadataType": 2,
                        "season": 2,
                        "episode": 4,
                    },
                },
            )
        ],
    )
    send_media(
        tracker,
        [
            item(
                mediaSessionId=1,
                media={
                    "metadata": {
                        "seriesTitle": "Paper Foxes",
                        "title": "First",
                        "metadataType": 2,
                        "season": 1,
                        "episode": 1,
                    }
                },
            )
        ],
        at=T1,
    )
    playback = tracker.playback
    assert playback is not None
    assert playback.reported == ReportedTitle(
        name="Paper Foxes", kind=TitleKind.TV, season=1, episode=1
    )
    send_media(
        tracker,
        [
            item(
                mediaSessionId=1,
                media={
                    "contentId": "show-2",
                    "metadata": {
                        "title": "Another Episode",
                        "metadataType": 2,
                    },
                },
            )
        ],
        at=T1,
    )
    playback = tracker.playback
    assert playback is not None
    assert playback.reported == ReportedTitle(name="Another Episode", kind=TitleKind.TV)
