"""Read and save the owner's settings."""

from __future__ import annotations

import logging
import sqlite3
from datetime import time
from enum import StrEnum
from typing import Literal, TypeVar

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictStr,
    field_validator,
    model_validator,
)

IDLE_PAGE = "idle"
PLAYING_PAGE = "playing"
PROTECTION_PAGE = "protection"
SCREEN_PAGE = "screen"
LANGUAGE_PAGE = "language"
PLAYERS_PAGE = "players"
SETUP_PAGE = "setup"
PIN_PAGE = "pin"
MAX_FOLLOWED_PLAYERS = 100

_LOGGER = logging.getLogger(__name__)

PageT = TypeVar("PageT", bound=BaseModel)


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


class Dimming(StrEnum):
    """When the lit parts around the poster are dimmed."""

    NEVER = "never"
    PLAYING = "playing"
    ALWAYS = "always"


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


class PlayingSettings(BaseModel):
    """The settings page for when something is playing."""

    model_config = ConfigDict(frozen=True)

    other_posters: StrictBool = True
    minutes_per_poster: Literal[5, 10, 20, 30] = 10


class ProtectionSettings(BaseModel):
    """The settings page for burn-in protection."""

    model_config = ConfigDict(frozen=True)

    shift: StrictBool = True
    dim: Dimming = Dimming.PLAYING
    dark_after_minutes: Literal[30, 120, 360] | None = 120
    night: StrictBool = True
    night_from: time = time(23, 0)
    night_to: time = time(7, 0)

    @field_validator("night_from", "night_to", mode="before")
    @classmethod
    def _not_a_number(cls, value: object) -> object:
        if isinstance(value, int | float):
            raise ValueError("Night hours must be a time, not a number.")
        return value

    @field_validator("night_from", "night_to")
    @classmethod
    def _whole_minutes(cls, value: time) -> time:
        if value.tzinfo is not None:
            raise ValueError("Night hours must not have a time zone.")
        if value.second != 0 or value.microsecond != 0:
            raise ValueError("Night hours only use hours and minutes.")
        return value

    @model_validator(mode="after")
    def _different_night_hours(self) -> ProtectionSettings:
        if self.night_from == self.night_to:
            raise ValueError("Night hours must start and end at different times.")
        return self


class Rotation(StrEnum):
    """How far the display page turns its image."""

    NONE = "none"
    RIGHT = "right"
    LEFT = "left"
    HALF = "half"


class PosterLanguage(StrEnum):
    """The language of titles and posters fetched from TMDB."""

    ENGLISH = "en-CA"
    FRENCH = "fr-CA"


class ScreenSettings(BaseModel):
    """The settings page for the display image."""

    model_config = ConfigDict(frozen=True)

    rotation: Rotation = Rotation.NONE


class LanguageSettings(BaseModel):
    """The settings page for the language of posters."""

    model_config = ConfigDict(frozen=True)

    posters: PosterLanguage = PosterLanguage.ENGLISH


class PlayersSettings(BaseModel):
    """The settings page for the players to follow."""

    model_config = ConfigDict(frozen=True)

    followed: tuple[StrictStr, ...] | None = None
    names: dict[StrictStr, StrictStr] = Field(default_factory=dict)

    @field_validator("followed")
    @classmethod
    def _players_once_and_at_most(cls, value: tuple[str, ...] | None) -> tuple[str, ...] | None:
        if value is None:
            return None
        if len(value) > MAX_FOLLOWED_PLAYERS:
            raise ValueError("At most 100 players can be followed.")
        if len(set(value)) != len(value):
            raise ValueError("Followed players must not repeat.")
        return value


class SetupSettings(BaseModel):
    """The settings page for the first setup."""

    model_config = ConfigDict(frozen=True)

    done: StrictBool = False


class PinSettings(BaseModel):
    """The saved salt and scrypt hash of the PIN."""

    model_config = ConfigDict(frozen=True)

    salt: str
    hash: str


class Settings(BaseModel):
    """Every page of settings."""

    model_config = ConfigDict(frozen=True)

    idle: IdleSettings = IdleSettings()
    playing: PlayingSettings = PlayingSettings()
    protection: ProtectionSettings = ProtectionSettings()
    screen: ScreenSettings = ScreenSettings()
    language: LanguageSettings = LanguageSettings()
    players: PlayersSettings = PlayersSettings()
    setup: SetupSettings = SetupSettings()


class SettingsStore:
    """Load and save settings pages in the database."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    @property
    def settings(self) -> Settings:
        """Return every page, using defaults for missing or unreadable pages."""
        return Settings(
            idle=self._load_page(IDLE_PAGE, IdleSettings),
            playing=self._load_page(PLAYING_PAGE, PlayingSettings),
            protection=self._load_page(PROTECTION_PAGE, ProtectionSettings),
            screen=self._load_page(SCREEN_PAGE, ScreenSettings),
            language=self._load_page(LANGUAGE_PAGE, LanguageSettings),
            players=self._load_page(PLAYERS_PAGE, PlayersSettings),
            setup=self._load_page(SETUP_PAGE, SetupSettings),
        )

    def _load_page(self, page: str, model: type[PageT]) -> PageT:
        row = self._connection.execute(
            "SELECT value FROM settings WHERE page = ?", (page,)
        ).fetchone()
        if row is None:
            return model()
        try:
            return model.model_validate_json(row[0])
        except (TypeError, ValueError) as error:
            _LOGGER.warning("The saved %s settings could not be read: %s", page, error)
            return model()

    def _save_page(self, page: str, value: BaseModel) -> None:
        self._connection.execute(
            "INSERT INTO settings (page, value) VALUES (?, ?) "
            "ON CONFLICT(page) DO UPDATE SET value = excluded.value",
            (page, value.model_dump_json()),
        )

    def save_idle(self, idle: IdleSettings) -> None:
        """Save the whole idle page."""
        self._save_page(IDLE_PAGE, idle)

    def save_playing(self, playing: PlayingSettings) -> None:
        """Save the whole playing page."""
        self._save_page(PLAYING_PAGE, playing)

    def save_protection(self, protection: ProtectionSettings) -> None:
        """Save the whole protection page."""
        self._save_page(PROTECTION_PAGE, protection)

    def save_screen(self, screen: ScreenSettings) -> None:
        """Save the whole screen page."""
        self._save_page(SCREEN_PAGE, screen)

    def save_language(self, language: LanguageSettings) -> None:
        """Save the whole language page."""
        self._save_page(LANGUAGE_PAGE, language)

    def save_players(self, players: PlayersSettings) -> None:
        """Save the whole players page."""
        self._save_page(PLAYERS_PAGE, players)

    def save_setup(self, setup: SetupSettings) -> None:
        """Save the whole setup page."""
        self._save_page(SETUP_PAGE, setup)

    def load_pin(self) -> PinSettings | None:
        """Return the saved PIN hash, or None when there is no PIN."""
        row = self._connection.execute(
            "SELECT value FROM settings WHERE page = ?", (PIN_PAGE,)
        ).fetchone()
        if row is None or not isinstance(row[0], str):
            return None
        try:
            return PinSettings.model_validate_json(row[0])
        except (TypeError, ValueError):
            _LOGGER.warning("The saved PIN could not be read.")
            return None

    def save_pin(self, pin: PinSettings) -> None:
        """Save the salted PIN hash."""
        self._save_page(PIN_PAGE, pin)

    def remove_pin(self) -> None:
        """Remove the saved PIN."""
        self._connection.execute("DELETE FROM settings WHERE page = ?", (PIN_PAGE,))
