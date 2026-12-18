"""Simulator scenarios as lists of entries, built by plain functions."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from onesheet.cast.entries import Entry, Kind
from onesheet.cast.messages import MEDIA_NAMESPACE, RECEIVER_NAMESPACE

PLAYER_ONE = "00000000-0000-0000-0000-000000000001"
PLAYER_TWO = "00000000-0000-0000-0000-000000000002"
MOVIE_DURATION_SECONDS = 7920.0
MOVIE_PAUSED_AT_SECONDS = 3600.0
MOVIE_NEAR_END_SECONDS = 7740.0
TV_DURATION_SECONDS = 2520.0
TV_STARTED_AT_SECONDS = 1260.0
NEXT_EPISODE_GAP = timedelta(seconds=5)
NEXT_EPISODE_STOP = timedelta(seconds=1)


def _entry(at: datetime, kind: Kind, data: dict[str, Any], player: str = PLAYER_ONE) -> Entry:
    return Entry(time=at, kind=kind, player=player, data=data)


def _message(
    at: datetime, namespace: str, payload: dict[str, Any], player: str = PLAYER_ONE
) -> Entry:
    return _entry(at, Kind.MESSAGE, {"namespace": namespace, "payload": payload}, player)


def _clear(at: datetime, player: str) -> Entry:
    payload = {"type": "RECEIVER_STATUS", "status": {"applications": []}}
    return _message(at, RECEIVER_NAMESPACE, payload, player)


def _clear_all(at: datetime) -> list[Entry]:
    return [_clear(at, PLAYER_ONE), _clear(at, PLAYER_TWO)]


def _player(at: datetime, name: str, player: str = PLAYER_ONE) -> Entry:
    return _entry(at, Kind.PLAYER, {"name": name}, player)


def _receiver(
    at: datetime,
    app_id: str,
    display_name: str,
    player: str = PLAYER_ONE,
) -> Entry:
    application = {"appId": app_id, "displayName": display_name, "isIdleScreen": False}
    payload = {"type": "RECEIVER_STATUS", "status": {"applications": [application]}}
    return _message(at, RECEIVER_NAMESPACE, payload, player)


MEDIA_SESSION_ID = 1


def _media(
    at: datetime,
    media: dict[str, Any],
    *,
    state: str = "PLAYING",
    current: float = 0.0,
    player: str = PLAYER_ONE,
) -> Entry:
    item: dict[str, Any] = {"playerState": state, "mediaSessionId": MEDIA_SESSION_ID}
    item["currentTime"] = current
    item["media"] = media
    payload = {"type": "MEDIA_STATUS", "status": [item]}
    return _message(at, MEDIA_NAMESPACE, payload, player)


def lighthouse_media(content_id: str = "movie-lighthouse") -> dict[str, Any]:
    return {
        "contentId": content_id,
        "duration": MOVIE_DURATION_SECONDS,
        "metadata": {
            "title": "The Last Lighthouse",
            "metadataType": 1,
            "releaseDate": "2024-05-03",
        },
    }


def hollow_orbit_media(
    season: int = 2,
    episode: int = 4,
    content_id: str = "episode-s2e4",
) -> dict[str, Any]:
    return {
        "contentId": content_id,
        "duration": TV_DURATION_SECONDS,
        "metadata": {
            "seriesTitle": "Hollow Orbit",
            "metadataType": 2,
            "season": season,
            "episode": episode,
        },
    }


def _film_entries(at: datetime, *, current: float, state: str = "PLAYING") -> list[Entry]:
    return [
        *_clear_all(at),
        _player(at, "Living room TV"),
        _receiver(at, "app-movies", "Example Movies"),
        _media(at, lighthouse_media(), state=state, current=current),
    ]


def film_from_start(at: datetime) -> list[Entry]:
    return _film_entries(at, current=0.0)


def film_in_middle(at: datetime) -> list[Entry]:
    return _film_entries(at, current=MOVIE_PAUSED_AT_SECONDS)


def paused(at: datetime) -> list[Entry]:
    return _film_entries(at, current=MOVIE_PAUSED_AT_SECONDS, state="PAUSED")


def nearly_finished(at: datetime) -> list[Entry]:
    return _film_entries(at, current=MOVIE_NEAR_END_SECONDS)


def tv_episode(at: datetime) -> list[Entry]:
    return [
        *_clear_all(at),
        _player(at, "Living room TV"),
        _receiver(at, "app-tv", "Example TV"),
        _media(
            at,
            hollow_orbit_media(2, 4, "episode-s2e4"),
            current=TV_STARTED_AT_SECONDS,
        ),
    ]


def next_episode(at: datetime) -> list[Entry]:
    stop_at = at + NEXT_EPISODE_STOP
    next_at = stop_at + NEXT_EPISODE_GAP
    return [
        *_clear_all(at),
        _player(at, "Living room TV"),
        _receiver(at, "app-tv", "Example TV"),
        _media(at, hollow_orbit_media(2, 4, "episode-s2e4")),
        _media(stop_at, {}, state="IDLE", current=0.0),
        _media(next_at, hollow_orbit_media(2, 5, "episode-s2e5")),
    ]


def unknown_title(at: datetime) -> list[Entry]:
    netflix_media = {"contentId": "netflix-1", "duration": 3600.0}
    return [
        *_clear_all(at),
        _player(at, "Living room TV"),
        _receiver(at, "app-netflix", "Netflix"),
        _media(at, netflix_media, current=10.0),
    ]


def near_match(at: datetime) -> list[Entry]:
    near_media = {
        "contentId": "near-night-express",
        "duration": 6300.0,
        "metadata": {
            "title": "The Night Express",
            "metadataType": 1,
            "releaseDate": "2019-01-01",
        },
    }
    return [
        *_clear_all(at),
        _player(at, "Living room TV"),
        _receiver(at, "app-movies", "Example Movies"),
        _media(at, near_media, current=120.0),
    ]


def two_players(at: datetime) -> list[Entry]:
    second_at = at + timedelta(seconds=1)
    return [
        *_clear_all(at),
        _player(at, "Living room TV"),
        _receiver(at, "app-movies", "Example Movies"),
        _media(at, lighthouse_media(), current=MOVIE_PAUSED_AT_SECONDS),
        _player(second_at, "Bedroom TV", PLAYER_TWO),
        _receiver(second_at, "app-tv", "Example TV", PLAYER_TWO),
        _media(
            second_at,
            hollow_orbit_media(2, 4, "episode-s2e4"),
            current=TV_STARTED_AT_SECONDS,
            player=PLAYER_TWO,
        ),
    ]


def nothing(at: datetime) -> list[Entry]:
    return _clear_all(at)


@dataclass(frozen=True)
class Scenario:
    id: str
    label: str
    build: Callable[[datetime], list[Entry]]


SCENARIOS = (
    Scenario("film-from-start", "Film from the start", film_from_start),
    Scenario("film-in-middle", "Film in the middle", film_in_middle),
    Scenario("paused", "Paused", paused),
    Scenario("nearly-finished", "Nearly finished", nearly_finished),
    Scenario("tv-episode", "TV episode", tv_episode),
    Scenario("next-episode", "Next episode", next_episode),
    Scenario("unknown-title", "Unknown title", unknown_title),
    Scenario("near-match", "Near match", near_match),
    Scenario("two-players", "Two players", two_players),
    Scenario("nothing", "Nothing", nothing),
)

SCENARIO_BY_ID = {scenario.id: scenario for scenario in SCENARIOS}
