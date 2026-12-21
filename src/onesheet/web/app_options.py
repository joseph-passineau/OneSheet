"""Options for building the web application."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

from onesheet.display_content import Timing
from onesheet.poster_store import PosterStore
from onesheet.token_store import TokenStore
from onesheet.update_network import DEFAULT_RELEASE_URL, DEFAULT_RELEASES_API_URL
from onesheet.version import package_version
from onesheet.web.address import AddressTracker
from onesheet.web.server import DEFAULT_PORT
from onesheet.web.view_parts import PosterUrl


@dataclass(frozen=True)
class WebOptions:
    port: int = DEFAULT_PORT
    address_tracker: AddressTracker | None = None
    database_path: Path | None = None
    timing: Timing = Timing()
    poster_language: str | None = None
    poster_folder: Path | None = None
    poster_store: PosterStore | None = None
    image_client: httpx.Client | None = None
    display_poster_url: PosterUrl | None = None
    token_store: TokenStore | None = None
    log_folder: Path | None = None
    check_key: Callable[[str], str | None] | None = None
    package_version: str | None = None
    updates_installed: bool | None = None
    update_client: httpx.Client | None = None
    release_url: str = DEFAULT_RELEASE_URL
    releases_api_url: str = DEFAULT_RELEASES_API_URL
    start_update: Callable[[], None] | None = None


def resolve_options(options: WebOptions | None) -> tuple[WebOptions, str]:
    """Return the options in use and the version to report."""
    settings = WebOptions() if options is None else options
    app_version = (
        package_version() if settings.package_version is None else settings.package_version
    )
    return settings, app_version
