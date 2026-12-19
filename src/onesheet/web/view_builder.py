"""Build the display and companion views for each engine state."""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from typing import Any

from onesheet.settings import Settings, SettingsStore
from onesheet.web.address import AddressTracker
from onesheet.web.companion_view import CompanionView, build_companion_view
from onesheet.web.display_view import DisplaySetup, DisplayView, build_display_view
from onesheet.web.routes import companion_address
from onesheet.web.setup_routes import CompanionPresence
from onesheet.web.view_parts import PosterUrl

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class ViewParts:
    """What the view builder needs from the running service."""

    display_poster_url: PosterUrl
    companion_poster_url: PosterUrl
    tracker: AddressTracker
    port: int
    settings_store: SettingsStore
    presence: CompanionPresence


def _safe_settings(store: SettingsStore) -> Settings:
    try:
        return store.settings
    except sqlite3.OperationalError as error:
        _LOGGER.warning("Could not read the settings for a view: %s", error)
        return Settings()


def make_view_builder(parts: ViewParts) -> Any:
    """Return the function that turns a state into both views."""

    def build_views(state: Any, now: Any) -> tuple[DisplayView, CompanionView]:
        address = companion_address(parts.tracker, parts.port)
        settings = _safe_settings(parts.settings_store)
        display = build_display_view(
            state,
            parts.display_poster_url,
            address,
            settings.screen.rotation,
            setup=DisplaySetup(
                done=settings.setup.done,
                phone_present=parts.presence.is_present(now),
            ),
        )
        return display, build_companion_view(state, parts.companion_poster_url, settings)

    return build_views
