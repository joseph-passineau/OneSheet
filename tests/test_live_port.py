"""Tests for the live command's port check."""

from __future__ import annotations

import socket
import sys

import pytest

from onesheet import __main__ as live
from onesheet.web.server import port_is_free


class SocketCall:
    def __init__(self, fail: bool = False) -> None:
        self.calls: list[tuple[str, object]] = []
        self.fail = fail

    def setsockopt(self, *args: object) -> None:
        self.calls.append(("setsockopt", args))

    def bind(self, address: tuple[str, int]) -> None:
        self.calls.append(("bind", address))
        if self.fail:
            raise OSError("in use")

    def close(self) -> None:
        self.calls.append(("close", None))


def test_port_check_reuses_linux_ports_without_reusing_on_windows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    linux = SocketCall()
    monkeypatch.setattr(socket, "socket", lambda *_args: linux)
    monkeypatch.setattr(sys, "platform", "linux")
    assert port_is_free(live.LIVE_HOST, 8080)
    assert linux.calls[0] == (
        "setsockopt",
        (socket.SOL_SOCKET, socket.SO_REUSEADDR, 1),
    )
    assert linux.calls[1][0] == "bind"
    assert linux.calls[-1] == ("close", None)

    windows = SocketCall()
    monkeypatch.setattr(socket, "socket", lambda *_args: windows)
    monkeypatch.setattr(sys, "platform", "win32")
    assert port_is_free(live.LIVE_HOST, 8080)
    assert all(call[0] != "setsockopt" for call in windows.calls)
    assert windows.calls[0][0] == "bind"

    busy = SocketCall(fail=True)
    monkeypatch.setattr(socket, "socket", lambda *_args: busy)
    assert not port_is_free(live.LIVE_HOST, 8080)
    assert busy.calls[-1] == ("close", None)
