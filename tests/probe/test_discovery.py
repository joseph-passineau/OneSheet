"""Tests for discovering players and recording them."""

import threading
from collections.abc import Callable
from types import SimpleNamespace
from typing import cast
from uuid import UUID

import pytest
from pychromecast import Chromecast
from pychromecast.controllers import BaseController
from pychromecast.discovery import AbstractCastListener
from pychromecast.error import ChromecastConnectionError, RequestTimeout
from pychromecast.models import CastInfo
from zeroconf import Zeroconf

from onesheet.probe import discovery
from onesheet.probe.discovery import UPDATE_INTERVAL_SECONDS, PlayerRecorder
from onesheet.probe.recording import Entry, Kind

PLAYER_ONE = "00000000-0000-0000-0000-000000000001"
PLAYER_TWO = "00000000-0000-0000-0000-000000000002"
DEFAULT_UPDATE_INTERVAL = 30.0
EXPECTED_DISCONNECT_TIMEOUT = 5.0


class FakeMediaController:
    def __init__(self, active: bool) -> None:
        self.is_active = active
        self.update_calls = 0
        self.updated = threading.Event()

    def update_status(self) -> None:
        self.update_calls += 1
        self.updated.set()


class FakePlayer:
    def __init__(self, player_id: str, active: bool = False) -> None:
        self.uuid = UUID(player_id)
        self.name = "Living Room"
        self.model_name = "Made Up"
        self.cast_type = "cast"
        self.cast_info = cast(CastInfo, SimpleNamespace(manufacturer="Invented"))
        self.handlers: list[BaseController] = []
        self.connection_listeners: list[object] = []
        self.started_event = threading.Event()
        self.disconnected = False
        self.disconnect_calls = 0
        self.disconnect_timeout: float | None = None
        self.wait_error: BaseException | None = None
        self.media_controller = FakeMediaController(active)

    def register_handler(self, handler: BaseController) -> None:
        self.handlers.append(handler)

    def register_connection_listener(self, listener: object) -> None:
        self.connection_listeners.append(listener)

    def start(self) -> None:
        self.started_event.set()

    def wait(self, timeout: float | None = None) -> None:
        if self.wait_error is not None:
            raise self.wait_error

    def disconnect(self, timeout: float | None = None) -> None:
        self.disconnect_calls += 1
        if not self.started_event.is_set():
            raise RuntimeError("cannot join thread before it is started")
        self.disconnected = True
        self.disconnect_timeout = timeout


class FakeBrowser:
    def __init__(
        self,
        listener: AbstractCastListener,
        zeroconf_instance: object,
        known_hosts: list[str] | None = None,
    ) -> None:
        self.listener = listener
        self.zeroconf_instance = zeroconf_instance
        self.known_hosts = known_hosts
        self.devices: dict[UUID, CastInfo] = {}
        self.started = False
        self.stopped = False

    def start_discovery(self) -> None:
        self.started = True

    def stop_discovery(self) -> None:
        self.stopped = True


class FakeZeroconf:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class Fakes:
    def __init__(self) -> None:
        self.zconf = FakeZeroconf()
        self.browser: FakeBrowser | None = None
        self.players: dict[UUID, FakePlayer] = {}
        self.factory_calls: list[UUID] = []
        self.factory_block: threading.Event | None = None
        self.factory_entered = threading.Event()

    def zconf_factory(self) -> FakeZeroconf:
        return self.zconf

    def browser_factory(
        self,
        listener: AbstractCastListener,
        zeroconf_instance: object,
        known_hosts: list[str] | None = None,
    ) -> FakeBrowser:
        self.browser = FakeBrowser(listener, zeroconf_instance, known_hosts)
        return self.browser

    def chromecast_factory(self, cast_info: CastInfo, _zconf: Zeroconf) -> Chromecast:
        self.factory_entered.set()
        if self.factory_block is not None:
            self.factory_block.wait(1)
        self.factory_calls.append(cast_info.uuid)
        return cast(Chromecast, self.players[cast_info.uuid])

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(discovery, "Zeroconf", self.zconf_factory)
        monkeypatch.setattr(discovery, "CastBrowser", self.browser_factory)
        monkeypatch.setattr(discovery, "get_chromecast_from_cast_info", self.chromecast_factory)

    def announce(self, player_id: str) -> FakePlayer:
        uuid = UUID(player_id)
        player = self.players.setdefault(uuid, FakePlayer(player_id))
        assert self.browser is not None
        self.browser.devices[uuid] = CastInfo(
            services=set(),
            uuid=uuid,
            model_name="Made Up",
            friendly_name="Living Room",
            host="192.0.2.10",
            port=8009,
            cast_type="cast",
            manufacturer="Invented",
        )
        self.browser.listener.add_cast(uuid, "made-up-service")
        return player


def make_recorder() -> tuple[list[Entry], threading.Event, Callable[[Entry], None]]:
    entries: list[Entry] = []
    player_entry = threading.Event()

    def record(entry: Entry) -> None:
        entries.append(entry)
        if entry.kind is Kind.PLAYER:
            player_entry.set()

    return entries, player_entry, record


def wait_for_error(entries: list[Entry]) -> None:
    for _ in range(100):
        if any(entry.kind is Kind.ERROR for entry in entries):
            return
        threading.Event().wait(0.01)
    raise AssertionError("no error entry was recorded")


def test_new_player_is_recorded_and_handlers_are_registered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fakes = Fakes()
    fakes.players[UUID(PLAYER_ONE)] = FakePlayer(PLAYER_ONE)
    fakes.factory_block = threading.Event()
    fakes.install(monkeypatch)
    entries, player_entry, record = make_recorder()

    with PlayerRecorder(record, addresses=["192.0.2.10"]):
        player = fakes.announce(PLAYER_ONE)
        assert fakes.factory_entered.wait(1)
        assert not player_entry.is_set()
        fakes.factory_block.set()
        assert player.started_event.wait(1)
        assert player_entry.wait(1)

    assert fakes.browser is not None
    assert fakes.browser.started
    assert fakes.browser.known_hosts == ["192.0.2.10"]
    assert [entry.kind for entry in entries] == [Kind.PLAYER]
    assert entries[0].player == PLAYER_ONE
    assert [handler.namespace for handler in player.handlers] == [
        "urn:x-cast:com.google.cast.receiver",
        "urn:x-cast:com.google.cast.media",
    ]
    assert len(player.connection_listeners) == 1


def test_same_player_announced_twice_is_listened_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fakes = Fakes()
    fakes.players[UUID(PLAYER_ONE)] = FakePlayer(PLAYER_ONE)
    fakes.install(monkeypatch)
    entries, player_entry, record = make_recorder()

    with PlayerRecorder(record):
        player = fakes.announce(PLAYER_ONE)
        assert player.started_event.wait(1)
        fakes.announce(PLAYER_ONE)
        assert player_entry.wait(1)

    assert fakes.factory_calls == [UUID(PLAYER_ONE)]
    assert [entry.kind for entry in entries] == [Kind.PLAYER]


def test_slow_player_stays_connected_and_does_not_block_others(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fakes = Fakes()
    failing = FakePlayer(PLAYER_TWO)
    failing.wait_error = RequestTimeout("wait", 10.0)
    fakes.players[UUID(PLAYER_TWO)] = failing
    fakes.players[UUID(PLAYER_ONE)] = FakePlayer(PLAYER_ONE)
    fakes.install(monkeypatch)
    entries, _, record = make_recorder()

    with PlayerRecorder(record):
        fakes.announce(PLAYER_TWO)
        good_player = fakes.announce(PLAYER_ONE)
        assert good_player.started_event.wait(1)
        wait_for_error(entries)
        assert not failing.disconnected

    errors = [entry for entry in entries if entry.kind is Kind.ERROR]
    assert len(errors) == 1
    assert errors[0].player == PLAYER_TWO
    assert "timed out" in errors[0].data["text"]
    assert failing.disconnected
    assert failing.disconnect_timeout == discovery.DISCONNECT_TIMEOUT_SECONDS
    assert discovery.DISCONNECT_TIMEOUT_SECONDS == EXPECTED_DISCONNECT_TIMEOUT
    assert any(entry.kind is Kind.PLAYER and entry.player == PLAYER_ONE for entry in entries)


def test_idle_player_is_not_asked_and_active_player_is_asked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(discovery, "UPDATE_INTERVAL_SECONDS", 0.01)
    fakes = Fakes()
    fakes.players[UUID(PLAYER_TWO)] = FakePlayer(PLAYER_TWO, active=False)
    fakes.players[UUID(PLAYER_ONE)] = FakePlayer(PLAYER_ONE, active=True)
    fakes.install(monkeypatch)
    _, player_entry, record = make_recorder()

    with PlayerRecorder(record):
        idle = fakes.announce(PLAYER_TWO)
        active = fakes.announce(PLAYER_ONE)
        assert active.started_event.wait(1)
        assert active.media_controller.updated.wait(1)
        assert player_entry.wait(1)
        threading.Event().wait(0.05)

    assert active.media_controller.update_calls >= 1
    assert idle.media_controller.update_calls == 0
    assert UPDATE_INTERVAL_SECONDS == DEFAULT_UPDATE_INTERVAL


def test_leaving_context_stops_everything_even_after_an_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fakes = Fakes()
    failing = FakePlayer(PLAYER_TWO)
    failing.wait_error = ChromecastConnectionError("failed")
    fakes.players[UUID(PLAYER_TWO)] = failing
    good = FakePlayer(PLAYER_ONE)
    fakes.players[UUID(PLAYER_ONE)] = good
    fakes.install(monkeypatch)
    entries, _, record = make_recorder()

    with PlayerRecorder(record):
        fakes.announce(PLAYER_TWO)
        fakes.announce(PLAYER_ONE)
        assert good.started_event.wait(1)
        wait_for_error(entries)

    assert fakes.browser is not None
    assert fakes.browser.stopped
    assert fakes.zconf.closed
    assert good.disconnected
    assert failing.disconnected
