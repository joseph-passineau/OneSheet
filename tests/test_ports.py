"""Tests that one port is used everywhere: Python, packaging and the updater."""

from __future__ import annotations

import re

from fake_pi_state import PACKAGING
from fastapi.testclient import TestClient
from web_helpers import FakeCatalog, fixed_clock, make_tracker, poster_url

from onesheet.engine import Engine
from onesheet.update_network import DEFAULT_HEALTH_URL
from onesheet.web.address import qr_svg
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions
from onesheet.web.routes import companion_address
from onesheet.web.server import DEFAULT_PORT

LOCAL_URL = re.compile(r"http://127\.0\.0\.1(?::(\d+))?/")
PORT_FLAG = re.compile(r"--port(?:\s+|=)(\d+)")
EXPECTED_PORT = 8080
PACKAGING_URLS = 3


def test_packaging_uses_the_python_port() -> None:
    port = str(DEFAULT_PORT)
    found_urls: list[tuple[str, str]] = []
    for name in ("setup.sh", "onesheet-kiosk"):
        text = (PACKAGING / name).read_text(encoding="utf-8")
        found = LOCAL_URL.findall(text)
        assert found, name
        found_urls.extend((name, value) for value in found)
    assert len(found_urls) >= PACKAGING_URLS
    for name, value in found_urls:
        assert value == port, (name, value)


def test_the_service_uses_the_python_port_without_a_port_flag() -> None:
    service = (PACKAGING / "onesheet.service").read_text(encoding="utf-8")
    assert "--port" not in service
    port = str(DEFAULT_PORT)
    for name in ("setup.sh", "uninstall", "onesheet-kiosk"):
        text = (PACKAGING / name).read_text(encoding="utf-8")
        for found in PORT_FLAG.findall(text):
            assert found == port, (name, found)


def test_the_updater_health_address_uses_the_python_port() -> None:
    assert DEFAULT_PORT == EXPECTED_PORT
    assert f"http://127.0.0.1:{DEFAULT_PORT}/api/health" == DEFAULT_HEALTH_URL
    assert f"http://127.0.0.1:{EXPECTED_PORT}/api/health" == DEFAULT_HEALTH_URL


def test_the_default_address_and_its_code_carry_the_port() -> None:
    tracker, _finder = make_tracker()
    tracker.refresh()
    assert companion_address(tracker, DEFAULT_PORT) == f"192.0.2.10:{DEFAULT_PORT}"
    app = create_app(
        Engine(),
        FakeCatalog(),
        fixed_clock(),
        poster_url,
        WebOptions(address_tracker=tracker),
    )
    with TestClient(app) as client:
        assert client.get("/code.svg").text == qr_svg(f"192.0.2.10:{DEFAULT_PORT}")
