"""Decide when the screen goes dark to protect it from burn-in."""

from __future__ import annotations

from datetime import datetime, timedelta
from enum import StrEnum

from onesheet.settings import ProtectionSettings

MAX_ADDED_PER_UPDATE = timedelta(seconds=5)
LIGHT_UP_MINUTES = 30


class DarkReason(StrEnum):
    """Why the screen is dark."""

    NIGHT = "night"
    QUIET = "quiet"


def _in_night_hours(settings: ProtectionSettings, now: datetime) -> bool:
    if not settings.night:
        return False
    current = now.time()
    start = settings.night_from
    end = settings.night_to
    if start < end:
        return start <= current < end
    return current >= start or current < end


class Darkness:
    """Follow playing time and return why the screen should be dark."""

    def __init__(self, minute: timedelta = timedelta(minutes=1)) -> None:
        self._minute = minute
        self._last_update: datetime | None = None
        self._playing = False
        self._quiet_for = timedelta(0)
        self._light_up_remaining = timedelta(0)

    def update(self, playing: bool, now: datetime) -> None:
        """Note whether something is playing at now."""
        elapsed = timedelta(0)
        if self._last_update is not None:
            since_last = now - self._last_update
            if since_last > timedelta(0):
                elapsed = min(since_last, MAX_ADDED_PER_UPDATE)
        self._last_update = now
        if playing:
            self._playing = True
            self._quiet_for = timedelta(0)
            self._light_up_remaining = timedelta(0)
            return
        if self._playing:
            self._quiet_for = timedelta(0)
        else:
            self._quiet_for += elapsed
        self._playing = False
        if self._light_up_remaining > timedelta(0):
            self._light_up_remaining = max(timedelta(0), self._light_up_remaining - elapsed)

    def light_up(self) -> None:
        """Light the screen for thirty minutes, starting the wait over."""
        self._light_up_remaining = self._minute * LIGHT_UP_MINUTES

    def reason(self, settings: ProtectionSettings, now: datetime) -> DarkReason | None:
        """Return why the screen is dark right now, or None when it is lit."""
        if self._playing or self._light_up_remaining > timedelta(0):
            return None
        if _in_night_hours(settings, now):
            return DarkReason.NIGHT
        if settings.dark_after_minutes is not None:
            quiet_limit = self._minute * settings.dark_after_minutes
            if self._quiet_for >= quiet_limit:
                return DarkReason.QUIET
        return None
