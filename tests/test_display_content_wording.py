"""Tests for time, duration, progress and missing facts in display content."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone, tzinfo

from display_helpers import NOW, make_playback, matched, movie, pick, reported_episode, show

from onesheet.display_content import build_content
from onesheet.titles import TitleKind


class OffsetChange(tzinfo):
    """A small time zone whose offset changes from -4 to -5 on November 1, 2026."""

    UTC_CHANGE = datetime(2026, 11, 1, 4, 0)
    LOCAL_CHANGE = datetime(2026, 11, 1, 0, 0)

    def utcoffset(self, dt: datetime | None) -> timedelta | None:
        if dt is None:
            return None
        if dt.replace(tzinfo=None) < self.LOCAL_CHANGE:
            return timedelta(hours=-4)
        return timedelta(hours=-5)

    def dst(self, dt: datetime | None) -> timedelta | None:
        if dt is None:
            return None
        return timedelta(hours=1) if self.utcoffset(dt) == timedelta(hours=-4) else timedelta(0)

    def tzname(self, dt: datetime | None) -> str | None:
        return "Test/Eastern"

    def fromutc(self, dt: datetime) -> datetime:
        offset = (
            timedelta(hours=-4)
            if dt.replace(tzinfo=None) < self.UTC_CHANGE
            else timedelta(hours=-5)
        )
        return dt + offset


def test_end_time_after_midnight() -> None:
    title = movie(
        "Night Express",
        runtime=timedelta(hours=2, minutes=12),
        certification="R",
        poster_path="/night-express.svg",
    )
    picked_at = datetime(2026, 12, 20, 22, 0, tzinfo=UTC)
    content = build_content(
        pick(title, picked_at=picked_at), datetime(2026, 12, 20, 23, 0, tzinfo=UTC)
    )
    assert content.facts == [
        ("Started", "10:00 PM"),
        ("Ends around", "12:12 AM"),
        ("Runtime", "2 h 12"),
        ("Rated", "R"),
    ]


def test_times_are_shown_in_the_time_zone_of_now() -> None:
    local = timezone(timedelta(hours=-5))
    title = movie("Night Express", runtime=timedelta(hours=2), certification="R")
    picked_at = datetime(2026, 12, 20, 23, 0, tzinfo=UTC)
    now = datetime(2026, 12, 21, 0, 0, tzinfo=UTC).astimezone(local)
    content = build_content(pick(title, picked_at=picked_at), now)
    assert content.facts[:3] == [
        ("Started", "6:00 PM"),
        ("Ends around", "8:00 PM"),
        ("Runtime", "2 h"),
    ]


def test_duration_wording_and_time_left_rounds_up() -> None:
    short = movie("Night Express", runtime=timedelta(minutes=47), certification=None)
    content = build_content(pick(short), NOW)
    assert ("Runtime", "47 min") in content.facts

    exact_hours = movie("Night Express", runtime=timedelta(hours=2), certification=None)
    exact_content = build_content(pick(exact_hours), NOW)
    assert ("Runtime", "2 h") in exact_content.facts

    show_playback = make_playback(
        reported=reported_episode(),
        position=timedelta(minutes=2, seconds=59),
        duration=timedelta(minutes=50),
    )
    round_up = build_content(matched(show(), show_playback), NOW)
    assert ("Time left", "48 min") in round_up.facts

    nearly_over = make_playback(
        reported=reported_episode(),
        position=timedelta(minutes=49, seconds=30),
        duration=timedelta(minutes=50),
    )
    seconds_left = build_content(matched(show(), nearly_over), NOW)
    assert ("Time left", "1 min") in seconds_left.facts

    at_end = make_playback(
        reported=reported_episode(),
        position=timedelta(minutes=50),
        duration=timedelta(minutes=50),
    )
    assert ("Time left", "0 min") in build_content(matched(show(), at_end), NOW).facts


def test_manual_pick_without_runtime_has_no_progress_or_end_fact() -> None:
    content = build_content(pick(show()), NOW + timedelta(minutes=10))
    assert content.progress is None
    assert content.facts == [("Started", "8:00 PM"), ("Rated", "14+")]


def test_all_unknown_facts_are_left_out() -> None:
    title = movie(
        "Night Express",
        runtime=None,
        certification=None,
        poster_path=None,
    )
    playback = make_playback(
        position=None,
        duration=None,
        position_when_first_seen=None,
    )
    content = build_content(matched(title, playback), NOW)
    assert content.facts == []
    assert content.progress is None
    assert content.message is None
    assert content.poster is None
    assert content.notice is not None
    assert content.notice.heading == "Night Express"
    assert title.kind is TitleKind.MOVIE


def test_end_time_is_correct_when_the_offset_changes() -> None:
    zone = OffsetChange()
    now = datetime(2026, 10, 31, 23, 30, tzinfo=zone)
    title = movie("Night Express", runtime=timedelta(hours=3), certification=None)
    playback = replace(
        make_playback(
            position=timedelta(0),
            duration=timedelta(hours=3),
            position_when_first_seen=timedelta(0),
        ),
        updated_at=now,
        first_seen_at=now,
    )
    detected = build_content(matched(title, playback), now)
    assert ("Ends at", "1:30 AM") in detected.facts
    manual = build_content(pick(title, picked_at=now), now)
    assert ("Ends around", "1:30 AM") in manual.facts
