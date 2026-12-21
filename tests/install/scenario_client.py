"""Small HTTP and command helpers used inside the ARM test container."""

from __future__ import annotations

import http.cookiejar
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

API = "http://127.0.0.1:8080"
HEALTH_TIMEOUT = 180.0
HTTP_OK = 200
HTTP_NO_CONTENT = 204
HTTP_UNAUTHORIZED = 401
POSTER_TIMEOUT = 30.0
POSTER_LOG_TAIL = 30
POSTER_POLL_SECONDS = 0.5
CODE_DIGITS = 6
CODE_GROUP_SEPARATOR = " "
DATA_PREFIX = "data: "

_cookies = http.cookiejar.CookieJar()
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_cookies))


def clear_session() -> None:
    """Forget the session cookie kept for the service."""
    _cookies.clear()


def say(text: str) -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def run(command: list[str], *, timeout: float = 300.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)


def api(
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
    *,
    timeout: float = 30.0,
) -> tuple[int, Any]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(API + path, data=data, method=method)
    if body is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with _opener.open(request, timeout=timeout) as response:
            text = response.read().decode("utf-8")
            return response.status, json.loads(text) if text else None
    except urllib.error.HTTPError as error:
        text = error.read().decode("utf-8")
        return error.code, json.loads(text) if text else None


def pairing_number_from_view(view: Any) -> str | None:
    """Return the six-digit number in a display view's setup line, if any."""
    if not isinstance(view, dict):
        return None
    notice = view.get("notice")
    if not isinstance(notice, dict):
        return None
    lines = notice.get("lines")
    if not isinstance(lines, list):
        return None
    for line in reversed(lines):
        if not isinstance(line, dict):
            continue
        code = line.get("code")
        if not isinstance(code, str):
            continue
        number = code.replace(CODE_GROUP_SEPARATOR, "")
        if len(number) == CODE_DIGITS and number.isdigit():
            return number
    return None


def pairing_number_from_display_line(line: str) -> str | None:
    """Return the pairing number on one display event line, or None."""
    if not line.startswith(DATA_PREFIX):
        return None
    try:
        view = json.loads(line[len(DATA_PREFIX) :])
    except ValueError:
        return None
    return pairing_number_from_view(view)


def read_pairing_number(*, timeout: float = 30.0) -> str:
    """Read the pairing number from the display's own live stream."""
    request = urllib.request.Request(API + "/events/display")
    with _opener.open(request, timeout=timeout) as response:
        for raw in response:
            line = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
            number = pairing_number_from_display_line(line.rstrip("\r\n"))
            if number is not None:
                return number
    raise AssertionError("The display did not show the pairing number.")


def open_pairing(*, timeout: float = 30.0) -> str:
    """Open a session with the number on the display and keep its cookie."""
    number = read_pairing_number(timeout=timeout)
    status, answer = api("POST", "/api/pairing/open", {"number": number}, timeout=timeout)
    if status != HTTP_NO_CONTENT:
        raise AssertionError(f"Pairing was refused: {status} {answer}")
    return number


def open_pin(pin: str) -> None:
    """Open a session with the PIN and keep its cookie."""
    status, answer = api("POST", "/api/pin/open", {"pin": pin})
    if status != HTTP_NO_CONTENT:
        raise AssertionError(f"The PIN was refused: {status} {answer}")


def folder_state(folder: Path) -> dict[str, bytes]:
    """Return every file name and its bytes in a folder, or nothing if absent."""
    if not folder.is_dir():
        return {}
    return {path.name: path.read_bytes() for path in sorted(folder.iterdir()) if path.is_file()}


def settings_snapshot() -> dict[str, Any]:
    """Return the saved settings values that must survive an update."""
    status, body = api("GET", "/api/settings")
    assert status == HTTP_OK and isinstance(body, dict), body
    return dict(body["values"])


def wait_result(expected: str, *, timeout: float = 360.0) -> dict[str, Any]:
    """Wait until the Updates page shows the expected saved result."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            status, body = api("GET", "/api/updates", timeout=3.0)
        except OSError:
            time.sleep(1.0)
            continue
        if status == HTTP_OK and isinstance(body, dict) and body.get("result") == expected:
            return body
        time.sleep(1.0)
    raise AssertionError(f"update result did not become {expected!r}")


def wait_new_log_line(log_file: Path, marker: str, offset: int, *, timeout: float = 60.0) -> None:
    """Wait until the service log gets a new line with the marker."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if log_file.exists():
            with log_file.open("rb") as file:
                file.seek(offset)
                text = file.read().decode("utf-8", "replace")
            if marker in text:
                return
        time.sleep(0.5)
    raise AssertionError(f"the page did not reload for {marker!r}")


def health() -> dict[str, Any] | None:
    try:
        status, body = api("GET", "/api/health", timeout=3.0)
    except (OSError, urllib.error.URLError):
        return None
    return body if status == HTTP_OK and isinstance(body, dict) else None


def wait_poster(path: str, log_file: Path, *, timeout: float = POSTER_TIMEOUT) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(API + path, timeout=3.0) as response:
                response.read()
                status = response.status
        except urllib.error.HTTPError as error:
            status = error.code
        except (OSError, urllib.error.URLError):
            status = None
        if status == HTTP_OK:
            return
        time.sleep(POSTER_POLL_SECONDS)
    lines: list[str] = []
    if log_file.exists():
        lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()[
            -POSTER_LOG_TAIL:
        ]
    raise AssertionError("The poster was not downloaded\n" + "\n".join(lines))


def wait_health(version: str | None = None, *, timeout: float = HEALTH_TIMEOUT) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = health()
        if body and body.get("ready") is True and (version is None or body["version"] == version):
            return body
        time.sleep(1.0)
    raise AssertionError(f"health did not become ready for version {version}")


def wait_quiet() -> None:
    time.sleep(2.0)
