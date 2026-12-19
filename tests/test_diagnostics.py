"""Tests for the in-memory player diagnostics shown on the page."""

from __future__ import annotations

from datetime import datetime, timedelta

from engine_helpers import PLAYER, PLAYER_TWO, T0, media_entry, player_entry, receiver_entry

from onesheet.cast.entries import Entry, Kind
from onesheet.cast.messages import MEDIA_NAMESPACE, RECEIVER_NAMESPACE
from onesheet.diagnostics import MAX_MESSAGE_BYTES, Diagnostics
from onesheet.engine import Engine

MADE_UP_TITLE = "The Last Lighthouse"
OLDER_SECONDS = 40


def _receiver(at: datetime, app_name: str, player: str = PLAYER) -> Entry:
    payload = {
        "type": "RECEIVER_STATUS",
        "status": {
            "applications": [
                {"appId": "app-movies", "displayName": app_name, "isIdleScreen": False}
            ]
        },
    }
    return Entry(
        time=at,
        kind=Kind.MESSAGE,
        player=player,
        data={"namespace": RECEIVER_NAMESPACE, "payload": payload},
    )


def _media_without_title(at: datetime, player: str = PLAYER) -> Entry:
    payload = {
        "type": "MEDIA_STATUS",
        "status": [{"playerState": "PLAYING", "media": {"metadata": {}}}],
    }
    return Entry(
        time=at,
        kind=Kind.MESSAGE,
        player=player,
        data={"namespace": MEDIA_NAMESPACE, "payload": payload},
    )


def _media_with_title(at: datetime, title: str, player: str = PLAYER) -> Entry:
    payload = {
        "type": "MEDIA_STATUS",
        "status": [
            {
                "playerState": "PLAYING",
                "media": {"metadata": {"title": title, "metadataType": 1}},
            }
        ],
    }
    return Entry(
        time=at,
        kind=Kind.MESSAGE,
        player=player,
        data={"namespace": MEDIA_NAMESPACE, "payload": payload},
    )


def test_diagnostics_words_each_player_with_its_last_message_of_each_type() -> None:
    diagnostics = Diagnostics()
    diagnostics.handle(player_entry(T0, "Living room TV"))
    diagnostics.handle(_receiver(T0, "Netflix"))
    diagnostics.handle(_media_without_title(T0))
    later = T0 + timedelta(seconds=12)
    diagnostics.handle(_media_with_title(later, MADE_UP_TITLE))
    views = diagnostics.views(later)
    assert len(views) == 1
    view = views[0]
    assert view.name == "Living room TV"
    assert view.app == "Netflix"
    assert view.seconds_since_message == 0
    assert view.title_reported is True
    assert [message_type for message_type, _text in view.messages] == [
        "MEDIA_STATUS",
        "RECEIVER_STATUS",
    ]
    assert MADE_UP_TITLE in dict(view.messages)["MEDIA_STATUS"]
    assert "Netflix" in dict(view.messages)["RECEIVER_STATUS"]

    no_title = diagnostics.views(later + timedelta(seconds=OLDER_SECONDS))
    assert no_title[0].seconds_since_message == OLDER_SECONDS
    diagnostics.handle(_media_without_title(later + timedelta(seconds=OLDER_SECONDS)))
    assert diagnostics.views(later + timedelta(seconds=OLDER_SECONDS))[0].title_reported is False


def test_a_player_without_messages_has_no_age_and_is_sorted_by_name() -> None:
    diagnostics = Diagnostics()
    diagnostics.handle(player_entry(T0, "Zed TV", PLAYER))
    diagnostics.handle(player_entry(T0, "Alpha TV", PLAYER_TWO))
    views = diagnostics.views(T0 + timedelta(seconds=10))
    assert [view.name for view in views] == ["Alpha TV", "Zed TV"]
    assert all(view.seconds_since_message is None for view in views)
    assert all(view.app is None for view in views)
    assert all(view.title_reported is False for view in views)
    assert all(view.messages == () for view in views)


def test_a_huge_message_is_kept_in_memory_at_most_one_hundred_kilobytes() -> None:
    diagnostics = Diagnostics()
    diagnostics.handle(player_entry(T0, "Living room TV"))
    huge = "x" * (MAX_MESSAGE_BYTES * 3)
    entry = Entry(
        time=T0,
        kind=Kind.MESSAGE,
        player=PLAYER,
        data={"namespace": MEDIA_NAMESPACE, "payload": {"type": "MEDIA_STATUS", "status": huge}},
    )
    diagnostics.handle(entry)
    view = diagnostics.views(T0)[0]
    assert len(view.messages) == 1
    assert len(view.messages[0][1].encode("utf-8")) <= MAX_MESSAGE_BYTES
    assert len(view.messages[0][1].encode("utf-8")) <= 100 * 1024


def test_the_engine_keeps_diagnostics_for_an_ignored_speaker() -> None:
    engine = Engine()
    speaker = "00000000-0000-0000-0000-000000000003"
    entry = Entry(
        time=T0,
        kind=Kind.PLAYER,
        player=speaker,
        data={"name": "Kitchen speaker", "cast_type": "audio"},
    )
    engine.handle(entry)
    engine.handle(_media_without_title(T0, speaker))
    views = engine.diagnostics.views(T0)
    assert [view.name for view in views] == ["Kitchen speaker"]
    assert views[0].messages
    assert media_entry(T0).kind is Kind.MESSAGE
    assert receiver_entry(T0).kind is Kind.MESSAGE
