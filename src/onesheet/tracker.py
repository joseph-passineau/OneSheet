"""Turn the raw messages of one player into a Playback."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Any

from onesheet.cast_messages import (
    as_dict,
    identifier,
    media_for_item,
    seconds,
    text,
    whole_number,
)
from onesheet.dates import year_from_date
from onesheet.playback import Playback, PlaybackState, ReportedTitle
from onesheet.probe.recording import MEDIA_NAMESPACE, RECEIVER_NAMESPACE
from onesheet.titles import TitleKind

IDLE_STATE = "IDLE"
STATE_NAMES = {
    "PLAYING": PlaybackState.PLAYING,
    "BUFFERING": PlaybackState.PLAYING,
    "LOADING": PlaybackState.PLAYING,
    "PAUSED": PlaybackState.PAUSED,
}
METADATA_MOVIE = 1
METADATA_TV = 2
METADATA_MUSIC = 3
METADATA_PHOTO = 4
IGNORED_METADATA_TYPES = frozenset({METADATA_MUSIC, METADATA_PHOTO})
KIND_BY_METADATA_TYPE = {METADATA_MOVIE: TitleKind.MOVIE, METADATA_TV: TitleKind.TV}
RECEIVER_STATUS = "RECEIVER_STATUS"
MEDIA_STATUS = "MEDIA_STATUS"


def _is_ignored_app(app_name: str | None) -> bool:
    return app_name is not None and app_name.startswith("YouTube")


def _running_app(status: dict[str, Any]) -> tuple[str, str | None] | None:
    applications = status.get("applications")
    if not isinstance(applications, list):
        return None
    for raw_app in applications:
        app = as_dict(raw_app)
        if app is None or app.get("isIdleScreen") is True:
            continue
        app_id = text(app.get("appId"))
        if app_id is not None:
            return app_id, text(app.get("displayName"))
    return None


def _content_id(media: dict[str, Any] | None, item: dict[str, Any]) -> str | None:
    for source in (media, item):
        if source is not None:
            content_id = identifier(source.get("contentId"))
            if content_id is not None:
                return content_id
    return None


def _metadata_type(metadata: dict[str, Any] | None, media: dict[str, Any] | None) -> int | None:
    value = metadata.get("metadataType") if metadata is not None else None
    if value is None and media is not None:
        value = media.get("metadataType")
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def _reported_from_metadata(metadata: dict[str, Any]) -> ReportedTitle | None:
    series_title = text(metadata.get("seriesTitle"))
    if series_title is not None:
        return ReportedTitle(
            name=series_title,
            kind=TitleKind.TV,
            season=whole_number(metadata.get("season")),
            episode=whole_number(metadata.get("episode")),
        )
    title_name = text(metadata.get("title"))
    if title_name is None:
        return None
    metadata_type = _metadata_type(metadata, None)
    kind = KIND_BY_METADATA_TYPE.get(metadata_type) if metadata_type is not None else None
    year = year_from_date(metadata.get("releaseDate")) if kind is TitleKind.MOVIE else None
    return ReportedTitle(name=title_name, kind=kind, year=year)


def _merge_reported(
    previous: ReportedTitle | None,
    new: ReportedTitle | None,
    *,
    previous_from_series: bool,
    metadata: dict[str, Any] | None,
) -> ReportedTitle | None:
    if new is None or previous is None:
        return new if new is not None else previous
    has_new_series = metadata is not None and text(metadata.get("seriesTitle")) is not None
    if previous_from_series and not has_new_series:
        season = whole_number(metadata.get("season")) if metadata is not None else None
        episode = whole_number(metadata.get("episode")) if metadata is not None else None
        return replace(
            previous,
            season=season if season is not None else previous.season,
            episode=episode if episode is not None else previous.episode,
        )
    if previous.name != new.name:
        return new
    return ReportedTitle(
        name=new.name,
        kind=new.kind if new.kind is not None else previous.kind,
        year=new.year if new.year is not None else previous.year,
        season=new.season if new.season is not None else previous.season,
        episode=new.episode if new.episode is not None else previous.episode,
    )


class PlayerTracker:
    """Build the playback of one player from its raw Cast messages."""

    def __init__(self, player: str) -> None:
        self._player = player
        self._app_id: str | None = None
        self._app_name: str | None = None
        self._app_ignored = False
        self._playback: Playback | None = None
        self._session_id: str | None = None
        self._content_id: str | None = None
        self._media_ignored = False
        self._reported_from_series = False

    @property
    def playback(self) -> Playback | None:
        """The player's current playback, or None when nothing is playing."""
        return self._playback

    def apply(self, namespace: str, payload: object, received_at: datetime) -> None:
        """Apply one raw message received from the player."""
        data = as_dict(payload)
        if data is None:
            return
        if namespace == RECEIVER_NAMESPACE:
            self._apply_receiver(data)
        elif namespace == MEDIA_NAMESPACE:
            self._apply_media(data, received_at)

    def _clear_playback(self) -> None:
        self._playback = None
        self._session_id = None
        self._content_id = None
        self._media_ignored = False
        self._reported_from_series = False

    def _set_app(self, app_id: str | None, app_name: str | None) -> None:
        self._clear_playback()
        self._app_id = app_id
        self._app_name = app_name
        self._app_ignored = _is_ignored_app(app_name)

    def _apply_receiver(self, payload: dict[str, Any]) -> None:
        if payload.get("type") != RECEIVER_STATUS:
            return
        status = as_dict(payload.get("status"))
        if status is None:
            return
        running = _running_app(status)
        if running is None:
            self._set_app(None, None)
            return
        app_id, app_name = running
        if app_id != self._app_id:
            self._set_app(app_id, app_name)
            return
        if app_name is not None:
            self._app_name = app_name
        if self._app_ignored or _is_ignored_app(self._app_name):
            self._app_ignored = True
            self._clear_playback()
            return
        if self._playback is not None and self._playback.app_name != self._app_name:
            self._playback = replace(self._playback, app_name=self._app_name)

    def _apply_media(self, payload: dict[str, Any], received_at: datetime) -> None:
        if payload.get("type") != MEDIA_STATUS:
            return
        if self._app_id is None or self._app_ignored:
            return
        items = payload.get("status")
        if not isinstance(items, list):
            return
        if not items:
            self._clear_playback()
            return
        item = next((data for raw in items if (data := as_dict(raw)) is not None), None)
        if item is None:
            return
        self._apply_media_item(item, received_at)

    def _is_new_media(self, session_id: str | None, content_id: str | None) -> bool:
        if self._playback is None and self._session_id is None and self._content_id is None:
            return True
        if (
            session_id is not None
            and self._session_id is not None
            and session_id != self._session_id
        ):
            return True
        return (
            content_id is not None
            and self._content_id is not None
            and content_id != self._content_id
        )

    def _apply_media_item(self, item: dict[str, Any], received_at: datetime) -> None:
        keep_going, state = self._read_state(item)
        if not keep_going:
            return
        media = media_for_item(item)
        session_id = identifier(item.get("mediaSessionId"))
        content_id = _content_id(media, item)
        previous = self._playback
        if self._is_new_media(session_id, content_id):
            previous = None
            self._playback = None
            self._media_ignored = False
            self._session_id = session_id
            self._content_id = content_id
        else:
            if session_id is not None:
                self._session_id = session_id
            if content_id is not None:
                self._content_id = content_id
        if self._media_ignored:
            return
        metadata = as_dict(media.get("metadata")) if media is not None else None
        metadata_type = _metadata_type(metadata, media)
        if metadata_type in IGNORED_METADATA_TYPES:
            self._playback = None
            self._media_ignored = True
            return
        playback_state = state if state is not None else (previous.state if previous else None)
        if playback_state is None:
            return
        self._playback = self._build_playback(item, media, playback_state, previous, received_at)

    def _read_state(self, item: dict[str, Any]) -> tuple[bool, PlaybackState | None]:
        player_state = item.get("playerState")
        if not isinstance(player_state, str):
            return True, None
        if player_state == IDLE_STATE:
            self._clear_playback()
            return False, None
        returned_state = STATE_NAMES.get(player_state)
        if returned_state is None:
            return False, None
        return True, returned_state

    def _build_playback(
        self,
        item: dict[str, Any],
        media: dict[str, Any] | None,
        state: PlaybackState,
        previous: Playback | None,
        received_at: datetime,
    ) -> Playback:
        metadata = as_dict(media.get("metadata")) if media is not None else None
        reported = _reported_from_metadata(metadata) if metadata is not None else None
        previous_from_series = previous is not None and self._reported_from_series
        if previous is not None:
            reported = _merge_reported(
                previous.reported,
                reported,
                previous_from_series=previous_from_series,
                metadata=metadata,
            )
        has_new_series = metadata is not None and text(metadata.get("seriesTitle")) is not None
        self._reported_from_series = has_new_series or previous_from_series
        position = seconds(item.get("currentTime"))
        if position is None and previous is not None:
            position = previous.position_at(received_at)
        duration = seconds(media.get("duration")) if media is not None else None
        if duration is None and previous is not None:
            duration = previous.duration
        first_seen_at = previous.first_seen_at if previous is not None else received_at
        position_first = previous.position_when_first_seen if previous is not None else position
        return Playback(
            player=self._player,
            state=state,
            updated_at=received_at,
            first_seen_at=first_seen_at,
            app_name=self._app_name,
            reported=reported,
            position=position,
            duration=duration,
            position_when_first_seen=position_first,
        )
