"""Record the raw messages and connection changes of one player."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from pychromecast import Chromecast
from pychromecast.controllers import BaseController
from pychromecast.generated.cast_channel_pb2 import CastMessage
from pychromecast.socket_client import ConnectionStatus, ConnectionStatusListener

from onesheet.probe.recording import Entry, Kind

RECEIVER_NAMESPACE = "urn:x-cast:com.google.cast.receiver"
MEDIA_NAMESPACE = "urn:x-cast:com.google.cast.media"
LISTENED_NAMESPACES = (RECEIVER_NAMESPACE, MEDIA_NAMESPACE)

_LOGGER = logging.getLogger(__name__)

Record = Callable[[Entry], None]


def record_safely(record: Record, entry: Entry) -> None:
    """Call record, logging an OSError instead of hiding it in a handler."""
    try:
        record(entry)
    except OSError as error:
        _LOGGER.error("Could not record probe entry: %s", error)


def _now() -> datetime:
    return datetime.now(UTC)


def _text(value: str | None) -> str:
    return "" if value is None else value


class RawMessageHandler(BaseController):
    """Record every message received on one namespace."""

    def __init__(self, namespace: str, player: str, record: Record) -> None:
        super().__init__(namespace)
        self._player = player
        self._record = record

    def receive_message(self, message: CastMessage, data: dict[str, Any]) -> bool:
        """Record the message payload and let the library handle it."""
        entry = Entry(
            time=_now(),
            kind=Kind.MESSAGE,
            player=self._player,
            data={"namespace": self.namespace, "payload": data},
        )
        record_safely(self._record, entry)
        return False


class _ConnectionRecorder(ConnectionStatusListener):
    def __init__(self, player: str, record: Record) -> None:
        self._player = player
        self._record = record

    def new_connection_status(self, status: ConnectionStatus) -> None:
        entry = Entry(
            time=_now(),
            kind=Kind.CONNECTION,
            player=self._player,
            data={"status": status.status},
        )
        record_safely(self._record, entry)


def listen_to_player(chromecast: Chromecast, record: Record) -> None:
    """Record one player's details, messages and connection changes."""
    player = str(chromecast.uuid)
    player_entry = Entry(
        time=_now(),
        kind=Kind.PLAYER,
        player=player,
        data={
            "name": _text(chromecast.name),
            "model": _text(chromecast.model_name),
            "manufacturer": _text(chromecast.cast_info.manufacturer),
            "cast_type": chromecast.cast_type,
        },
    )
    record_safely(record, player_entry)
    for namespace in LISTENED_NAMESPACES:
        chromecast.register_handler(RawMessageHandler(namespace, player, record))
    chromecast.register_connection_listener(_ConnectionRecorder(player, record))
