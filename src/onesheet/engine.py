"""Hold everything that is going on, and say what to show."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from random import Random
from typing import Any

from onesheet.cast.entries import Entry, Kind
from onesheet.darkness import Darkness, DarkReason
from onesheet.diagnostics import Diagnostics
from onesheet.display_content import DisplayContent, Timing, apply_protection, build_content
from onesheet.idle import IdlePoster
from onesheet.idle_content import dark_content, idle_content, unknown_idle_content
from onesheet.idle_rotation import IdleRotation, PosterSource
from onesheet.match_results import MatchRequest, MatchResults, request_for
from onesheet.matching import MatchResult
from onesheet.now_playing import Choice, ManualPick, MatchedPlayback, choose, pause, resume
from onesheet.playback import Playback
from onesheet.players import PlayerList, follows_player
from onesheet.poster_turns import PosterTurns
from onesheet.settings import Settings
from onesheet.settling import Settling
from onesheet.titles import Title
from onesheet.tracker import PlayerTracker

UNKNOWN_PLAYER_NAME = "A player"
CONNECTION_GRACE = timedelta(minutes=2)
CONNECTED_STATUSES = frozenset({"CONNECTED", "CONNECTING"})


@dataclass(frozen=True)
class EngineState:
    """Everything the views need to draw one moment."""

    choice: Choice
    content: DisplayContent
    player_name: str | None
    reported_name: str | None
    dark_reason: DarkReason | None = None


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
        self._players = PlayerList()
        self._diagnostics = Diagnostics()
        self._disconnected_since: dict[str, datetime] = {}
        self._settling = Settling()
        self._results = MatchResults()
        self._pick: ManualPick | None = None

    def _expire_disconnections(self, now: datetime) -> None:
        for player, since in list(self._disconnected_since.items()):
            if now - since >= CONNECTION_GRACE:
                self._trackers.pop(player, None)

    def _tracker(self, player: str) -> PlayerTracker:
        tracker = self._trackers.get(player)
        if tracker is None:
            tracker = PlayerTracker(player)
            self._trackers[player] = tracker
        return tracker

    @property
    def players(self) -> PlayerList:
        """Return the players seen since the start."""
        return self._players

    @property
    def diagnostics(self) -> Diagnostics:
        """Return the recent raw data kept for diagnostics."""
        return self._diagnostics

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
        self._players.handle(entry)
        self._diagnostics.handle(entry)
        if entry.kind is Kind.MESSAGE:
            self._handle_message(player, entry.data, entry.time)
        elif entry.kind is Kind.CONNECTION:
            self._handle_connection(player, entry.data, entry.time)

    def _is_followed(self, player: str) -> bool:
        known = self._players.get(player)
        cast_type = known.cast_type if known is not None else None
        return follows_player(player, self._settings.players.followed, cast_type)

    def _current_playbacks(self, now: datetime) -> list[Playback]:
        self._expire_disconnections(now)
        return [
            playback
            for player, tracker in self._trackers.items()
            if self._is_followed(player) and (playback := tracker.playback) is not None
        ]

    def match_requests(self, now: datetime) -> list[MatchRequest]:
        """Return each lookup that is needed and not already in flight."""
        return self._results.requests(self._current_playbacks(now), now)

    def match_finished(self, request: MatchRequest, result: MatchResult, now: datetime) -> None:
        """Store the result of one lookup."""
        self._results.finished(request, result, now)

    def _matched_playback(self, playback: Playback, now: datetime) -> MatchedPlayback:
        request = request_for(playback)
        if request is None:
            return MatchedPlayback(playback=playback, title=None, suggestions=[])
        result = self._results.result_for(request)
        if result is None:
            return MatchedPlayback(playback=playback, title=None, suggestions=[])
        return MatchedPlayback(
            playback=playback,
            title=result.title,
            suggestions=list(result.suggestions),
        )

    def _settled(self, now: datetime) -> list[MatchedPlayback]:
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

    def forget_matches(self) -> None:
        """Forget cached match results, as after a language change."""
        self._results.clear()

    def manual_pick_title(self) -> Title | None:
        """Return the title picked by hand, if there is one."""
        return self._pick.title if self._pick is not None else None

    def replace_pick_title(self, title: Title) -> None:
        """Replace the manual pick's title if it is still the same title."""
        if self._pick is None:
            return
        current = self._pick.title
        if current.kind is not title.kind or current.tmdb_id != title.tmdb_id:
            return
        self._pick = replace(self._pick, title=title)

    def _player_name(self, player: str) -> str:
        name = self._players.name_of(player)
        return name if name else UNKNOWN_PLAYER_NAME

    def set_idle(self, posters: PosterSource, settings: Settings) -> None:
        """Receive the idle posters and every settings page to show."""
        self._idle_posters = posters
        self._settings = settings

    def light_up(self) -> None:
        self._darkness.light_up()

    def restart_first_minute(self, now: datetime) -> None:
        """Start the usual first minute again, as when setup ends."""
        self._started_at = now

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
