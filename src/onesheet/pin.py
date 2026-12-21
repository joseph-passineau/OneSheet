"""Check and change the optional PIN, and keep its sessions in memory."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from onesheet.sessions import Sessions, TryLimit
from onesheet.settings import PinSettings, SettingsStore

PIN_MIN_DIGITS = 4
PIN_MAX_DIGITS = 6
PIN_PATTERN = re.compile(r"[0-9]{4,6}")
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SALT_BYTES = 16
HASH_BYTES = 32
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


class PinService:
    """Verify, set and remove the PIN, with sessions and attempts in memory."""

    def __init__(
        self,
        settings_store: SettingsStore,
        clock: Callable[[], datetime],
        sessions: Sessions | None = None,
    ) -> None:
        self._settings_store = settings_store
        self._clock = clock
        self._sessions = Sessions() if sessions is None else sessions
        self._tries = TryLimit()

    def now(self) -> datetime:
        """Return the service clock's time."""
        return self._clock()

    def is_set(self) -> bool:
        """Return whether a PIN is saved in the database."""
        return self._settings_store.load_pin() is not None

    def open(self, pin: object, now: datetime) -> PinOpenResult:
        """Try a PIN and return the new session token when it is right."""
        if self._tries.is_blocked(now):
            return PinOpenResult(status=PinOpenStatus.TOO_MANY)
        saved = self._settings_store.load_pin()
        if saved is None:
            return PinOpenResult(status=PinOpenStatus.WRONG)
        if not isinstance(pin, str) or not verify_pin(pin, saved):
            if self._tries.record_wrong(now):
                return PinOpenResult(status=PinOpenStatus.TOO_MANY)
            return PinOpenResult(status=PinOpenStatus.WRONG)
        self._tries.reset()
        return PinOpenResult(status=PinOpenStatus.OPENED, token=self._sessions.open(now))

    def is_open(self, token: str | None, now: datetime) -> bool:
        """Return whether a cookie token still has an open session."""
        return self._sessions.check(token, now)

    def set_pin(self, pin: str, current_token: str | None, now: datetime) -> str | None:
        """Hash and save a new PIN, closing every other session.

        Return a new session token when this phone has no session to keep.
        """
        self._settings_store.save_pin(hash_pin(pin))
        self._tries.reset()
        if self._sessions.close_others(current_token, now):
            return None
        return self._sessions.open(now)

    def remove_pin(self) -> None:
        """Remove the saved PIN and close every session."""
        self._settings_store.remove_pin()
        self._sessions.close_all()
        self._tries.reset()
