"""Malformed Cast messages must be ignored field by field, never raised."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from onesheet.playback import Playback
from onesheet.probe.recording import MEDIA_NAMESPACE, RECEIVER_NAMESPACE
from onesheet.titles import ReportedTitle, TitleKind
from onesheet.tracker import PlayerTracker

PLAYER = "00000000-0000-0000-0000-000000000001"
T0 = datetime(2026, 12, 20, 20, 0, tzinfo=UTC)
RECEIVER = {"type": "RECEIVER_STATUS", "status": {"applications": [{"appId": "app"}]}}


@pytest.mark.parametrize(
    ("namespace", "payload"),
    [
        (RECEIVER_NAMESPACE, None),
        (RECEIVER_NAMESPACE, "not an object"),
        (RECEIVER_NAMESPACE, {"type": 42}),
        (RECEIVER_NAMESPACE, {"type": "RECEIVER_STATUS"}),
        (RECEIVER_NAMESPACE, {"type": "RECEIVER_STATUS", "status": {"applications": "bad"}}),
        (
            RECEIVER_NAMESPACE,
            {
                "type": "RECEIVER_STATUS",
                "status": {"applications": ["bad", {"isIdleScreen": False}]},
            },
        ),
        (MEDIA_NAMESPACE, None),
        (MEDIA_NAMESPACE, {"type": "MEDIA_STATUS", "status": "bad"}),
        (MEDIA_NAMESPACE, {"type": "MEDIA_STATUS", "status": ["bad", "worse"]}),
        (
            MEDIA_NAMESPACE,
            {"type": "MEDIA_STATUS", "status": [{"playerState": 5, "media": "bad"}]},
        ),
        (
            MEDIA_NAMESPACE,
            {
                "type": "MEDIA_STATUS",
                "status": [
                    {
                        "playerState": "PLAYING",
                        "mediaSessionId": ["bad"],
                        "currentTime": "bad",
                        "media": {
                            "contentId": {"bad": True},
                            "duration": ["bad"],
                            "metadata": {
                                "title": 123,
                                "seriesTitle": None,
                                "metadataType": "1",
                                "releaseDate": 2020,
                                "season": {},
                                "episode": [],
                            },
                        },
                        "extendedStatus": "bad",
                    }
                ],
            },
        ),
        ("unknown:namespace", {"type": "MEDIA_STATUS"}),
    ],
)
def test_malformed_messages_never_raise(namespace: str, payload: object) -> None:
    tracker = PlayerTracker(PLAYER)
    tracker.apply(RECEIVER_NAMESPACE, RECEIVER, T0)
    tracker.apply(namespace, payload, T0)
    assert tracker.playback is None or isinstance(tracker.playback, Playback)


def test_bad_fields_are_ignored_while_good_fields_are_kept() -> None:
    tracker = PlayerTracker(PLAYER)
    tracker.apply(RECEIVER_NAMESPACE, RECEIVER, T0)
    payload = {
        "type": "MEDIA_STATUS",
        "status": [
            {
                "playerState": "PLAYING",
                "mediaSessionId": 1,
                "currentTime": "not seconds",
                "media": {
                    "contentId": "movie-1",
                    "duration": "long",
                    "metadata": {
                        "title": "Paper Foxes",
                        "metadataType": "movie",
                        "releaseDate": 2021,
                    },
                },
            }
        ],
    }
    tracker.apply(MEDIA_NAMESPACE, payload, T0)
    playback = tracker.playback
    assert playback is not None
    assert playback.reported == ReportedTitle(name="Paper Foxes", kind=None, year=None)
    assert playback.position is None
    assert playback.duration is None


def test_bad_media_id_does_not_break_later_good_fields() -> None:
    tracker = PlayerTracker(PLAYER)
    tracker.apply(RECEIVER_NAMESPACE, RECEIVER, T0)
    payload = {
        "type": "MEDIA_STATUS",
        "status": [
            {
                "playerState": "PAUSED",
                "mediaSessionId": True,
                "media": {
                    "metadata": {
                        "title": "Night Express",
                        "metadataType": 1,
                        "releaseDate": "2019-01-01",
                    }
                },
            }
        ],
    }
    tracker.apply(MEDIA_NAMESPACE, payload, T0)
    playback = tracker.playback
    assert playback is not None
    assert playback.reported == ReportedTitle(name="Night Express", kind=TitleKind.MOVIE, year=2019)


def test_non_object_messages_change_nothing() -> None:
    tracker = PlayerTracker(PLAYER)
    tracker.apply(RECEIVER_NAMESPACE, RECEIVER, T0)
    valid = {
        "type": "MEDIA_STATUS",
        "status": [
            {
                "playerState": "PLAYING",
                "mediaSessionId": 1,
                "media": {"metadata": {"title": "The Last Lighthouse", "metadataType": 1}},
            }
        ],
    }
    tracker.apply(MEDIA_NAMESPACE, valid, T0)
    before = tracker.playback
    assert before is not None
    tracker.apply(MEDIA_NAMESPACE, "not an object", T0)
    tracker.apply(MEDIA_NAMESPACE, {"type": "MEDIA_STATUS", "status": 7}, T0)
    assert tracker.playback == before
