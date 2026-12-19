"""Tests for the catalog that follows the current TMDB key and language."""

from __future__ import annotations

import logging
import threading
from datetime import date
from pathlib import Path

import httpx
import pytest

from onesheet.live_catalog import LiveCatalog
from onesheet.log_files import configure_logging
from onesheet.titles import TitleKind
from onesheet.tmdb import BASE_URL
from onesheet.tmdb_parsing import CatalogError

FIRST_KEY = "made-up-first-key"
SECOND_KEY = "made-up-second-key"
TIMEOUT_SECONDS = 5.0


def _movie(title: str, language: str) -> dict[str, object]:
    return {
        "id": 10,
        "title": title,
        "original_title": title,
        "release_date": "2024-05-03",
        "poster_path": "/poster.jpg",
        "spoken_languages": [{"iso_639_1": language.split("-", maxsplit=1)[0]}],
    }


def test_without_a_key_every_call_says_no_key_yet() -> None:
    catalog = LiveCatalog()
    with pytest.raises(CatalogError) as search:
        catalog.search("Night Express", None)
    with pytest.raises(CatalogError) as details:
        catalog.details(TitleKind.MOVIE, 10)
    with pytest.raises(CatalogError) as releases:
        catalog.released_between(date(2026, 1, 1), date(2026, 2, 1))
    assert str(search.value) == "No TMDB key yet"
    assert str(details.value) == "No TMDB key yet"
    assert str(releases.value) == "No TMDB key yet"


def test_use_sends_the_current_key_and_language() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "id": 10,
                        "title": "Le Dernier Phare",
                        "original_title": "The Last Lighthouse",
                        "release_date": "2024-05-03",
                        "poster_path": "/lighthouse.jpg",
                    }
                ]
            },
        )

    catalog = LiveCatalog(transport=httpx.MockTransport(handler))
    catalog.use(FIRST_KEY, "en-CA")
    catalog.search("The Last Lighthouse", TitleKind.MOVIE)
    catalog.use(SECOND_KEY, "fr-CA")
    catalog.search("The Last Lighthouse", TitleKind.MOVIE)

    english = [
        request for request in seen if request.headers["Authorization"] == f"Bearer {FIRST_KEY}"
    ]
    french = [
        request for request in seen if request.headers["Authorization"] == f"Bearer {SECOND_KEY}"
    ]
    assert english
    assert french
    assert all(request.url.params["language"] in ("en-CA", "fr-CA") for request in seen)
    assert any(request.url.params["language"] == "fr-CA" for request in french)


class _BlockingTransport(httpx.BaseTransport):
    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()
        self.closed = threading.Event()
        self.answer = "old"

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.started.set()
        assert self.release.wait(TIMEOUT_SECONDS)
        return httpx.Response(
            200,
            json={
                "id": 10,
                "title": self.answer,
                "original_title": self.answer,
                "runtime": 100,
            },
        )

    def close(self) -> None:
        self.closed.set()


def test_a_running_request_finishes_with_the_old_client_closed_afterwards(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clients: list[httpx.Client] = []
    transports: list[_BlockingTransport] = []

    def make_client(token: str, transport: httpx.BaseTransport | None = None) -> httpx.Client:
        assert transport is None
        new_transport = _BlockingTransport()
        transports.append(new_transport)
        client = httpx.Client(
            base_url=BASE_URL,
            headers={"Authorization": f"Bearer {token}"},
            transport=new_transport,
        )
        clients.append(client)
        return client

    monkeypatch.setattr("onesheet.live_catalog.create_client", make_client)
    catalog = LiveCatalog()
    catalog.use(FIRST_KEY, "en-CA")
    outcome: list[str] = []

    def call_details() -> None:
        outcome.append(catalog.details(TitleKind.MOVIE, 10).name)

    thread = threading.Thread(target=call_details)
    thread.start()
    assert transports[0].started.wait(TIMEOUT_SECONDS)
    catalog.use(SECOND_KEY, "fr-CA")
    assert not transports[0].closed.is_set()
    transports[0].release.set()
    thread.join(TIMEOUT_SECONDS)
    assert outcome == ["old"]
    assert transports[0].closed.wait(TIMEOUT_SECONDS)
    assert not transports[1].closed.is_set()
    catalog.close()
    assert transports[1].closed.wait(TIMEOUT_SECONDS)


def test_the_log_hides_every_key_before_its_first_request(tmp_path: Path) -> None:
    path = configure_logging(tmp_path, None)
    seen_tokens: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        token = request.headers["Authorization"].removeprefix("Bearer ")
        seen_tokens.append(token)
        logging.getLogger("onesheet.test").info("request with %s", token)
        return httpx.Response(200, json={"results": []})

    catalog = LiveCatalog(transport=httpx.MockTransport(handler))
    catalog.use(FIRST_KEY, "en-CA")
    logging.getLogger("onesheet.test").info("before request %s", FIRST_KEY)
    catalog.search("Night Express", TitleKind.MOVIE)
    catalog.use(SECOND_KEY, "fr-CA")
    logging.getLogger("onesheet.test").info("second key %s", SECOND_KEY)
    catalog.search("Night Express", TitleKind.MOVIE)

    for handler_item in logging.getLogger().handlers:
        handler_item.flush()
    text = path.read_text(encoding="utf-8")
    assert seen_tokens == [FIRST_KEY, FIRST_KEY, SECOND_KEY, SECOND_KEY]
    assert FIRST_KEY not in text
    assert SECOND_KEY not in text
    assert "[hidden]" in text
