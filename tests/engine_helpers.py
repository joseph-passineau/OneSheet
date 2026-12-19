"""Helpers for engine tests: invented titles and raw Cast entries."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from onesheet.cast.entries import Entry, Kind
from onesheet.cast.messages import MEDIA_NAMESPACE, RECEIVER_NAMESPACE
from onesheet.engine import Engine
from onesheet.matching import MatchReason, MatchResult
from onesheet.titles import Title, TitleKind

PLAYER = "00000000-0000-0000-0000-000000000001"
PLAYER_TWO = "00000000-0000-0000-0000-000000000002"
T0 = datetime(2026, 12, 20, 19, 30, tzinfo=UTC)


def movie(tmdb_id: int, name: str, year: int, minutes: int, poster: str) -> Title:
    return Title(
        kind=TitleKind.MOVIE,
        tmdb_id=tmdb_id,
        name=name,
        year=year,
        runtime=timedelta(minutes=minutes),
        poster_path=poster,
    )


def show(tmdb_id: int, name: str, year: int, poster: str) -> Title:
    return Title(kind=TitleKind.TV, tmdb_id=tmdb_id, name=name, year=year, poster_path=poster)


LIGHTHOUSE = movie(10, "The Last Lighthouse", 2024, 132, "/lighthouse.svg")
NIGHT_EXPRESS = movie(11, "Night Express", 2019, 105, "/night-express.svg")
HOLLOW_ORBIT = show(12, "Hollow Orbit", 2024, "/hollow-orbit.svg")


def film_media(
    title: str = "The Last Lighthouse",
    *,
    metadata_type: int = 1,
    year: str = "2024-05-03",
) -> dict[str, object]:
    return {
        "contentId": f"content-{title}",
        "duration": 7920.0,
        "metadata": {
            "title": title,
            "metadataType": metadata_type,
            "releaseDate": year,
        },
    }


def tv_media(season: int, episode: int, duration: float = 1800.0) -> dict[str, object]:
    return {
        "contentId": f"episode-{season}-{episode}",
        "duration": duration,
        "metadata": {
            "seriesTitle": "Hollow Orbit",
            "metadataType": 2,
            "season": season,
            "episode": episode,
        },
    }


def make_entry(at: datetime, kind: Kind, data: dict[str, object], player: str = PLAYER) -> Entry:
    return Entry(time=at, kind=kind, player=player, data=data)


def player_entry(at: datetime, name: str = "Living Room TV", player: str = PLAYER) -> Entry:
    return make_entry(at, Kind.PLAYER, {"name": name}, player)


def receiver_entry(
    at: datetime,
    app_id: str = "app-movies",
    display_name: str = "Example Movies",
    player: str = PLAYER,
) -> Entry:
    app = {"appId": app_id, "displayName": display_name, "isIdleScreen": False}
    payload = {"type": "RECEIVER_STATUS", "status": {"applications": [app]}}
    return make_entry(
        at,
        Kind.MESSAGE,
        {"namespace": RECEIVER_NAMESPACE, "payload": payload},
        player,
    )


def media_entry(
    at: datetime,
    media: dict[str, object] | None = None,
    state: str = "PLAYING",
    current: float = 0.0,
    session: int = 1,
) -> Entry:
    item = {
        "playerState": state,
        "mediaSessionId": session,
        "currentTime": current,
        "media": film_media() if media is None else media,
    }
    payload = {"type": "MEDIA_STATUS", "status": [item]}
    return make_entry(
        at,
        Kind.MESSAGE,
        {"namespace": MEDIA_NAMESPACE, "payload": payload},
    )


def connection_entry(at: datetime, status: str, player: str = PLAYER) -> Entry:
    return make_entry(at, Kind.CONNECTION, {"status": status}, player)


def matched(title: Title) -> MatchResult:
    return MatchResult(title=title, reason=MatchReason.MATCHED, candidates=[], suggestions=[])


def start_film(engine: Engine, at: datetime = T0) -> None:
    engine.handle(player_entry(at))
    engine.handle(receiver_entry(at))
    engine.handle(media_entry(at))


def resolve_film(engine: Engine, at: datetime = T0) -> None:
    requests = engine.match_requests(at)
    assert len(requests) == 1
    engine.match_finished(requests[0], matched(LIGHTHOUSE), at)


def start_unknown(engine: Engine, at: datetime) -> None:
    engine.handle(player_entry(at, "Living room TV"))
    engine.handle(receiver_entry(at, "app-netflix", "Netflix"))
    engine.handle(
        media_entry(
            at,
            media={"contentId": "netflix-1", "duration": 3600.0},
            current=10.0,
        )
    )
