"""Tests for stopping discovery while a connection is in progress."""

import threading
from collections.abc import Callable
from uuid import UUID

import pytest
from pychromecast import Chromecast

from onesheet.probe import discovery
from onesheet.probe.discovery import PlayerRecorder
from onesheet.probe.listener import listen_to_player
from onesheet.probe.recording import Entry, Kind
from probe.test_discovery import PLAYER_ONE, FakePlayer, Fakes, make_recorder


def wait_for_connect_threads() -> None:
    for _ in range(100):
        active = any(
            thread.name.startswith("onesheet-probe-connect-") and thread.is_alive()
            for thread in threading.enumerate()
        )
        if not active:
            return
        threading.Event().wait(0.01)
    raise AssertionError("connection thread did not finish")


def test_stopping_before_player_is_created_skips_unstarted_player(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fakes = Fakes()
    player = FakePlayer(PLAYER_ONE)
    fakes.players[UUID(PLAYER_ONE)] = player
    fakes.factory_block = threading.Event()
    fakes.install(monkeypatch)
    entries, player_entry, record = make_recorder()

    with PlayerRecorder(record):
        fakes.announce(PLAYER_ONE)
        assert fakes.factory_entered.wait(1)

    fakes.factory_block.set()
    wait_for_connect_threads()

    assert not player.started_event.is_set()
    assert player.disconnect_calls == 0
    assert not player.disconnected
    assert not player_entry.is_set()
    assert [entry for entry in entries if entry.kind is Kind.PLAYER] == []


def test_stopping_just_before_start_skips_unstarted_player(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fakes = Fakes()
    player = FakePlayer(PLAYER_ONE)
    fakes.players[UUID(PLAYER_ONE)] = player
    fakes.install(monkeypatch)
    entries, player_entry, record = make_recorder()
    listening = threading.Event()
    release = threading.Event()

    def blocking_listen(chromecast: Chromecast, record_fn: Callable[[Entry], None]) -> None:
        listen_to_player(chromecast, record_fn)
        listening.set()
        assert release.wait(1)

    monkeypatch.setattr(discovery, "listen_to_player", blocking_listen)
    with PlayerRecorder(record):
        fakes.announce(PLAYER_ONE)
        assert listening.wait(1)

    release.set()
    wait_for_connect_threads()

    assert player_entry.is_set()
    assert not player.started_event.is_set()
    assert player.disconnect_calls == 0
    assert not player.disconnected
    assert [entry.kind for entry in entries] == [Kind.PLAYER]


def test_listen_failure_does_not_disconnect_unstarted_player(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fakes = Fakes()
    player = FakePlayer(PLAYER_ONE)
    fakes.players[UUID(PLAYER_ONE)] = player
    fakes.install(monkeypatch)
    entries, _, record = make_recorder()

    def failing_listen(_chromecast: Chromecast, _record: Callable[[Entry], None]) -> None:
        raise OSError("listen failed")

    monkeypatch.setattr(discovery, "listen_to_player", failing_listen)
    with PlayerRecorder(record):
        fakes.announce(PLAYER_ONE)
        wait_for_connect_threads()

    assert not player.started_event.is_set()
    assert player.disconnect_calls == 0
    assert [entry.kind for entry in entries] == [Kind.ERROR]
    assert entries[0].data == {"text": "listen failed"}
