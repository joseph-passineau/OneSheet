"""Tests for stopping discovery while a connection is in progress."""

import threading
from uuid import UUID

import pytest

from onesheet.probe.discovery import PlayerRecorder
from onesheet.probe.recording import Kind
from probe.test_discovery import PLAYER_ONE, FakePlayer, Fakes, make_recorder


def test_stopping_before_listening_does_not_record_player(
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
    for _ in range(100):
        if player.disconnected:
            break
        threading.Event().wait(0.01)

    assert player.disconnected
    assert not player_entry.is_set()
    assert [entry for entry in entries if entry.kind is Kind.PLAYER] == []
