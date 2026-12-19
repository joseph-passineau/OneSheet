"""Hold everything that is going on, and say what to show."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from random import Random
from typing import Any

from onesheet.cast.entries import Entry, Kind
from onesheet.darkness import Darkness, DarkReason
from onesheet.display_content import DisplayContent, Timing, apply_protection, build_content
from onesheet.idle import IdlePoster
from onesheet.idle_content import dark_content, idle_content, unknown_idle_content
from onesheet.idle_rotation import IdleRotation, PosterSource
from onesheet.matching import MatchReason, MatchResult
from onesheet.now_playing import Choice, ManualPick, MatchedPlayback, choose, pause, resume
from onesheet.playback import Playback, ReportedTitle
from onesheet.poster_turns import PosterTurns
from onesheet.settings import Settings
from onesheet.settling import Settling
from onesheet.titles import Title
from onesheet.tracker import PlayerTracker

UNKNOWN_PLAYER_NAME = "A player"
CONNECTION_GRACE = timedelta(minutes=2)
RESULT_LIFETIME = timedelta(hours=24)
CATALOG_ERROR_RETRY = timedelta(seconds=60)
CONNECTED_STATUSES = frozenset({"CONNECTED", "CONNECTING"})
SECONDS_PER_MINUTE = 60


@dataclass(frozen=True)
class MatchRequest:
    """A title lookup, ignoring episode and playback position."""

    reported: ReportedTitle
    duration_minutes: int | None


@dataclass(frozen=True)
class EngineState:
    """Everything the views need to draw one moment."""

    choice: Choice
    content: DisplayContent
    player_name: str | None
    reported_name: str | None
    dark_reason: DarkReason | None = None


@dataclass
class _CachedResult:
    result: MatchResult
    stored_at: datetime
    retry_at: datetime | None = None


def _request_for(playback: Playback) -> MatchRequest | None:
    reported = playback.reported
    if reported is None:
        return None
    bare = replace(reported, season=None, episode=None)
    minutes = None
    if playback.duration is not None:
        minutes = round(playback.duration.total_seconds() / SECONDS_PER_MINUTE)
    return MatchRequest(reported=bare, duration_minutes=minutes)


class Engine:
    """Keep the players, matches and manual pick, and build the current state."""

    def __init__(
        self,
        timing: Timing | None = None,
        random_source: Random | None = None,
    ) -> None:
        self._timing = Timing() if timing is None else timing
        self._rotation = IdleRotation(Random() if random_source is None else random_source)
        self._poster_turns = PosterTurns()
        self._darkness = Darkness(self._timing.minute)
        self._idle_posters: PosterSource = []
        self._settings = Settings()
        self._started_at: datetime | None = None
        self._trackers: dict[str, PlayerTracker] = {}
        self._names: dict[str, str] = {}
        self._disconnected_since: dict[str, datetime] = {}
        self._settling = Settling()
        self._results: dict[MatchRequest, _CachedResult] = {}
        self._pending: set[MatchRequest] = set()
        self._pick: ManualPick | None = None

    def _expire_disconnections(self, now: datetime) -> None:
        for player, since in list(self._disconnected_since.items()):
            if now - since >= CONNECTION_GRACE:
                self._trackers.pop(player, None)

    def _forget_expired(self, now: datetime) -> None:
        for request, cached in list(self._results.items()):
            if now - cached.stored_at >= RESULT_LIFETIME:
                del self._results[request]

    def _tracker(self, player: str) -> PlayerTracker:
        tracker = self._trackers.get(player)
        if tracker is None:
            tracker = PlayerTracker(player)
            self._trackers[player] = tracker
        return tracker

    def _handle_player(self, player: str, data: dict[str, Any]) -> None:
        name = data.get("name")
        if isinstance(name, str) and name.strip():
            self._names[player] = name.strip()

    def _handle_connection(self, player: str, data: dict[str, Any], at: datetime) -> None:
        status = data.get("status")
        if isinstance(status, str) and status in CONNECTED_STATUSES:
            self._disconnected_since.pop(player, None)
            return
        if player not in self._disconnected_since:
            self._disconnected_since[player] = at

    def _handle_message(self, player: str, data: dict[str, Any], at: datetime) -> None:
        namespace = data.get("namespace")
        if not isinstance(namespace, str):
            return
        self._tracker(player).apply(namespace, data.get("payload"), at)

    def handle(self, entry: Entry) -> None:
        """Learn a name, apply a message, or note a connection change."""
        self._expire_disconnections(entry.time)
        if entry.player is None:
            return
        player = entry.player
        if entry.kind is Kind.PLAYER:
            self._handle_player(player, entry.data)
        elif entry.kind is Kind.MESSAGE:
            self._handle_message(player, entry.data, entry.time)
        elif entry.kind is Kind.CONNECTION:
            self._handle_connection(player, entry.data, entry.time)

    def _current_playbacks(self, now: datetime) -> list[Playback]:
        self._expire_disconnections(now)
        return [
            playback
            for tracker in self._trackers.values()
            if (playback := tracker.playback) is not None
        ]

    def match_requests(self, now: datetime) -> list[MatchRequest]:
        """Return each lookup that is needed and not already in flight."""
        self._forget_expired(now)
        requests: list[MatchRequest] = []
        for playback in self._current_playbacks(now):
            request = _request_for(playback)
            if request is None or request in requests or request in self._pending:
                continue
            cached = self._results.get(request)
            if cached is not None:
                if cached.result.reason is not MatchReason.CATALOG_ERROR:
                    continue
                if cached.retry_at is None or now < cached.retry_at:
                    continue
            self._pending.add(request)
            requests.append(request)
        return requests

    def match_finished(self, request: MatchRequest, result: MatchResult, now: datetime) -> None:
        """Store the result of one lookup."""
        self._pending.discard(request)
        retry_at = now + CATALOG_ERROR_RETRY if result.reason is MatchReason.CATALOG_ERROR else None
        self._results[request] = _CachedResult(result=result, stored_at=now, retry_at=retry_at)

    def _matched_playback(self, playback: Playback, now: datetime) -> MatchedPlayback:
        request = _request_for(playback)
        if request is None:
            return MatchedPlayback(playback=playback, title=None, suggestions=[])
        cached = self._results.get(request)
        if cached is None:
            return MatchedPlayback(playback=playback, title=None, suggestions=[])
        return MatchedPlayback(
            playback=playback,
            title=cached.result.title,
            suggestions=list(cached.result.suggestions),
        )

    def _settled(self, now: datetime) -> list[MatchedPlayback]:
        self._forget_expired(now)
        current = [
            self._matched_playback(playback, now) for playback in self._current_playbacks(now)
        ]
        return self._settling.update(current, now)

    def pick(self, title: Title, now: datetime) -> None:
        """Pick a title by hand, with the settled players at this moment."""
        settled = self._settled(now)
        snapshot = {matched.playback.player: matched.title for matched in settled}
        self._pick = ManualPick(
            title=title,
            picked_at=now.astimezone(UTC),
            player_snapshot=snapshot,
        )

    def pause_pick(self, now: datetime) -> None:
        """Pause the manual pick, if there is one."""
        if self._pick is not None:
            self._pick = pause(self._pick, now.astimezone(UTC))

    def resume_pick(self, now: datetime) -> None:
        """Resume the manual pick, if there is one."""
        if self._pick is not None:
            self._pick = resume(self._pick, now.astimezone(UTC))

    def end_pick(self) -> None:
        """End the manual pick, if there is one."""
        self._pick = None

    def _player_name(self, player: str) -> str:
        name = self._names.get(player)
        return name if name else UNKNOWN_PLAYER_NAME

    def set_idle(self, posters: PosterSource, settings: Settings) -> None:
        """Receive the idle posters and every settings page to show."""
        self._idle_posters = posters
        self._settings = settings

    def light_up(self) -> None:
        self._darkness.light_up()

    def _current_idle_poster(self, now: datetime) -> IdlePoster | None:
        duration = timedelta(seconds=self._settings.idle.time_per_poster_seconds)
        return self._rotation.current(self._idle_posters, duration, now)

    def _nothing_content(self, now: datetime) -> tuple[DisplayContent, DarkReason | None]:
        started = self._started_at or now
        if now - started < self._timing.first_minute:
            return build_content(None, now), None
        if not self._settings.idle.kinds:
            self._rotation.pause()
            return dark_content(), None
        reason = self._darkness.reason(self._settings.protection, now)
        if reason is not None:
            self._rotation.pause()
            return dark_content(), reason
        poster = self._current_idle_poster(now)
        if poster is not None:
            return idle_content(poster, now.date()), None
        return build_content(None, now), None

    def _unknown_content(self, matched: MatchedPlayback, now: datetime) -> DisplayContent:
        poster = self._current_idle_poster(now)
        if poster is not None:
            return unknown_idle_content(matched.playback, poster, now.date())
        return build_content(matched, now)

    def _content_for(
        self, choice: Choice, now: datetime
    ) -> tuple[DisplayContent, DarkReason | None]:
        if isinstance(choice, ManualPick | MatchedPlayback) and choice.title is not None:
            self._rotation.pause()
            poster_path = self._poster_turns.current(
                choice.title,
                self._settings.playing,
                now,
                self._timing.minute,
            )
            return build_content(choice, now, poster_path=poster_path), None
        self._poster_turns.forget()
        if isinstance(choice, MatchedPlayback):
            return self._unknown_content(choice, now), None
        return self._nothing_content(now)

    def state(self, now: datetime) -> EngineState:
        """Return what to show right now."""
        if self._started_at is None:
            self._started_at = now
        settled = self._settled(now)
        choice = choose(settled, self._pick, now)
        if self._pick is not None and choice is not self._pick:
            self._pick = None
        self._darkness.update(choice is not None, now)
        matched = choice if isinstance(choice, MatchedPlayback) else None
        player_name = self._player_name(matched.playback.player) if matched else None
        reported = matched.playback.reported if matched else None
        reported_name = reported.name if reported is not None else None
        content, dark_reason = self._content_for(choice, now)
        return EngineState(
            choice=choice,
            content=apply_protection(content, self._settings.protection),
            player_name=player_name,
            reported_name=reported_name,
            dark_reason=dark_reason,
        )
