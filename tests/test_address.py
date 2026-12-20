"""Tests for finding the home network address and making the QR code."""

from __future__ import annotations

import asyncio
import socket
from contextlib import suppress

import pytest
import segno

from onesheet.web.address import (
    PROBE_ADDRESS,
    AddressTracker,
    find_network_address,
    qr_svg,
    qr_url,
)

HOME_ADDRESS = "192.0.2.10"
OTHER_ADDRESS = "192.0.2.20"


class FakeSocket:
    def __init__(self, address: str | None = "192.0.2.10", error: OSError | None = None) -> None:
        self.address = address
        self.error = error
        self.connected: tuple[object, ...] | None = None
        self.sent: list[object] = []
        self.closed = False

    def connect(self, target: tuple[object, ...]) -> None:
        self.connected = target
        if self.error is not None:
            raise self.error

    def getsockname(self) -> tuple[str, int]:
        assert self.address is not None
        return (self.address, 9)

    def sendto(self, *args: object) -> None:
        self.sent.append(args)

    def close(self) -> None:
        self.closed = True


def test_address_is_found_by_connecting_a_udp_socket_without_sending(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeSocket()
    monkeypatch.setattr(socket, "socket", lambda *_args: fake)

    assert find_network_address() == HOME_ADDRESS
    assert fake.connected == (PROBE_ADDRESS, 80)
    assert fake.sent == []
    assert fake.closed


def test_no_address_when_connecting_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSocket(error=OSError("no route"))
    monkeypatch.setattr(socket, "socket", lambda *_args: fake)

    assert find_network_address() is None
    assert fake.closed


def test_unspecified_and_loopback_addresses_are_treated_as_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for value in ("0.0.0.0", "127.0.0.1", ""):
        fake = FakeSocket(address=value)
        monkeypatch.setattr(socket, "socket", lambda *_args, fake=fake: fake)
        assert find_network_address() is None


class StepSleep:
    def __init__(self) -> None:
        self.calls: list[float] = []
        self.entered = asyncio.Event()
        self.release = asyncio.Event()

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)
        self.entered.set()
        await self.release.wait()
        self.release.clear()


def test_address_is_checked_again_every_minute() -> None:
    async def scenario() -> None:
        values = iter([HOME_ADDRESS, OTHER_ADDRESS])
        sleeper = StepSleep()
        tracker = AddressTracker(finder=lambda: next(values), sleep=sleeper)
        tracker.refresh()
        assert tracker.address == HOME_ADDRESS
        task = asyncio.create_task(tracker.run())
        await sleeper.entered.wait()
        assert sleeper.calls == [60.0]
        sleeper.entered.clear()
        sleeper.release.set()
        await sleeper.entered.wait()
        assert tracker.address == OTHER_ADDRESS
        assert sleeper.calls == [60.0, 60.0]
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    asyncio.run(scenario())


def test_address_is_checked_every_five_seconds_while_there_is_none() -> None:
    async def scenario() -> None:
        values = iter([None, HOME_ADDRESS, HOME_ADDRESS])
        sleeper = StepSleep()
        tracker = AddressTracker(finder=lambda: next(values), sleep=sleeper)
        tracker.refresh()
        assert tracker.address is None
        task = asyncio.create_task(tracker.run())
        await sleeper.entered.wait()
        assert sleeper.calls == [5.0]
        sleeper.entered.clear()
        sleeper.release.set()
        await sleeper.entered.wait()
        assert tracker.address == HOME_ADDRESS
        assert sleeper.calls == [5.0, 60.0]
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    asyncio.run(scenario())


def test_listeners_run_only_when_the_address_changes() -> None:
    values = iter([HOME_ADDRESS, HOME_ADDRESS, OTHER_ADDRESS, None])
    tracker = AddressTracker(finder=lambda: next(values))
    calls: list[str | None] = []
    tracker.add_listener(lambda: calls.append(tracker.address))
    tracker.refresh()
    tracker.refresh()
    tracker.refresh()
    tracker.refresh()
    assert calls == [HOME_ADDRESS, OTHER_ADDRESS, None]


def test_qr_url_is_uppercase_with_a_trailing_slash() -> None:
    assert qr_url("192.0.2.10:8080") == "HTTP://192.0.2.10:8080/"
    assert qr_url("example.test") == "HTTP://EXAMPLE.TEST/"


def test_qr_svg_uses_low_error_correction_without_boost(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, dict[str, object]]] = []
    original = segno.make

    def recording_make(
        content: str,
        *,
        error: str | None = None,
        boost_error: bool = True,
        micro: bool | None = None,
    ) -> segno.QRCode:
        calls.append((content, {"error": error, "boost_error": boost_error, "micro": micro}))
        return original(content, error=error, boost_error=boost_error, micro=micro)

    monkeypatch.setattr(segno, "make", recording_make)
    svg = qr_svg("192.0.2.10:8080")

    assert svg.startswith("<?xml")
    assert "<svg" in svg
    assert calls[0][0] == "HTTP://192.0.2.10:8080/"
    assert calls[0][1]["error"] == "l"
    assert calls[0][1]["boost_error"] is False
    assert calls[0][1]["micro"] is False
