"""Tests for checking a TMDB key before saving it."""

from __future__ import annotations

import httpx
import pytest

from onesheet.tmdb import (
    BAD_KEY_MESSAGE,
    KEY_REFUSED_MESSAGE,
    SHORT_KEY_MESSAGE,
    UNREACHABLE_MESSAGE,
    check_token,
)

MADE_UP_TOKEN = "made-up-good-token"
SERVER_ERROR = 500
SHORT_CODE = "0123456789abcdef" * 2
TOO_MANY = 429
MAX_KEY_LENGTH = 1000


def test_a_good_key_is_asked_once_to_the_authentication_route() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"success": True})

    result = check_token(f"  \n{MADE_UP_TOKEN}\t ", transport=httpx.MockTransport(handler))
    assert result is None
    assert len(seen) == 1
    assert seen[0].method == "GET"
    assert seen[0].url.path == "/3/authentication"
    assert seen[0].headers["Authorization"] == f"Bearer {MADE_UP_TOKEN}"


def test_a_refused_key_explains_to_copy_it_again() -> None:
    transport = httpx.MockTransport(lambda _request: httpx.Response(401))
    result = check_token(MADE_UP_TOKEN, transport=transport)
    assert result == KEY_REFUSED_MESSAGE
    assert result == "TMDB refused this key. Copy it again."


@pytest.mark.parametrize("token", [SHORT_CODE, SHORT_CODE.upper()])
def test_a_shorter_code_is_recognized_without_asking_tmdb(token: str) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("TMDB must not be asked")

    result = check_token(token, transport=httpx.MockTransport(handler))
    assert result == SHORT_KEY_MESSAGE
    assert result == ("This is the shorter code. Copy the API Read Access Token, the longer one.")


@pytest.mark.parametrize(
    "token",
    [
        "",
        "   \n",
        "made-up key",
        "made-up\nkey",
        "caf\u00e9",
        "\u2026",
        "made-up\u200bkey",
        "made-up\x00key",
        "\ud800",
        "a" * (MAX_KEY_LENGTH + 1),
    ],
)
def test_empty_too_long_or_damaged_keys_are_refused_without_asking_tmdb(
    token: str,
) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("TMDB must not be asked")

    result = check_token(token, transport=httpx.MockTransport(handler))
    assert result == BAD_KEY_MESSAGE
    assert result == "This doesn't look like a TMDB key. Copy it again."
    assert "made-up" not in result


@pytest.mark.parametrize("status", [SERVER_ERROR, TOO_MANY, 403])
def test_other_answers_say_tmdb_could_not_be_reached(status: int) -> None:
    transport = httpx.MockTransport(lambda _request: httpx.Response(status))
    result = check_token(MADE_UP_TOKEN, transport=transport)
    assert result == UNREACHABLE_MESSAGE
    assert result == "TMDB could not be reached. Try again."
    assert MADE_UP_TOKEN not in result


def test_a_network_error_says_tmdb_could_not_be_reached() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    result = check_token(MADE_UP_TOKEN, transport=httpx.MockTransport(handler))
    assert result == UNREACHABLE_MESSAGE
    assert MADE_UP_TOKEN not in result
