"""Tests for recording one player's raw messages."""

import logging
from datetime import UTC
from types import SimpleNamespace
from typing import Any, cast
from uuid import UUID

import pytest
from pychromecast import Chromecast
from pychromecast.controllers import BaseController
from pychromecast.generated.cast_channel_pb2 import CastMessage
from pychromecast.socket_client import ConnectionStatus

from onesheet.cast_messages import MEDIA_NAMESPACE, RECEIVER_NAMESPACE
from onesheet.probe.listener import RawMessageHandler, listen_to_player
from onesheet.probe.recording import Entry, Kind

PLAYER_ONE = "00000000-0000-0000-0000-000000000001"


class FakeChromecast:
    def __init__(self) -> None:
        self.uuid = UUID(PLAYER_ONE)
        self.name: str | None = "Living Room"
        self.model_name = "Made Up"
        self.cast_type = "cast"
        self.cast_info = SimpleNamespace(manufacturer="Invented")
        self.handlers: list[BaseController] = []
        self.connection_listeners: list[Any] = []

    def register_handler(self, handler: BaseController) -> None:
        self.handlers.append(handler)

    def register_connection_listener(self, listener: Any) -> None:
        self.connection_listeners.append(listener)


def test_message_is_recorded_unchanged_and_not_handled() -> None:
    entries: list[Entry] = []
    handler = RawMessageHandler(RECEIVER_NAMESPACE, PLAYER_ONE, entries.append)
    payload = {
        "type": "RECEIVER_STATUS",
        "requestId": 4,
        "status": {"applications": [{"displayName": "Example Movies", "isIdleScreen": False}]},
    }
    message = CastMessage(namespace=RECEIVER_NAMESPACE, payload_utf8="{}")

    assert handler.receive_message(message, payload) is False
    assert len(entries) == 1
    entry = entries[0]
    assert entry.kind is Kind.MESSAGE
    assert entry.player == PLAYER_ONE
    assert entry.time.tzinfo is not None
    assert entry.data == {"namespace": RECEIVER_NAMESPACE, "payload": payload}
    assert entry.data["payload"] is payload


def test_listen_to_player_records_details_and_registers_handlers() -> None:
    entries: list[Entry] = []
    chromecast = FakeChromecast()

    listen_to_player(cast(Chromecast, chromecast), entries.append)

    assert entries[0].kind is Kind.PLAYER
    assert entries[0].player == PLAYER_ONE
    assert entries[0].time.utcoffset() is not None
    assert entries[0].data == {
        "name": "Living Room",
        "model": "Made Up",
        "manufacturer": "Invented",
        "cast_type": "cast",
    }
    assert [handler.namespace for handler in chromecast.handlers] == [
        RECEIVER_NAMESPACE,
        MEDIA_NAMESPACE,
    ]
    assert all(isinstance(handler, RawMessageHandler) for handler in chromecast.handlers)
    assert len(chromecast.connection_listeners) == 1


def test_connection_change_is_recorded() -> None:
    entries: list[Entry] = []
    chromecast = FakeChromecast()
    listen_to_player(cast(Chromecast, chromecast), entries.append)
    status = ConnectionStatus(status="CONNECTED", address=None, service=None)

    chromecast.connection_listeners[0].new_connection_status(status)

    assert entries[-1].kind is Kind.CONNECTION
    assert entries[-1].player == PLAYER_ONE
    assert entries[-1].data == {"status": "CONNECTED"}


def test_failed_write_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    def fail(_entry: Entry) -> None:
        raise OSError("disk full")

    handler = RawMessageHandler(MEDIA_NAMESPACE, PLAYER_ONE, fail)
    message = CastMessage(namespace=MEDIA_NAMESPACE, payload_utf8="{}")

    with caplog.at_level(logging.ERROR):
        assert handler.receive_message(message, {"type": "MEDIA_STATUS"}) is False
    assert "Could not record probe entry" in caplog.text
    assert "disk full" in caplog.text


def test_missing_optional_details_become_empty_text() -> None:
    entries: list[Entry] = []
    chromecast = FakeChromecast()
    chromecast.name = None
    chromecast.cast_info = SimpleNamespace(manufacturer=None)

    listen_to_player(cast(Chromecast, chromecast), entries.append)

    assert entries[0].data["name"] == ""
    assert entries[0].data["manufacturer"] == ""
    assert entries[0].time.tzinfo is UTC
