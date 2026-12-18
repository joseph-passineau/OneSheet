"""Shared fixtures for tests."""

from __future__ import annotations

import logging
from collections.abc import Iterator

import pytest

HANDLER_MARK = "_onesheet_log_handler"


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    root = logging.getLogger()
    original_level = root.level
    original: dict[str, int] = {}
    for name, candidate in list(logging.root.manager.loggerDict.items()):
        if isinstance(candidate, logging.Logger):
            original[name] = candidate.level
    yield
    for handler in list(root.handlers):
        if getattr(handler, HANDLER_MARK, False):
            root.removeHandler(handler)
            handler.close()
    root.setLevel(original_level)
    for name, candidate in list(logging.root.manager.loggerDict.items()):
        if isinstance(candidate, logging.Logger):
            candidate.setLevel(original.get(name, logging.NOTSET))
