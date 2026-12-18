"""Tests for the recording sanitizer."""

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from onesheet.cast.entries import Entry, Kind
from onesheet.probe.recording import RecordingWriter
from onesheet.probe.sanitizer import sanitize

PLAYER_ONE = "00000000-0000-0000-0000-000000000009"
PLAYER_TWO = "00000000-0000-0000-0000-000000000007"
RECEIVER = "urn:x-cast:com.google.cast.receiver"


def entry(
    kind: Kind,
    data: dict[str, object],
    player: str | None = None,
    offset: int = 0,
) -> Entry:
    return Entry(
        time=datetime(2026, 12, 20, 20, 0, tzinfo=UTC) + timedelta(seconds=offset),
        kind=kind,
        player=player,
        data=data,
    )


def message(payload: dict[str, Any], namespace: str = RECEIVER, offset: int = 0) -> Entry:
    return entry(
        Kind.MESSAGE,
        {"namespace": namespace, "payload": payload},
        player=PLAYER_ONE,
        offset=offset,
    )


def test_allowed_payload_keys_are_kept() -> None:
    payload: dict[str, object] = {
        "type": "MEDIA_STATUS",
        "requestId": 42,
        "playerState": "PLAYING",
        "currentTime": 12.5,
        "duration": 100.0,
        "season": 2,
        "episode": 4,
        "displayName": "Example Movies",
        "isIdleScreen": False,
    }
    [result] = sanitize([message(payload)])
    assert result.data["payload"] == payload


def test_unexpected_payload_values_are_replaced_consistently() -> None:
    payload = {
        "metadata": {"title": "The Last Lighthouse", "subtitle": "The Last Lighthouse"},
        "customNumber": 7,
        "customBoolean": True,
        "customNull": None,
        "list": ["Night Express", 3],
    }
    [result] = sanitize([message(payload)])
    assert result.data["payload"] == {
        "metadata": {"title": "text-1", "subtitle": "text-1"},
        "customNumber": 0,
        "customBoolean": True,
        "customNull": None,
        "list": ["text-2", 0],
    }


def test_allowed_key_does_not_protect_nested_values() -> None:
    payload = {"type": {"secret": "Paper Foxes", "episode": 5}}
    [result] = sanitize([message(payload)])
    assert result.data["payload"] == {"type": {"secret": "text-1", "episode": 5}}


def test_custom_data_is_removed_completely() -> None:
    payload = {
        "metadata": {
            "title": "Night Express",
            "customData": {"privateKey": "private value"},
            "nested": [{"customData": {"hidden": "value"}, "keep": "shown"}],
        }
    }
    [result] = sanitize([message(payload)])
    assert result.data["payload"] == {
        "metadata": {"title": "text-1", "nested": [{"keep": "text-2"}]}
    }


def test_namespace_is_kept_only_for_cast_namespaces() -> None:
    entries = [
        message({}, namespace=RECEIVER),
        message({}, namespace="urn:x-cast:com.example.private"),
        message({}, namespace="urn:x-cast:com.example.private"),
    ]
    result = sanitize(entries)
    assert [item.data["namespace"] for item in result] == [
        RECEIVER,
        "text-1",
        "text-1",
    ]


def test_players_are_numbered_and_only_private_fields_replaced() -> None:
    entries = [
        entry(
            Kind.PLAYER,
            {
                "name": "Living Room",
                "model": "Made Up",
                "manufacturer": "Invented",
                "cast_type": "cast",
            },
            player=PLAYER_TWO,
        ),
        entry(Kind.NOTE, {"text": "Living Room"}, player=PLAYER_ONE),
        entry(
            Kind.PLAYER,
            {
                "name": "Kitchen",
                "model": "Made Up",
                "manufacturer": "Invented",
                "cast_type": "cast",
            },
            player=PLAYER_ONE,
        ),
        entry(Kind.NOTE, {"text": "Living Room"}, player=PLAYER_TWO),
        entry(Kind.ERROR, {"text": "Could not connect"}, player=None),
        entry(Kind.START, {"version": "0.1", "python": "3.12", "system": "Linux"}),
        entry(Kind.CONNECTION, {"status": "CONNECTED"}, player=PLAYER_ONE),
    ]
    result = sanitize(entries)
    assert result[0].player == "00000000-0000-0000-0000-000000000001"
    assert result[2].player == "00000000-0000-0000-0000-000000000002"
    assert result[0].data == {
        "name": "text-1",
        "model": "Made Up",
        "manufacturer": "Invented",
        "cast_type": "cast",
    }
    assert result[1].data == {"text": "text-1"}
    assert result[3].data == {"text": "text-1"}
    assert result[4].data == {"text": "text-3"}
    assert result[5].data == {"version": "text-4", "python": "text-5", "system": "text-6"}
    assert result[6].data == {"status": "text-7"}
    assert result[4].player is None


def test_times_are_shifted_to_2000_keeping_gaps() -> None:
    start = datetime(2026, 12, 20, 20, 15, 3, 120000, tzinfo=timezone(timedelta(hours=-5)))
    entries = [
        Entry(time=start, kind=Kind.NOTE, player=None, data={"text": "first"}),
        Entry(
            time=start + timedelta(seconds=7, microseconds=5),
            kind=Kind.NOTE,
            player=None,
            data={"text": "second"},
        ),
    ]
    result = sanitize(entries)
    assert result[0].time == datetime(2000, 1, 1, tzinfo=UTC)
    assert result[1].time - result[0].time == entries[1].time - entries[0].time


def test_complete_recording_hides_every_private_string(tmp_path: Path) -> None:
    private_values = [
        "Living Room",
        "The Last Lighthouse",
        "secret subtitle",
        "custom-key",
        "custom-value",
        "urn:x-cast:com.example.private",
        "Netflix from phone",
        "Could not connect",
        "Private Laptop",
        "secret system",
        "secret app",
    ]
    entries = [
        entry(
            Kind.START,
            {"version": "0.1", "python": "3.12", "system": "secret system"},
            offset=0,
        ),
        entry(
            Kind.PLAYER,
            {
                "name": "Living Room",
                "model": "Made Up",
                "manufacturer": "Invented",
                "cast_type": "cast",
            },
            player=PLAYER_ONE,
            offset=1,
        ),
        entry(Kind.CONNECTION, {"status": "CONNECTED"}, player=PLAYER_ONE, offset=2),
        entry(Kind.NOTE, {"text": "Netflix from phone"}, offset=3),
        message(
            {
                "type": "RECEIVER_STATUS",
                "status": {
                    "applications": [
                        {"displayName": "Example Movies", "appId": "app-1", "isIdleScreen": False}
                    ]
                },
            },
            offset=4,
        ),
        message(
            {
                "type": "MEDIA_STATUS",
                "status": [
                    {
                        "playerState": "PLAYING",
                        "media": {
                            "duration": 100.0,
                            "metadata": {
                                "title": "The Last Lighthouse",
                                "subtitle": "secret subtitle",
                                "customData": {"custom-key": "custom-value", "secret app": 1},
                            },
                        },
                    }
                ],
            },
            offset=5,
        ),
        message(
            {"type": "MEDIA_STATUS", "status": [{"media": {"metadata": {"title": "Paper Foxes"}}}]},
            namespace="urn:x-cast:com.example.private",
            offset=6,
        ),
        entry(Kind.ERROR, {"text": "Could not connect"}, player=PLAYER_TWO, offset=7),
        entry(Kind.NOTE, {"text": "Private Laptop"}, offset=8),
    ]
    result = sanitize(entries)
    path = tmp_path / "sanitized.jsonl"
    with RecordingWriter(path) as writer:
        for item in result:
            writer.write(item)
    output = path.read_text(encoding="utf-8")
    for value in private_values:
        assert value not in output
    assert result[0].time == datetime(2000, 1, 1, tzinfo=UTC)
    assert len(result) == len(entries)


def test_empty_recording_stays_empty() -> None:
    assert sanitize([]) == []
