"""Tests for the pairing number line sent to each display client."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from setup_api_helpers import make_setup_app
from web_app_helpers import make_service_app

from onesheet.display_content import (
    SETUP_CODE_LINE,
    SETUP_OTHER_DEVICE_LINE,
    SETUP_PHONE_CODE_LINE,
    DisplayState,
)
from onesheet.web.display_view import (
    DisplayNotice,
    DisplayView,
    NoticeLine,
    add_setup_pairing_line,
)
from onesheet.web.event_routes import is_loopback_address

MADE_UP_NUMBER = "482915"
GROUPED_CODE = "482 915"
LOOPBACK_CLIENT = ("127.0.0.1", 50000)
OTHER_CLIENT = ("192.0.2.50", 50000)
HTTP_OK = 200
DATA_PREFIX = "data: "
SETUP_NOTICES = {
    False: (
        "Set up your display",
        "Use a phone on the same Wi-Fi network, or open",
        SETUP_CODE_LINE,
    ),
    True: (
        "Almost showtime",
        "Finish the setup on your phone.",
        SETUP_PHONE_CODE_LINE,
    ),
}
NO_NETWORK_VIEW = DisplayView(
    state=DisplayState.NOTICE,
    marquee="Stand by",
    poster=None,
    facts=[],
    progress=None,
    message="Trying again every few seconds",
    notice=DisplayNotice(
        heading="No network connection",
        lines=[NoticeLine(text="Check that your Wi-Fi is working.")],
    ),
    companion_address=None,
    show_code=False,
)
CSS_FILE = (
    Path(__file__).resolve().parent.parent / "src" / "onesheet" / "web" / "static" / "display.css"
)


def _app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr("onesheet.pairing.secrets.randbelow", lambda _limit: int(MADE_UP_NUMBER))
    app, _store = make_setup_app(tmp_path)
    return app


def _without_client(app: Any) -> Any:
    async def stripped(scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] == "http":
            scope = {**scope, "client": None}
        await app(scope, receive, send)

    return stripped


def _display_view(
    app: Any,
    *,
    client: tuple[str, int] = LOOPBACK_CLIENT,
    headers: dict[str, str] | None = None,
    without_client: bool = False,
) -> dict[str, Any]:
    target = _without_client(app) if without_client else app
    with (
        TestClient(target, client=client, headers=headers) as http,
        http.stream("GET", "/events/display") as response,
    ):
        assert response.status_code == HTTP_OK
        for line in response.iter_lines():
            if line.startswith(DATA_PREFIX):
                return cast(dict[str, Any], json.loads(line[len(DATA_PREFIX) :]))
    raise AssertionError("no display event arrived")


@pytest.mark.parametrize("phone_present", [False, True])
def test_a_loopback_client_gets_the_number_on_both_setup_notices(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phone_present: bool
) -> None:
    heading, first_text, code_text = SETUP_NOTICES[phone_present]
    app = _app(tmp_path, monkeypatch)
    if phone_present:
        app.state.presence.opened()
        pairing = app.state.pairing
        assert pairing.open(pairing.number, pairing.now()).token is not None
    view = _display_view(app, client=LOOPBACK_CLIENT)
    assert view["notice"]["heading"] == heading
    lines = view["notice"]["lines"]
    assert lines[0]["text"] == first_text
    assert lines[-1] == {
        "text": code_text,
        "address": None,
        "code": GROUPED_CODE,
    }


@pytest.mark.parametrize("phone_present", [False, True])
@pytest.mark.parametrize("situation", ["other", "missing", "headers"])
def test_other_clients_get_the_sentence_on_both_setup_notices(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phone_present: bool, situation: str
) -> None:
    heading, first_text, _code_text = SETUP_NOTICES[phone_present]
    app = _app(tmp_path, monkeypatch)
    if phone_present:
        app.state.presence.opened()
    if situation == "other":
        view = _display_view(app, client=OTHER_CLIENT)
    elif situation == "missing":
        view = _display_view(app, without_client=True)
    else:
        view = _display_view(
            app,
            client=OTHER_CLIENT,
            headers={"Host": "127.0.0.1:8080", "X-Forwarded-For": "127.0.0.1"},
        )
    assert view["notice"]["heading"] == heading
    assert view["notice"]["lines"][0]["text"] == first_text
    assert view["notice"]["lines"][-1] == {
        "text": SETUP_OTHER_DEVICE_LINE,
        "address": None,
        "code": None,
    }
    dumped = json.dumps(view)
    assert GROUPED_CODE not in dumped
    assert MADE_UP_NUMBER not in dumped


def test_the_shared_view_never_contains_the_number(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = _app(tmp_path, monkeypatch)
    view = _display_view(app, client=LOOPBACK_CLIENT)
    assert view["notice"]["lines"][-1]["code"] == GROUPED_CODE
    shared = app.state.runner.display._latest
    assert shared is not None and shared.notice is not None
    dumped = shared.model_dump_json()
    assert GROUPED_CODE not in dumped
    assert MADE_UP_NUMBER not in dumped
    assert all(line.code is None for line in shared.notice.lines)


@pytest.mark.parametrize("client", [LOOPBACK_CLIENT, OTHER_CLIENT])
def test_once_setup_is_done_neither_line_is_sent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, client: tuple[str, int]
) -> None:
    monkeypatch.setattr("onesheet.pairing.secrets.randbelow", lambda _limit: int(MADE_UP_NUMBER))
    app = make_service_app(tmp_path)
    view = _display_view(app, client=client)
    dumped = json.dumps(view)
    assert GROUPED_CODE not in dumped
    assert MADE_UP_NUMBER not in dumped
    for text in (
        SETUP_CODE_LINE,
        SETUP_PHONE_CODE_LINE,
        SETUP_OTHER_DEVICE_LINE,
        "The number to type is on the Raspberry Pi's own screen.",
    ):
        assert text not in dumped
    assert view["notice"]["heading"] == "What are you watching?"


def test_setup_done_suppresses_the_line_on_a_setup_notice_view() -> None:
    view = DisplayView(
        state=DisplayState.NOTICE,
        marquee="Welcome",
        poster=None,
        facts=[],
        progress=None,
        message="Scan with your phone's camera",
        notice=DisplayNotice(
            heading="Set up your display",
            lines=[NoticeLine(text="Use a phone on the same Wi-Fi network, or open")],
        ),
        companion_address="192.0.2.10:8080",
        show_code=True,
    )
    assert add_setup_pairing_line(view, setup_done=True, local=True, number=MADE_UP_NUMBER) == view


def test_the_no_network_notice_has_no_pairing_line() -> None:
    adjusted = add_setup_pairing_line(
        NO_NETWORK_VIEW,
        setup_done=False,
        local=True,
        number=MADE_UP_NUMBER,
    )
    assert adjusted == NO_NETWORK_VIEW


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("127.0.0.1", True),
        ("::1", True),
        ("192.0.2.50", False),
        ("testclient", False),
        ("", False),
        (None, False),
    ],
)
def test_loopback_addresses_are_recognised(host: str | None, expected: bool) -> None:
    assert is_loopback_address(host) is expected


def test_the_code_uses_the_mockup_style() -> None:
    css = CSS_FILE.read_text(encoding="utf-8")
    assert ".notice__lines .notice__code" in css
    assert "font-size: 120px;" in css
