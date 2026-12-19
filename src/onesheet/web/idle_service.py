"""Connect the idle updater, history hook and engine's idle posters."""

from __future__ import annotations

import logging
import sqlite3
from datetime import date, datetime

from onesheet.engine import Engine, EngineState
from onesheet.history import History
from onesheet.idle import IdleLists, idle_posters
from onesheet.idle_updater import IdleUpdater
from onesheet.play_counter import Play, PlayCounter
from onesheet.runner import Clock, Runner
from onesheet.settings import SettingsStore

_LOGGER = logging.getLogger(__name__)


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
        self._applied_date: date | None = None
        self._pending_plays: list[Play] = []

    def apply(self, lists: IdleLists) -> None:
        now = self.clock()
        idle_settings = self.settings_store.settings.idle
        posters = idle_posters(idle_settings, self.history.titles(), lists, now)
        self.engine.set_idle(posters, idle_settings)
        self._applied_date = now.date()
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

    def on_state(self, state: EngineState, now: datetime) -> None:
        if self.updater is not None and self._applied_date != now.date():
            self.refresh()
        if self.play_counter is None:
            return
        play = self.play_counter.update(state.choice, now, player_name=state.player_name)
        if play is not None:
            self._pending_plays.append(play)
        if not self._pending_plays or not self._save_pending_plays():
            return
        self.refresh()
        if self.updater is not None:
            self.updater.notify_change()
