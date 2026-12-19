"""Tests for downloading posters from TMDB's image server."""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest
from tmdb_helpers import TOKEN

from onesheet.poster_store import download_poster
from onesheet.tmdb import create_client, create_image_client
from onesheet.tmdb_parsing import CatalogError

OK = 200
ONE_BYTE = b"x"
TWENTY_MB = 20 * 1024 * 1024
ORIGINAL_URL = "https://image.tmdb.org/t/p/original/poster.jpg"


def _client(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_a_separate_image_client_has_no_tmdb_token() -> None:
    with create_client(TOKEN) as api, create_image_client() as image:
        assert api.headers["Authorization"] == f"Bearer {TOKEN}"
        assert "Authorization" not in image.headers
        assert image.timeout == httpx.Timeout(10.0)


def test_create_image_client_accepts_a_transport() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(OK, headers={"content-type": "image/jpeg"}, content=b"x")

    with create_image_client(transport=httpx.MockTransport(handler)) as client:
        assert download_poster(client, "/poster.jpg") == b"x"
    assert len(calls) == 1


def test_download_poster_fetches_the_original_size_and_returns_bytes() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(OK, headers={"content-type": "image/jpeg"}, content=b"image-data")

    with _client(handler) as client:
        assert download_poster(client, "/poster.jpg") == b"image-data"
    assert str(seen[0].url) == ORIGINAL_URL
    assert "Authorization" not in seen[0].headers


def test_download_poster_accepts_one_byte_and_twenty_megabytes() -> None:
    def one_byte(request: httpx.Request) -> httpx.Response:
        return httpx.Response(OK, headers={"content-type": "image/png"}, content=ONE_BYTE)

    def full_size(request: httpx.Request) -> httpx.Response:
        return httpx.Response(OK, headers={"content-type": "image/jpeg"}, content=b"x" * TWENTY_MB)

    with _client(one_byte) as client:
        assert download_poster(client, "/a.png") == ONE_BYTE
    with _client(full_size) as client:
        assert len(download_poster(client, "/a.jpg")) == TWENTY_MB


@pytest.mark.parametrize(
    ("status", "content_type", "content"),
    [
        (500, "image/jpeg", b"x"),
        (204, "image/jpeg", b""),
        (OK, "text/html", b"<html>"),
        (OK, None, b"x"),
        (OK, "image/jpeg", b""),
        (OK, "image/jpeg", b"x" * (TWENTY_MB + 1)),
    ],
)
def test_download_poster_refuses_anything_else(
    status: int, content_type: str | None, content: bytes
) -> None:
    headers = {} if content_type is None else {"content-type": content_type}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, headers=headers, content=content)

    with _client(handler) as client, pytest.raises(CatalogError):
        download_poster(client, "/a.jpg")


def test_download_poster_turns_network_errors_and_bad_names_into_catalog_errors() -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    with _client(fail) as client, pytest.raises(CatalogError):
        download_poster(client, "/a.jpg")
    with _client(fail) as client, pytest.raises(CatalogError):
        download_poster(client, "/../a.jpg")
