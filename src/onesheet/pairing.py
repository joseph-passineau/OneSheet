"""Make the pairing number shown during setup and open sessions with it."""

from __future__ import annotations

import hmac
import re
import secrets
from collections.abc import Callable
from datetime import datetime

from onesheet.pin import PinOpenResult, PinOpenStatus
from onesheet.sessions import Sessions, TryLimit

PAIRING_DIGITS = 6
PAIRING_LIMIT = 10**PAIRING_DIGITS
PAIRING_PATTERN = re.compile(r"[0-9]{6}")
WRONG_NUMBER_MESSAGE = "Wrong number. Look at the display."
PAIRING_REQUIRED_MESSAGE = "Type the number shown on the display."
SETUP_ALREADY_DONE_MESSAGE = "The setup is already done."


def make_pairing_number() -> str:
    """Return a random six-digit number, keeping zeros at the front."""
    return f"{secrets.randbelow(PAIRING_LIMIT):0{PAIRING_DIGITS}d}"


class Pairing:
    """The number shown on the display, its sessions and its own try limit."""

    def __init__(self, sessions: Sessions, clock: Callable[[], datetime]) -> None:
        self._sessions = sessions
        self._clock = clock
        self._tries = TryLimit()
        self._number = make_pairing_number()

    def now(self) -> datetime:
        """Return the service clock's time."""
        return self._clock()

    @property
    def number(self) -> str:
        """Return the number shown on the display."""
        return self._number

    def _matches(self, value: object) -> bool:
        if not isinstance(value, str):
            return False
        cleaned = value.replace(" ", "")
        if PAIRING_PATTERN.fullmatch(cleaned) is None:
            return False
        return hmac.compare_digest(cleaned, self._number)

    def open(self, value: object, now: datetime) -> PinOpenResult:
        """Try a number and return a session token when it is right."""
        if self._tries.is_blocked(now):
            return PinOpenResult(status=PinOpenStatus.TOO_MANY)
        if not self._matches(value):
            if self._tries.record_wrong(now):
                return PinOpenResult(status=PinOpenStatus.TOO_MANY)
            return PinOpenResult(status=PinOpenStatus.WRONG)
        self._tries.reset()
        return PinOpenResult(status=PinOpenStatus.OPENED, token=self._sessions.open(now))

    def is_open(self, token: str | None, now: datetime) -> bool:
        """Return whether a cookie token still has an open session."""
        return self._sessions.check(token, now)
