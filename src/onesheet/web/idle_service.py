"""Connect the idle updater, history hook and engine's idle posters."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Mapping
from datetime import date, datetime

from onesheet.engine import Engine, EngineState
from onesheet.history import History
from onesheet.idle import IdleLists, IdlePoster, idle_posters
from onesheet.idle_rotation import PosterSource
from onesheet.idle_updater import IdleUpdater
from onesheet.now_playing import Choice, ManualPick, MatchedPlayback
from onesheet.play_counter import Play, PlayCounter
from onesheet.poster_keeper import PosterKeeper
from onesheet.poster_store import PosterStore
from onesheet.runner import Clock, Runner
from onesheet.settings import SettingsStore
from onesheet.titles import Title, TitleKind

_LOGGER = logging.getLogger(__name__)


def _choice_title(choice: Choice) -> Title | None:
    if isinstance(choice, (ManualPick, MatchedPlayback)):
        return choice.title
    return None


class IdleService:
    """Connect the idle updater, history hook and engine's idle posters."""

    def __init__(
        self,
        engine: Engine,
        history: History,
        settings_store: SettingsStore,
        clock: Clock,
    ) -> None:
        self.engine = engine
        self.history = history
        self.settings_store = settings_store
        self.clock = clock
        self.play_counter: PlayCounter | None = None
        self.runner: Runner | None = None
        self.updater: IdleUpdater | None = None
        self.poster_store: PosterStore | None = None
        self.poster_keeper: PosterKeeper | None = None
        self.posters: PosterSource = {}
        self.playing_title: Title | None = None
        self.setup_done = True
        self._playing_key: tuple[TitleKind, int] | None = None
        self._applied_date: date | None = None
        self._pending_plays: list[Play] = []

    def _stored_posters(self, posters: PosterSource) -> PosterSource:
        store = self.poster_store
        if store is None:
            return posters

        def keep(poster: IdlePoster) -> bool:
            path = poster.title.poster_path
            return path is not None and store.has(path)

        if isinstance(posters, Mapping):
            return {
                kind: [poster for poster in group if keep(poster)]
                for kind, group in posters.items()
            }
        return [poster for poster in posters if keep(poster)]

    def _notify_watchers(self) -> None:
        if self.poster_keeper is not None:
            self.poster_keeper.notify_change()
        if self.runner is not None:
            self.runner.notify_change()

    def apply(self, lists: IdleLists) -> None:
        now = self.clock()
        settings = self.settings_store.settings
        self.setup_done = settings.setup.done
        if not self.setup_done:
            self.posters = {}
            self.engine.set_idle({}, settings)
            self._applied_date = now.date()
            self._notify_watchers()
            return
        posters = idle_posters(settings.idle, self.history.titles(), lists, now)
        self.posters = posters
        self.engine.set_idle(self._stored_posters(posters), settings)
        self._applied_date = now.date()
        self._notify_watchers()

    def poster_arrived(self, _path: str) -> None:
        try:
            settings = self.settings_store.settings
            self.setup_done = settings.setup.done
            if not self.setup_done:
                self.posters = {}
                self.engine.set_idle({}, settings)
                return
            self.engine.set_idle(self._stored_posters(self.posters), settings)
        except sqlite3.OperationalError as error:
            _LOGGER.warning("Could not apply an arrived poster: %s", error)
            return
        if self.runner is not None:
            self.runner.notify_change()

    def refresh(self) -> None:
        if self.updater is None:
            return
        try:
            self.apply(self.updater.current_lists())
        except sqlite3.OperationalError as error:
            _LOGGER.warning("Could not refresh idle posters from the database: %s", error)

    def _save_pending_plays(self) -> bool:
        while self._pending_plays:
            play = self._pending_plays[0]
            try:
                self.history.save(play)
            except sqlite3.OperationalError as error:
                _LOGGER.warning("Could not save a play; will try again later: %s", error)
                return False
            _LOGGER.info("Saved play %r", play)
            self._pending_plays.pop(0)
        return True

    def _clear_playing_for_setup(self) -> None:
        changed = self._playing_key is not None
        self._playing_key = None
        self.playing_title = None
        if changed and self.poster_keeper is not None:
            self.poster_keeper.notify_change()

    def _set_playing_title(self, choice: Choice) -> None:
        title = _choice_title(choice)
        key = (title.kind, title.tmdb_id) if title is not None else None
        self.playing_title = title
        if key != self._playing_key:
            self._playing_key = key
            if self.poster_keeper is not None:
                self.poster_keeper.notify_change()

    def _save_play(self, choice: Choice, now: datetime, player_name: str | None) -> bool:
        if self.play_counter is None:
            return False
        play = self.play_counter.update(choice, now, player_name=player_name)
        if play is not None:
            self._pending_plays.append(play)
        return bool(self._pending_plays) and self._save_pending_plays()

    def on_state(self, state: EngineState, now: datetime) -> None:
        if not self.setup_done:
            self._clear_playing_for_setup()
            return
        if self.updater is not None and self._applied_date != now.date():
            self.refresh()
        self._set_playing_title(state.choice)
        if not self._save_play(state.choice, now, state.player_name):
            return
        self.refresh()
        if self.updater is not None:
            self.updater.notify_change()
