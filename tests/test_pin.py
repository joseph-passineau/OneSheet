"""Tests for hashing the PIN and keeping its sessions in memory."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from onesheet.database import open_database
from onesheet.pin import (
    PinOpenStatus,
    PinService,
    hash_pin,
    is_valid_pin,
    verify_pin,
)
from onesheet.settings import PinSettings, SettingsStore

START = datetime(2026, 12, 20, 19, 30, tzinfo=UTC)
MADE_UP_PIN = "7391"
OTHER_PIN = "482605"
SESSION_BYTES = 32


def _service(tmp_path: Path) -> tuple[PinService, SettingsStore, sqlite3.Connection]:
    connection = open_database(tmp_path / "onesheet.db")
    store = SettingsStore(connection)
    clock = [START]
    service = PinService(store, lambda: clock[0])
    return service, store, connection


@pytest.mark.parametrize("pin", ["1234", "7391", "482605"])
def test_valid_pins_are_four_to_six_digits(pin: str) -> None:
    assert is_valid_pin(pin) is True


@pytest.mark.parametrize("pin", ["", "123", "1234567", "12a4", "12 4", "١٢٣٤", 1234, None])
def test_other_pins_are_refused(pin: object) -> None:
    assert is_valid_pin(pin) is False


def test_a_pin_is_saved_only_as_a_salted_scrypt_hash(tmp_path: Path) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    store = SettingsStore(connection)
    try:
        saved = hash_pin(MADE_UP_PIN)
        other = hash_pin(MADE_UP_PIN)
        assert saved.salt != other.salt
        assert saved.hash != other.hash
        assert MADE_UP_PIN not in saved.model_dump_json()
        assert verify_pin(MADE_UP_PIN, saved) is True
        assert verify_pin("0000", saved) is False
        store.save_pin(saved)
        row = connection.execute("SELECT value FROM settings WHERE page = 'pin'").fetchone()
        assert MADE_UP_PIN not in row[0]
        assert store.load_pin() == saved
        store.remove_pin()
        assert store.load_pin() is None
    finally:
        connection.close()


def test_a_damaged_pin_page_reads_as_no_pin_without_showing_the_hash(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        saved = hash_pin(MADE_UP_PIN)
        connection.execute(
            "INSERT INTO settings (page, value) VALUES ('pin', ?)",
            ('{"salt": 1, "hash": "' + saved.hash + '"}',),
        )
        assert SettingsStore(connection).load_pin() is None
        assert saved.hash not in caplog.text
    finally:
        connection.close()


def test_a_session_token_holds_thirty_two_random_bytes(tmp_path: Path) -> None:
    service, _store, connection = _service(tmp_path)
    try:
        service.set_pin(MADE_UP_PIN, None, START)
        first = service.open(MADE_UP_PIN, START)
        second = service.open(MADE_UP_PIN, START)
        assert first.status is PinOpenStatus.OPENED
        assert second.status is PinOpenStatus.OPENED
        assert first.token is not None and second.token is not None
        assert first.token != second.token
        assert len(bytes.fromhex(first.token)) == SESSION_BYTES
        assert len(bytes.fromhex(second.token)) == SESSION_BYTES
        assert service.is_open(first.token, START) is True
    finally:
        connection.close()


def test_a_session_lasts_thirty_minutes_to_the_second_after_the_last_page(
    tmp_path: Path,
) -> None:
    service, _store, connection = _service(tmp_path)
    try:
        service.set_pin(MADE_UP_PIN, None, START)
        result = service.open(MADE_UP_PIN, START)
        token = result.token
        assert service.is_open(token, START + timedelta(minutes=20)) is True
        assert service.is_open(token, START + timedelta(minutes=49, seconds=59)) is True
        assert service.is_open(token, START + timedelta(minutes=79, seconds=59)) is False
    finally:
        connection.close()


def test_a_session_expires_at_thirty_minutes_exactly(tmp_path: Path) -> None:
    service, _store, connection = _service(tmp_path)
    try:
        service.set_pin(MADE_UP_PIN, None, START)
        token = service.open(MADE_UP_PIN, START).token
        assert service.is_open(token, START + timedelta(minutes=30)) is False
    finally:
        connection.close()


def test_a_clock_jump_closes_an_open_session(tmp_path: Path) -> None:
    service, _store, connection = _service(tmp_path)
    try:
        service.set_pin(MADE_UP_PIN, None, START)
        token = service.open(MADE_UP_PIN, START).token
        assert service.is_open(token, START - timedelta(hours=1)) is False
        token = service.open(MADE_UP_PIN, START).token
        assert service.is_open(token, START + timedelta(hours=2)) is False
    finally:
        connection.close()


def test_the_fifth_wrong_try_blocks_every_try_for_one_minute(tmp_path: Path) -> None:
    service, _store, connection = _service(tmp_path)
    try:
        service.set_pin(MADE_UP_PIN, None, START)
        for _ in range(4):
            assert service.open("0000", START).status is PinOpenStatus.WRONG
        fifth = service.open("0000", START)
        assert fifth.status is PinOpenStatus.TOO_MANY
        assert service.open(MADE_UP_PIN, START).status is PinOpenStatus.TOO_MANY
        assert (
            service.open(MADE_UP_PIN, START + timedelta(seconds=59)).status
            is PinOpenStatus.TOO_MANY
        )
        opened = service.open(MADE_UP_PIN, START + timedelta(seconds=60))
        assert opened.status is PinOpenStatus.OPENED
    finally:
        connection.close()


def test_a_clock_jump_does_not_keep_the_pin_blocked_forever(tmp_path: Path) -> None:
    service, _store, connection = _service(tmp_path)
    try:
        service.set_pin(MADE_UP_PIN, None, START)
        for _ in range(5):
            service.open("0000", START)
        jumped = service.open(MADE_UP_PIN, START - timedelta(hours=1))
        assert jumped.status is PinOpenStatus.OPENED
    finally:
        connection.close()


def test_changing_the_pin_closes_every_other_session(tmp_path: Path) -> None:
    service, store, connection = _service(tmp_path)
    try:
        service.set_pin(MADE_UP_PIN, None, START)
        first = service.open(MADE_UP_PIN, START).token
        second = service.open(MADE_UP_PIN, START).token
        service.set_pin(OTHER_PIN, first, START)
        assert service.is_open(first, START) is True
        assert service.is_open(second, START) is False
        assert service.open(MADE_UP_PIN, START).status is PinOpenStatus.WRONG
        new_session = service.open(OTHER_PIN, START).token
        assert service.is_open(new_session, START) is True
        service.remove_pin()
        assert service.is_open(first, START) is False
        assert store.load_pin() is None
    finally:
        connection.close()


def test_removing_the_pin_from_the_database_is_seen_at_once(tmp_path: Path) -> None:
    service, store, connection = _service(tmp_path)
    try:
        service.set_pin(MADE_UP_PIN, None, START)
        assert service.is_set() is True
        store.remove_pin()
        assert service.is_set() is False
        assert PinSettings(salt="aa", hash="bb") != hash_pin(MADE_UP_PIN)
    finally:
        connection.close()
