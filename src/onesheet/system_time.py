"""A time zone that asks the computer for the offset of each date."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, tzinfo


class SystemTimeZone(tzinfo):
    """Use the computer's local rules instead of a fixed offset."""

    def _local(self, dt: datetime) -> datetime:
        return dt.replace(tzinfo=None).astimezone()

    def utcoffset(self, dt: datetime | None) -> timedelta | None:
        if dt is None:
            return None
        return self._local(dt).utcoffset()

    def dst(self, dt: datetime | None) -> timedelta | None:
        if dt is None:
            return None
        return self._local(dt).dst()

    def tzname(self, dt: datetime | None) -> str | None:
        if dt is None:
            return None
        return self._local(dt).tzname()

    def fromutc(self, dt: datetime) -> datetime:
        utc = dt.replace(tzinfo=UTC)
        local = utc.astimezone()
        offset = local.utcoffset()
        if offset is None:
            return utc.replace(tzinfo=self)
        return (utc + offset).replace(tzinfo=self)


def local_clock() -> datetime:
    """Return the current time in the computer's local time zone."""
    return datetime.now(SystemTimeZone())
