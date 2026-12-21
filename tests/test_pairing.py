"""Tests for the pairing number, its tries and its shared sessions."""

from __future__ import annotations

import hmac
import re
from datetime import UTC, datetime, timedelta

import pytest

from onesheet.database import open_memory_database
from onesheet.pairing import Pairing, make_pairing_number
from onesheet.pin import PinOpenStatus, PinService, hash_pin
from onesheet.sessions import Sessions
from onesheet.settings import SettingsStore

START = datetime(2026, 12, 20, 19, 30, tzinfo=UTC)
MADE_UP_NUMBER = "482915"
MADE_UP_PIN = "7391"
SIX_DIGITS = re.compile(r"[0-9]{6}")


def _clock() -> datetime:
    return START


def _pairing(monkeypatch: pytest.MonkeyPatch) -> Pairing:
    monkeypatch.setattr("onesheet.pairing.secrets.randbelow", lambda _limit: int(MADE_UP_NUMBER))
    return Pairing(Sessions(), _clock)


def test_the_number_is_six_digits_and_keeps_zeros_at_the_front(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    limits: list[int] = []

    def zero(limit: int) -> int:
        limits.append(limit)
        return 0

    monkeypatch.setattr("onesheet.pairing.secrets.randbelow", zero)
    assert make_pairing_number() == "000000"
    assert limits == [10**6]
    for _ in range(20):
        assert SIX_DIGITS.fullmatch(make_pairing_number())


def test_numbers_with_spaces_are_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    pairing = _pairing(monkeypatch)
    for value in (MADE_UP_NUMBER, "482 915", " 4 8 2 9 1 5 "):
        result = pairing.open(value, START)
        assert result.status is PinOpenStatus.OPENED
        assert result.token is not None


def test_the_number_is_compared_with_compare_digest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, str]] = []
    original = hmac.compare_digest

    def record(first: str, second: str) -> bool:
        calls.append((first, second))
        return bool(original(first, second))

    monkeypatch.setattr("onesheet.pairing.hmac.compare_digest", record)
    pairing = _pairing(monkeypatch)
    assert pairing.open("482 915", START).status is PinOpenStatus.OPENED
    assert calls == [(MADE_UP_NUMBER, MADE_UP_NUMBER)]


@pytest.mark.parametrize(
    "value",
    ["000000", "12345", "1234567", "12a456", "٤٨٢٩١٥", 482915, None, ["482915"], {}],
)
def test_a_wrong_number_or_anything_that_is_not_one_is_refused(
    monkeypatch: pytest.MonkeyPatch, value: object
) -> None:
    pairing = _pairing(monkeypatch)
    result = pairing.open(value, START)
    assert result.status is PinOpenStatus.WRONG
    assert result.token is None


def test_the_fifth_wrong_number_blocks_every_try_for_one_minute(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pairing = _pairing(monkeypatch)
    for _ in range(4):
        assert pairing.open("000000", START).status is PinOpenStatus.WRONG
    assert pairing.open("000000", START).status is PinOpenStatus.TOO_MANY
    assert pairing.open(MADE_UP_NUMBER, START).status is PinOpenStatus.TOO_MANY
    assert (
        pairing.open(MADE_UP_NUMBER, START + timedelta(seconds=59)).status is PinOpenStatus.TOO_MANY
    )
    assert (
        pairing.open(MADE_UP_NUMBER, START + timedelta(seconds=60)).status is PinOpenStatus.OPENED
    )


def test_a_right_number_resets_wrong_tries_in_a_row(monkeypatch: pytest.MonkeyPatch) -> None:
    pairing = _pairing(monkeypatch)
    for _ in range(4):
        assert pairing.open("000000", START).status is PinOpenStatus.WRONG
    assert pairing.open(MADE_UP_NUMBER, START).status is PinOpenStatus.OPENED
    assert pairing.open("000000", START).status is PinOpenStatus.WRONG


def test_pairing_shares_the_pin_sessions_but_has_its_own_try_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = open_memory_database()
    try:
        store = SettingsStore(connection)
        store.save_pin(hash_pin(MADE_UP_PIN))
        sessions = Sessions()
        pin = PinService(store, _clock, sessions)
        monkeypatch.setattr("onesheet.pairing.secrets.randbelow", lambda _limit: 482915)
        pairing = Pairing(sessions, _clock)
        opened = pairing.open(MADE_UP_NUMBER, START)
        assert opened.token is not None
        assert pin.is_open(opened.token, START) is True
        for _ in range(5):
            pairing.open("000000", START)
        assert pairing.open(MADE_UP_NUMBER, START).status is PinOpenStatus.TOO_MANY
        assert pin.open(MADE_UP_PIN, START).status is PinOpenStatus.OPENED
    finally:
        connection.close()
