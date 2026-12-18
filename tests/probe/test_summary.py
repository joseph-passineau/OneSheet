"""Tests for probe summaries."""

from datetime import UTC, datetime

from onesheet.probe.recording import Entry, Kind
from onesheet.probe.summary import SummaryRow, format_summary, summarize

RECEIVER = "urn:x-cast:com.google.cast.receiver"
MEDIA = "urn:x-cast:com.google.cast.media"
PLAYER_ONE = "00000000-0000-0000-0000-000000000001"
PLAYER_TWO = "00000000-0000-0000-0000-000000000002"


def entry(kind: Kind, player: str | None, data: dict[str, object]) -> Entry:
    return Entry(
        time=datetime(2026, 12, 20, 20, 0, tzinfo=UTC), kind=kind, player=player, data=data
    )


def player_entry(player: str, name: str) -> Entry:
    return entry(
        Kind.PLAYER,
        player,
        {"name": name, "model": "Made Up", "manufacturer": "Invented", "cast_type": "cast"},
    )


def receiver_status(player: str, display_name: str, idle: bool = False) -> Entry:
    return entry(
        Kind.MESSAGE,
        player,
        {
            "namespace": RECEIVER,
            "payload": {
                "type": "RECEIVER_STATUS",
                "status": {
                    "applications": [
                        {"displayName": display_name, "appId": "app-1", "isIdleScreen": idle}
                    ]
                },
            },
        },
    )


def media_status(player: str, media: dict[str, object] | None) -> Entry:
    item: dict[str, object] = {"playerState": "PLAYING"}
    if media is not None:
        item["media"] = media
    return entry(
        Kind.MESSAGE,
        player,
        {"namespace": MEDIA, "payload": {"type": "MEDIA_STATUS", "status": [item]}},
    )


def test_app_with_title() -> None:
    rows = summarize(
        [
            player_entry(PLAYER_ONE, "Living Room"),
            receiver_status(PLAYER_ONE, "Example Movies"),
            media_status(
                PLAYER_ONE,
                {"duration": 7920.0, "metadata": {"title": "The Last Lighthouse"}},
            ),
        ]
    )
    assert rows == [
        SummaryRow(
            note="(no note)",
            player="Living Room",
            app="Example Movies",
            title="The Last Lighthouse",
            series="",
            duration="yes",
            titles_seen=1,
        )
    ]


def test_app_without_title_still_gets_a_row() -> None:
    rows = summarize([receiver_status("00000000-0000-0000-0000-000000000003", "Example Movies")])
    assert rows == [
        SummaryRow(
            note="(no note)",
            player="00000000-0000-0000-0000-000000000003",
            app="Example Movies",
            title="none",
            series="",
            duration="no",
            titles_seen=0,
        )
    ]


def test_series_includes_season_and_episode() -> None:
    rows = summarize(
        [
            receiver_status(PLAYER_ONE, "Example Shows"),
            media_status(
                PLAYER_ONE,
                {
                    "duration": 2700.0,
                    "metadata": {
                        "title": "The Long Wait",
                        "seriesTitle": "Hollow Orbit",
                        "season": 2,
                        "episode": 4,
                    },
                },
            ),
        ]
    )
    assert rows[0].series == "Hollow Orbit S2 E4"
    assert rows[0].title == "The Long Wait"
    assert rows[0].duration == "yes"


def test_two_players_at_once_keep_first_appearance_order() -> None:
    rows = summarize(
        [
            receiver_status(PLAYER_TWO, "Second App"),
            receiver_status(PLAYER_ONE, "First App"),
            media_status(PLAYER_TWO, {"metadata": {"title": "Paper Foxes"}}),
        ]
    )
    assert [(row.player, row.app, row.title) for row in rows] == [
        (PLAYER_TWO, "Second App", "Paper Foxes"),
        (PLAYER_ONE, "First App", "none"),
    ]


def test_blank_title_and_series_are_treated_as_missing() -> None:
    rows = summarize(
        [
            receiver_status(PLAYER_ONE, "Example Movies"),
            media_status(PLAYER_ONE, {"metadata": {"title": "", "seriesTitle": ""}}),
            media_status(PLAYER_ONE, {"metadata": {"title": "   ", "seriesTitle": "   "}}),
        ]
    )
    assert rows[0].title == "none"
    assert rows[0].series == ""
    assert rows[0].titles_seen == 0


def test_app_that_changes_title_counts_distinct_titles() -> None:
    rows = summarize(
        [
            receiver_status(PLAYER_ONE, "Example Movies"),
            media_status(PLAYER_ONE, {"metadata": {"title": "Night Express"}}),
            media_status(PLAYER_ONE, {"metadata": {"title": "The Last Lighthouse"}}),
            media_status(PLAYER_ONE, {"metadata": {"title": "Night Express"}}),
        ]
    )
    assert rows[0].title == "Night Express"
    assert rows[0].titles_seen == len({"Night Express", "The Last Lighthouse"})


def test_media_status_without_media_changes_nothing() -> None:
    rows = summarize(
        [
            receiver_status(PLAYER_ONE, "Example Movies"),
            media_status(PLAYER_ONE, {"duration": 100.0, "metadata": {"title": "Night Express"}}),
            media_status(PLAYER_ONE, None),
            entry(
                Kind.MESSAGE,
                PLAYER_ONE,
                {"namespace": MEDIA, "payload": {"type": "MEDIA_STATUS", "status": []}},
            ),
        ]
    )
    assert rows[0].title == "Night Express"
    assert rows[0].duration == "yes"
    assert rows[0].titles_seen == 1


def test_title_found_in_extended_status() -> None:
    item = {
        "playerState": "LOADING",
        "extendedStatus": {"media": {"metadata": {"title": "Paper Foxes"}}},
    }
    rows = summarize(
        [
            receiver_status(PLAYER_ONE, "Example Movies"),
            entry(
                Kind.MESSAGE,
                PLAYER_ONE,
                {"namespace": MEDIA, "payload": {"type": "MEDIA_STATUS", "status": [item]}},
            ),
        ]
    )
    assert rows[0].title == "Paper Foxes"


def test_empty_media_falls_back_to_extended_status() -> None:
    item = {
        "playerState": "LOADING",
        "media": {},
        "extendedStatus": {"media": {"metadata": {"title": "Paper Foxes"}}},
    }
    rows = summarize(
        [
            receiver_status(PLAYER_ONE, "Example Movies"),
            entry(
                Kind.MESSAGE,
                PLAYER_ONE,
                {"namespace": MEDIA, "payload": {"type": "MEDIA_STATUS", "status": [item]}},
            ),
        ]
    )
    assert rows[0].title == "Paper Foxes"


def test_note_and_idle_app_rules() -> None:
    rows = summarize(
        [
            entry(Kind.NOTE, None, {"text": "Netflix from phone"}),
            receiver_status(PLAYER_ONE, "Backdrop", idle=True),
            media_status(PLAYER_ONE, {"metadata": {"title": "Wrong Title"}}),
            receiver_status(PLAYER_ONE, "Example Movies"),
        ]
    )
    assert rows == [
        SummaryRow(
            note="Netflix from phone",
            player=PLAYER_ONE,
            app="Example Movies",
            title="none",
            series="",
            duration="no",
            titles_seen=0,
        )
    ]


def test_empty_recording() -> None:
    assert summarize([]) == []
    assert format_summary([]) == "Note  Player  App  Title  Series  Duration  Titles seen"


def test_format_summary_aligns_columns() -> None:
    rows = [
        SummaryRow("one", "Living Room", "Example Movies", "Night Express", "", "yes", 1),
        SummaryRow(
            "(no note)",
            PLAYER_TWO,
            "Example Shows",
            "The Last Lighthouse",
            "Hollow Orbit S2 E4",
            "no",
            12,
        ),
    ]
    lines = format_summary(rows).splitlines()
    assert lines[0].split() == [
        "Note",
        "Player",
        "App",
        "Title",
        "Series",
        "Duration",
        "Titles",
        "seen",
    ]
    assert all("  " in line for line in lines)
    assert len({len(line) for line in lines}) == 1
