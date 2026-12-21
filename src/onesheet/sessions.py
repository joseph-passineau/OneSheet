"""Keep login sessions and try limits in memory."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

SESSION_TOKEN_BYTES = 32
SESSION_LIFETIME = timedelta(minutes=30)
MAX_WRONG_TRIES = 5
BLOCK_DURATION = timedelta(minutes=1)


class OpenStatus(StrEnum):
    """What happened when a PIN or pairing number was tried."""

    OPENED = "opened"
    WRONG = "wrong"
    TOO_MANY = "too_many"


@dataclass(frozen=True)
class OpenResult:
    """The new session token when a code was right, and its status."""

    status: OpenStatus
    token: str | None = None


@dataclass
class _Session:
    fingerprint: str
    last_seen: datetime


def _fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class Sessions:
    """Open, check and close the sessions kept in memory."""

    def __init__(self) -> None:
        self._sessions: list[_Session] = []

    def open(self, now: datetime) -> str:
        """Open a new session and return its token."""
        token = secrets.token_hex(SESSION_TOKEN_BYTES)
        self._sessions.append(_Session(fingerprint=_fingerprint(token), last_seen=now))
        return token

    def _clean(self, now: datetime) -> None:
        self._sessions = [
            session
            for session in self._sessions
            if session.last_seen <= now and now - session.last_seen < SESSION_LIFETIME
        ]

    def check(self, token: str | None, now: datetime) -> bool:
        """Return whether a token still has an open session."""
        if not token:
            return False
        candidate = _fingerprint(token)
        self._clean(now)
        for session in self._sessions:
            if hmac.compare_digest(session.fingerprint, candidate):
                session.last_seen = now
                return True
        return False

    def close_others(self, current_token: str | None, now: datetime) -> bool:
        """Keep only the current session; return whether one was kept."""
        if not current_token:
            self._sessions = []
            return False
        candidate = _fingerprint(current_token)
        kept: list[_Session] = []
        for session in self._sessions:
            if hmac.compare_digest(session.fingerprint, candidate):
                session.last_seen = now
                kept.append(session)
        self._sessions = kept
        return bool(kept)

    def close_all(self) -> None:
        """Close every session."""
        self._sessions = []


class TryLimit:
    """Block every try for one minute after five wrong ones in a row."""

    def __init__(self) -> None:
        self._wrong = 0
        self._blocked_at: datetime | None = None

    def _clear_block_if_over(self, now: datetime) -> None:
        if self._blocked_at is None:
            return
        if now < self._blocked_at or now - self._blocked_at >= BLOCK_DURATION:
            self._blocked_at = None
            self._wrong = 0

    def is_blocked(self, now: datetime) -> bool:
        """Return whether tries are blocked at this time."""
        self._clear_block_if_over(now)
        return self._blocked_at is not None

    def record_wrong(self, now: datetime) -> bool:
        """Count a wrong try; return whether tries are now blocked."""
        self._wrong += 1
        if self._wrong >= MAX_WRONG_TRIES:
            self._blocked_at = now
            return True
        return False

    def reset(self) -> None:
        """Clear the wrong tries and the block."""
        self._wrong = 0
        self._blocked_at = None
