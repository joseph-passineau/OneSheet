"""Hold on to the last playback worth showing, so screens do not flicker."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from onesheet.now_playing import MatchedPlayback

HOLD_TIME = timedelta(seconds=10)


@dataclass
class _PlayerState:
    settled: MatchedPlayback | None = None
    waiting_since: datetime | None = None


class Settling:
    """Keep each player's last playback worth showing through short gaps."""

    def __init__(self) -> None:
        self._players: dict[str, _PlayerState] = {}

    def _settle_known(self, matched: MatchedPlayback) -> MatchedPlayback:
        state = self._players.setdefault(matched.playback.player, _PlayerState())
        state.settled = matched
        state.waiting_since = None
        return matched

    def _settle_unknown(self, matched: MatchedPlayback, now: datetime) -> MatchedPlayback | None:
        state = self._players.setdefault(matched.playback.player, _PlayerState())
        if state.settled is not None and state.settled.title is None:
            state.settled = matched
            state.waiting_since = None
            return matched
        if state.waiting_since is None:
            state.waiting_since = now
        elif now - state.waiting_since >= HOLD_TIME:
            state.settled = matched
            state.waiting_since = None
            return matched
        return state.settled

    def _keep_stopped(self, state: _PlayerState, now: datetime) -> bool:
        if state.settled is None:
            return False
        if state.waiting_since is None:
            state.waiting_since = now
        return now - state.waiting_since < HOLD_TIME

    def update(self, current: Sequence[MatchedPlayback], now: datetime) -> list[MatchedPlayback]:
        """Return the playbacks to show, holding old ones through brief gaps."""
        chosen: dict[str, MatchedPlayback] = {}
        seen: set[str] = set()
        for matched in current:
            player = matched.playback.player
            seen.add(player)
            value = (
                self._settle_known(matched)
                if matched.title is not None
                else self._settle_unknown(matched, now)
            )
            if value is not None:
                chosen[player] = value
        for player in list(self._players):
            if player in seen:
                continue
            state = self._players[player]
            if self._keep_stopped(state, now) and state.settled is not None:
                chosen[player] = state.settled
            else:
                del self._players[player]
        return [chosen[player] for player in self._players if player in chosen]
