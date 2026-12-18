"""Manual picks across nights when the clock changes."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, tzinfo

import pytest

from onesheet.engine import Engine
from onesheet.now_playing import ManualPick, estimated_end
from onesheet.titles import Title, TitleKind

MOVIE = Title(
    kind=TitleKind.MOVIE,
    tmdb_id=1,
    name="Night Express",
    runtime=timedelta(minutes=132),
    certification="R",
)


class TorontoRules(tzinfo):
    """A small time zone that changes offset at a given UTC and local wall time."""

    def __init__(
        self,
        utc_change: datetime,
        local_change: datetime,
        before: timedelta,
        after: timedelta,
    ) -> None:
        self.utc_change = utc_change
        self.local_change = local_change
        self.before = before
        self.after = after

    def utcoffset(self, dt: datetime | None) -> timedelta | None:
        if dt is None:
            return None
        if dt.replace(tzinfo=None) < self.local_change:
            return self.before
        return self.after

    def dst(self, dt: datetime | None) -> timedelta | None:
        if dt is None:
            return None
        return timedelta(hours=1) if self.utcoffset(dt) == timedelta(hours=-4) else timedelta(0)

    def tzname(self, dt: datetime | None) -> str | None:
        return "Test/Toronto"

    def fromutc(self, dt: datetime) -> datetime:
        offset = self.before if dt.replace(tzinfo=None) < self.utc_change else self.after
        return dt + offset


SPRING = TorontoRules(
    utc_change=datetime(2027, 3, 14, 7, 0),
    local_change=datetime(2027, 3, 14, 3, 0),
    before=timedelta(hours=-5),
    after=timedelta(hours=-4),
)
FALL = TorontoRules(
    utc_change=datetime(2026, 11, 1, 6, 0),
    local_change=datetime(2026, 11, 1, 2, 0),
    before=timedelta(hours=-4),
    after=timedelta(hours=-5),
)


def ends_around(content_facts: list[tuple[str, str]]) -> str:
    for name, value in content_facts:
        if name == "Ends around":
            return value
    raise AssertionError("no Ends around fact")


@pytest.mark.parametrize(
    ("zone", "now", "expected_start", "expected_end_local"),
    [
        (
            SPRING,
            datetime(2027, 3, 14, 1, 0, tzinfo=SPRING),
            datetime(2027, 3, 14, 6, 0, tzinfo=UTC),
            "4:12 AM",
        ),
        (
            FALL,
            datetime(2026, 11, 1, 1, 0, tzinfo=FALL),
            datetime(2026, 11, 1, 5, 0, tzinfo=UTC),
            "2:12 AM",
        ),
    ],
)
def test_pick_end_is_correct_on_a_clock_change_night(
    zone: tzinfo,
    now: datetime,
    expected_start: datetime,
    expected_end_local: str,
) -> None:
    engine = Engine()
    engine.pick(MOVIE, now)
    state = engine.state(now)
    assert isinstance(state.choice, ManualPick)
    assert state.choice.picked_at.tzinfo is UTC
    assert state.choice.picked_at == expected_start
    assert estimated_end(state.choice, now) == expected_start + timedelta(minutes=132)
    assert ends_around(state.content.facts) == expected_end_local
    assert zone is now.tzinfo


def test_pause_and_resume_convert_now_to_utc() -> None:
    engine = Engine()
    start = datetime(2027, 3, 14, 1, 0, tzinfo=SPRING)
    engine.pick(MOVIE, start)
    pause_at = datetime(2027, 3, 14, 1, 30, tzinfo=SPRING)
    engine.pause_pick(pause_at)
    paused = engine.state(pause_at).choice
    assert isinstance(paused, ManualPick)
    assert paused.paused_at is not None
    assert paused.paused_at.tzinfo is UTC
    assert paused.paused_at == datetime(2027, 3, 14, 6, 30, tzinfo=UTC)

    resume_at = datetime(2027, 3, 14, 4, 30, tzinfo=SPRING)
    engine.resume_pick(resume_at)
    resumed = engine.state(resume_at).choice
    assert isinstance(resumed, ManualPick)
    assert resumed.paused_at is None
    assert resumed.total_paused == timedelta(hours=2)
    assert ends_around(engine.state(resume_at).content.facts) == "6:12 AM"
