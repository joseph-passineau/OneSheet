"""Small HTTP and command helpers used inside the ARM test container."""

from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Any

API = "http://127.0.0.1"
HEALTH_TIMEOUT = 180.0
HTTP_OK = 200
HTTP_NO_CONTENT = 204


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
        with urllib.request.urlopen(request, timeout=timeout) as response:
            text = response.read().decode("utf-8")
            return response.status, json.loads(text) if text else None
    except urllib.error.HTTPError as error:
        text = error.read().decode("utf-8")
        return error.code, json.loads(text) if text else None


def health() -> dict[str, Any] | None:
    try:
        status, body = api("GET", "/api/health", timeout=3.0)
    except (OSError, urllib.error.URLError):
        return None
    return body if status == HTTP_OK and isinstance(body, dict) else None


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
