"""Helpers for building display content in tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from onesheet.now_playing import ManualPick, MatchedPlayback
from onesheet.playback import Playback, PlaybackState, ReportedTitle
from onesheet.titles import Title, TitleKind

NOW = datetime(2026, 12, 20, 20, 0, tzinfo=UTC)


def movie(
    name: str = "The Last Lighthouse",
    *,
    runtime: timedelta | None = timedelta(minutes=132),
    certification: str | None = "PG",
    poster_path: str | None = "/lighthouse.svg",
) -> Title:
    return Title(
        kind=TitleKind.MOVIE,
        tmdb_id=10,
        name=name,
        runtime=runtime,
        certification=certification,
        poster_path=poster_path,
    )


def show(
    name: str = "Hollow Orbit",
    *,
    certification: str | None = "14+",
    poster_path: str | None = "/hollow-orbit.svg",
) -> Title:
    return Title(
        kind=TitleKind.TV,
        tmdb_id=20,
        name=name,
        runtime=None,
        certification=certification,
        poster_path=poster_path,
    )


def reported_episode(season: int | None = 2, episode: int | None = 4) -> ReportedTitle:
    return ReportedTitle(
        name="Hollow Orbit",
        kind=TitleKind.TV,
        season=season,
        episode=episode,
    )


def make_playback(
    *,
    state: PlaybackState = PlaybackState.PLAYING,
    position: timedelta | None = timedelta(minutes=85),
    duration: timedelta | None = timedelta(minutes=132),
    position_when_first_seen: timedelta | None = timedelta(0),
    reported: ReportedTitle | None = None,
) -> Playback:
    return Playback(
        player="00000000-0000-0000-0000-000000000001",
        app_name="Example Movies",
        reported=reported,
        state=state,
        position=position,
        duration=duration,
        updated_at=NOW,
        first_seen_at=NOW,
        position_when_first_seen=position_when_first_seen,
    )


def matched(title: Title | None, playback: Playback) -> MatchedPlayback:
    return MatchedPlayback(playback=playback, title=title)


def pick(
    title: Title,
    *,
    picked_at: datetime = NOW,
    paused_at: datetime | None = None,
    total_paused: timedelta = timedelta(0),
) -> ManualPick:
    return ManualPick(
        title=title,
        picked_at=picked_at,
        paused_at=paused_at,
        total_paused=total_paused,
    )
