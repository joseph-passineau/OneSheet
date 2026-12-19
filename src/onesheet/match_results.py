"""Cached match results and the lookups still pending."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from onesheet.matching import MatchReason, MatchResult
from onesheet.playback import Playback, ReportedTitle

CATALOG_ERROR_RETRY = timedelta(seconds=60)
SECONDS_PER_MINUTE = 60


@dataclass(frozen=True)
class MatchRequest:
    """A title lookup, ignoring episode and playback position."""

    reported: ReportedTitle
    duration_minutes: int | None


@dataclass
class _CachedResult:
    result: MatchResult
    stored_at: datetime
    retry_at: datetime | None = None


def request_for(playback: Playback) -> MatchRequest | None:
    """Build the lookup for a playback, if it reports a title."""
    reported = playback.reported
    if reported is None:
        return None
    bare = replace(reported, season=None, episode=None)
    minutes = None
    if playback.duration is not None:
        minutes = round(playback.duration.total_seconds() / SECONDS_PER_MINUTE)
    return MatchRequest(reported=bare, duration_minutes=minutes)


class MatchResults:
    """Remember cached lookups and the ones already in flight."""

    RESULT_LIFETIME = timedelta(hours=24)

    def __init__(self) -> None:
        self._results: dict[MatchRequest, _CachedResult] = {}
        self._pending: set[MatchRequest] = set()

    def forget_expired(self, now: datetime) -> None:
        for request, cached in list(self._results.items()):
            if now - cached.stored_at >= self.RESULT_LIFETIME:
                del self._results[request]

    def requests(self, playbacks: list[Playback], now: datetime) -> list[MatchRequest]:
        """Return each lookup that is needed and not already in flight."""
        self.forget_expired(now)
        requests: list[MatchRequest] = []
        for playback in playbacks:
            request = request_for(playback)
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

    def finished(self, request: MatchRequest, result: MatchResult, now: datetime) -> None:
        self._pending.discard(request)
        retry_at = now + CATALOG_ERROR_RETRY if result.reason is MatchReason.CATALOG_ERROR else None
        self._results[request] = _CachedResult(result=result, stored_at=now, retry_at=retry_at)

    def result_for(self, request: MatchRequest) -> MatchResult | None:
        cached = self._results.get(request)
        return cached.result if cached is not None else None

    def clear(self) -> None:
        """Forget every cached result and pending lookup."""
        self._results.clear()
        self._pending.clear()
