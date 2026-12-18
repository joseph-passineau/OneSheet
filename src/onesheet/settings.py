"""Read and save the owner's settings."""

from __future__ import annotations

import logging
import sqlite3
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

IDLE_PAGE = "idle"

_LOGGER = logging.getLogger(__name__)


class IdleKind(StrEnum):
    """The kinds of posters shown while nothing is playing."""

    PREVIOUSLY_SHOWN = "previously-shown"
    COMING_SOON = "coming-soon"
    JUST_RELEASED = "just-released"


class RatingLimit(StrEnum):
    """The highest rating level allowed for idle posters."""

    G = "G"
    PG = "PG"
    PG13 = "PG-13"
    R = "R"
    ANY = "any"


class IdleSettings(BaseModel):
    """The settings page for when nothing is playing."""

    model_config = ConfigDict(frozen=True)

    kinds: tuple[IdleKind, ...] = (IdleKind.PREVIOUSLY_SHOWN, IdleKind.COMING_SOON)
    rating_limit: RatingLimit = RatingLimit.PG
    time_per_poster_seconds: Literal[30, 60, 300, 900] = 60

    @field_validator("kinds")
    @classmethod
    def _no_repeated_kinds(cls, value: tuple[IdleKind, ...]) -> tuple[IdleKind, ...]:
        if len(set(value)) != len(value):
            raise ValueError("Kinds of idle posters must not repeat.")
        return value


class Settings(BaseModel):
    """Every page of settings."""

    model_config = ConfigDict(frozen=True)

    idle: IdleSettings = IdleSettings()


class SettingsStore:
    """Load and save settings pages in the database."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    @property
    def settings(self) -> Settings:
        """Return every page, using defaults for missing or unreadable pages."""
        return Settings(idle=self._load_idle())

    def _load_idle(self) -> IdleSettings:
        row = self._connection.execute(
            "SELECT value FROM settings WHERE page = ?", (IDLE_PAGE,)
        ).fetchone()
        if row is None:
            return IdleSettings()
        try:
            return IdleSettings.model_validate_json(row[0])
        except (TypeError, ValueError) as error:
            _LOGGER.warning("The saved idle settings could not be read: %s", error)
            return IdleSettings()

    def save_idle(self, idle: IdleSettings) -> None:
        """Save the whole idle page."""
        self._connection.execute(
            "INSERT INTO settings (page, value) VALUES (?, ?) "
            "ON CONFLICT(page) DO UPDATE SET value = excluded.value",
            (IDLE_PAGE, idle.model_dump_json()),
        )
