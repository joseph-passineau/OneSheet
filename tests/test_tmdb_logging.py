"""The TMDB token must never leak through logs or exceptions."""

from __future__ import annotations

import io
import logging
import traceback

import httpx
import pytest

from onesheet.titles import TitleKind
from onesheet.tmdb import BASE_URL, TmdbCatalog
from onesheet.tmdb_parsing import CatalogError

SECRET = "fake-read-access-token"
SERVER_ERROR = 500


def test_token_never_appears_in_logs_or_exceptions() -> None:
    log_output = io.StringIO()
    root = logging.getLogger()
    console = logging.StreamHandler(log_output)
    root.addHandler(console)
    loggers = [root]
    loggers.extend(
        item
        for item in logging.root.manager.loggerDict.values()
        if isinstance(item, logging.Logger)
    )
    saved_levels = {logger: logger.level for logger in loggers}
    try:
        for logger in loggers:
            logger.setLevel(logging.DEBUG)

        def serve(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/10"):
                return httpx.Response(
                    200,
                    json={"title": "The Last Lighthouse", "runtime": 100},
                )
            return httpx.Response(SERVER_ERROR)

        client = httpx.Client(
            base_url=BASE_URL,
            headers={"Authorization": f"Bearer {SECRET}"},
            transport=httpx.MockTransport(serve),
        )
        catalog = TmdbCatalog(client)
        assert catalog.details(TitleKind.MOVIE, 10).name == "The Last Lighthouse"
        with pytest.raises(CatalogError) as error:
            catalog.details(TitleKind.MOVIE, 11)
        assert SECRET not in log_output.getvalue()
        assert SECRET not in str(error.value)
        assert SECRET not in "".join(traceback.format_exception(error.value))
    finally:
        for logger, level in saved_levels.items():
            logger.setLevel(level)
        root.removeHandler(console)
