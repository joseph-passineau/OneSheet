"""Helpers for building raw Cast messages in tracker tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from onesheet.probe.recording import MEDIA_NAMESPACE, RECEIVER_NAMESPACE
from onesheet.tracker import PlayerTracker

PLAYER = "00000000-0000-0000-0000-000000000001"
T0 = datetime(2026, 12, 20, 20, 0, tzinfo=UTC)
T1 = T0 + timedelta(seconds=60)


def send_receiver(
    tracker: PlayerTracker,
    app_id: str = "app-movies",
    name: str | None = "Example Movies",
    *,
    idle: bool = False,
    at: datetime = T0,
) -> None:
    app = {"appId": app_id, "displayName": name, "isIdleScreen": idle}
    payload = {"type": "RECEIVER_STATUS", "status": {"applications": [app]}}
    tracker.apply(RECEIVER_NAMESPACE, payload, at)


def send_media(tracker: PlayerTracker, items: list[dict[str, object]], at: datetime = T0) -> None:
    tracker.apply(MEDIA_NAMESPACE, {"type": "MEDIA_STATUS", "status": items}, at)


def movie_metadata(**extra: object) -> dict[str, object]:
    return {
        "title": "The Last Lighthouse",
        "metadataType": 1,
        "releaseDate": "2024-05-03",
        **extra,
    }


def movie_media(
    metadata: dict[str, object] | None = None,
    content_id: object = "movie-1",
    **extra: object,
) -> dict[str, object]:
    media: dict[str, object] = {"contentId": content_id, "duration": 6000.0, **extra}
    if metadata is not None:
        media["metadata"] = metadata
    return media


def item(player_state: str = "PLAYING", **fields: object) -> dict[str, object]:
    return {"playerState": player_state, **fields}


def start_movie(tracker: PlayerTracker, at: datetime = T0) -> None:
    send_receiver(tracker, at=at)
    send_media(
        tracker,
        [
            item(
                mediaSessionId=1,
                currentTime=30.0,
                media=movie_media(movie_metadata()),
            )
        ],
        at=at,
    )
