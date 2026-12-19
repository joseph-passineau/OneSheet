"""Tests for closing discovery when PlayerRecorder cannot start."""

from __future__ import annotations

import pytest
from pychromecast.discovery import AbstractCastListener

from cast.test_discovery import Fakes
from onesheet.cast import discovery
from onesheet.cast.discovery import PlayerRecorder


def test_a_browser_failure_closes_zeroconf(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fakes = Fakes()

    def fail_browser(
        _listener: AbstractCastListener,
        _zeroconf: object,
        known_hosts: list[str] | None = None,
    ) -> object:
        raise RuntimeError("browser failed")

    monkeypatch.setattr(discovery, "Zeroconf", fakes.zconf_factory)
    monkeypatch.setattr(discovery, "CastBrowser", fail_browser)
    with pytest.raises(RuntimeError, match="browser failed"):
        PlayerRecorder(lambda _entry: None).__enter__()
    assert fakes.zconf.closed is True


def test_a_discovery_failure_stops_the_browser_and_closes_zeroconf(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fakes = Fakes()

    class FailingBrowser:
        def __init__(self) -> None:
            self.stopped = False

        def start_discovery(self) -> None:
            raise RuntimeError("discovery failed")

        def stop_discovery(self) -> None:
            self.stopped = True

    browser = FailingBrowser()

    def make_browser(
        _listener: AbstractCastListener,
        _zeroconf: object,
        known_hosts: list[str] | None = None,
    ) -> FailingBrowser:
        return browser

    monkeypatch.setattr(discovery, "Zeroconf", fakes.zconf_factory)
    monkeypatch.setattr(discovery, "CastBrowser", make_browser)
    with pytest.raises(RuntimeError, match="discovery failed"):
        PlayerRecorder(lambda _entry: None).__enter__()
    assert browser.stopped is True
    assert fakes.zconf.closed is True
