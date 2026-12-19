"""Check and change the optional PIN, and keep its sessions in memory."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from onesheet.settings import PinSettings, SettingsStore

PIN_MIN_DIGITS = 4
PIN_MAX_DIGITS = 6
PIN_PATTERN = re.compile(r"[0-9]{4,6}")
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SALT_BYTES = 16
HASH_BYTES = 32
SESSION_TOKEN_BYTES = 32
SESSION_LIFETIME = timedelta(minutes=30)
MAX_WRONG_TRIES = 5
BLOCK_DURATION = timedelta(minutes=1)
WRONG_PIN_MESSAGE = "Wrong PIN."
TOO_MANY_TRIES_MESSAGE = "Too many tries. Wait one minute."
PIN_FORMAT_MESSAGE = "The PIN must have 4 to 6 digits."
PIN_REQUIRED_MESSAGE = "Enter the PIN."


class PinOpenStatus(StrEnum):
    OPENED = "opened"
    WRONG = "wrong"
    TOO_MANY = "too_many"


@dataclass(frozen=True)
class PinOpenResult:
    """What happened when a PIN was tried."""

    status: PinOpenStatus
    token: str | None = None


@dataclass
class _Session:
    fingerprint: str
    last_seen: datetime


def is_valid_pin(value: object) -> bool:
    """Return whether a PIN is 4 to 6 digits."""
    return isinstance(value, str) and PIN_PATTERN.fullmatch(value) is not None


def _derive(pin: str, salt: bytes) -> bytes:
    return hashlib.scrypt(
        pin.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=HASH_BYTES,
    )


def hash_pin(pin: str) -> PinSettings:
    """Return a new salted scrypt hash for a PIN."""
    salt = secrets.token_bytes(SALT_BYTES)
    digest = _derive(pin, salt)
    return PinSettings(salt=salt.hex(), hash=digest.hex())


def verify_pin(pin: str, saved: PinSettings) -> bool:
    """Return whether a PIN matches the saved salted hash."""
    try:
        salt = bytes.fromhex(saved.salt)
        saved_hash = bytes.fromhex(saved.hash)
    except ValueError:
        return False
    if not is_valid_pin(pin):
        return False
    return hmac.compare_digest(_derive(pin, salt), saved_hash)


def _fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class PinService:
    """Verify, set and remove the PIN, with sessions and attempts in memory."""

    def __init__(self, settings_store: SettingsStore, clock: Callable[[], datetime]) -> None:
        self._settings_store = settings_store
        self._clock = clock
        self._sessions: list[_Session] = []
        self._wrong = 0
        self._blocked_at: datetime | None = None

    def now(self) -> datetime:
        """Return the service clock's time."""
        return self._clock()

    def is_set(self) -> bool:
        """Return whether a PIN is saved in the database."""
        return self._settings_store.load_pin() is not None

    def _clear_block_if_over(self, now: datetime) -> None:
        if self._blocked_at is None:
            return
        if now < self._blocked_at or now - self._blocked_at >= BLOCK_DURATION:
            self._blocked_at = None
            self._wrong = 0

    def _blocked(self, now: datetime) -> bool:
        self._clear_block_if_over(now)
        return self._blocked_at is not None

    def _new_session(self, now: datetime) -> str:
        token = secrets.token_hex(SESSION_TOKEN_BYTES)
        self._sessions.append(_Session(fingerprint=_fingerprint(token), last_seen=now))
        return token

    def open(self, pin: object, now: datetime) -> PinOpenResult:
        """Try a PIN and return the new session token when it is right."""
        if self._blocked(now):
            return PinOpenResult(status=PinOpenStatus.TOO_MANY)
        saved = self._settings_store.load_pin()
        if saved is None:
            return PinOpenResult(status=PinOpenStatus.WRONG)
        if not isinstance(pin, str) or not verify_pin(pin, saved):
            self._wrong += 1
            if self._wrong >= MAX_WRONG_TRIES:
                self._blocked_at = now
                return PinOpenResult(status=PinOpenStatus.TOO_MANY)
            return PinOpenResult(status=PinOpenStatus.WRONG)
        self._wrong = 0
        self._blocked_at = None
        return PinOpenResult(status=PinOpenStatus.OPENED, token=self._new_session(now))

    def _clean_sessions(self, now: datetime) -> None:
        self._sessions = [
            session
            for session in self._sessions
            if session.last_seen <= now and now - session.last_seen < SESSION_LIFETIME
        ]

    def is_open(self, token: str | None, now: datetime) -> bool:
        """Return whether a cookie token still has an open session."""
        if not token:
            return False
        candidate = _fingerprint(token)
        self._clean_sessions(now)
        for session in self._sessions:
            if hmac.compare_digest(session.fingerprint, candidate):
                session.last_seen = now
                return True
        return False

    def _close_other_sessions(self, current_token: str | None, now: datetime) -> None:
        if not current_token:
            self._sessions = []
            return
        candidate = _fingerprint(current_token)
        kept: list[_Session] = []
        for session in self._sessions:
            if hmac.compare_digest(session.fingerprint, candidate):
                session.last_seen = now
                kept.append(session)
        self._sessions = kept

    def set_pin(self, pin: str, current_token: str | None, now: datetime) -> str | None:
        """Hash and save a new PIN, closing every other session.

        Return a new session token when this phone has no session to keep.
        """
        self._settings_store.save_pin(hash_pin(pin))
        self._wrong = 0
        self._blocked_at = None
        self._close_other_sessions(current_token, now)
        if self._sessions:
            return None
        return self._new_session(now)

    def remove_pin(self) -> None:
        """Remove the saved PIN and close every session."""
        self._settings_store.remove_pin()
        self._sessions = []
        self._wrong = 0
        self._blocked_at = None
