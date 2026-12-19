"""Choose which idle posters are allowed."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from onesheet.dates import local_date
from onesheet.history import HistoryTitle
from onesheet.rating import is_allowed
from onesheet.settings import IdleKind, IdleSettings
from onesheet.titles import Title, TitleKind

PREVIOUSLY_SHOWN = IdleKind.PREVIOUSLY_SHOWN
COMING_SOON = IdleKind.COMING_SOON
JUST_RELEASED = IdleKind.JUST_RELEASED
POSTER_LIMIT = 20
COMING_SOON_DAYS = 90
JUST_RELEASED_DAYS = 60

TitleKey = tuple[TitleKind, int]


@dataclass(frozen=True)
class IdlePoster:
    """One poster to show while nothing is playing."""

    kind: IdleKind
    title: Title
    date: date


@dataclass(frozen=True)
class IdleLists:
    """Title details and ordered lists available for idle posters."""

    coming_soon: Sequence[Title] = field(default_factory=tuple)
    just_released: Sequence[Title] = field(default_factory=tuple)
    details: Mapping[tuple[TitleKind, int], Title] = field(default_factory=dict)


def _has_poster(title: Title) -> bool:
    return bool(title.poster_path and title.poster_path.strip())


def _allowed(title: Title, settings: IdleSettings) -> bool:
    return _has_poster(title) and is_allowed(title.certification, settings.rating_limit)


def _details_lookup(lists: IdleLists) -> dict[tuple[TitleKind, int], Title]:
    details = dict(lists.details)
    for title in (*lists.coming_soon, *lists.just_released):
        details.setdefault((title.kind, title.tmdb_id), title)
    return details


def _previously_shown(
    history_titles: Sequence[HistoryTitle],
    details: Mapping[tuple[TitleKind, int], Title],
    settings: IdleSettings,
    now: datetime,
) -> list[IdlePoster]:
    posters: list[IdlePoster] = []
    for item in history_titles:
        title = details.get((item.kind, item.tmdb_id))
        if title is None or not _allowed(title, settings):
            continue
        posters.append(IdlePoster(PREVIOUSLY_SHOWN, title, local_date(item.last_played, now)))
    return posters


def _released(
    kind: IdleKind,
    titles: Sequence[Title],
    settings: IdleSettings,
    first: date,
    last: date,
) -> list[IdlePoster]:
    posters: list[IdlePoster] = []
    seen: set[TitleKey] = set()
    for title in titles:
        key = (title.kind, title.tmdb_id)
        if key in seen:
            continue
        seen.add(key)
        release = title.release_date
        if release is None or not first <= release <= last:
            continue
        if not _allowed(title, settings):
            continue
        posters.append(IdlePoster(kind, title, release))
        if len(posters) == POSTER_LIMIT:
            break
    return posters


def idle_posters(
    settings: IdleSettings,
    history_titles: Sequence[HistoryTitle],
    lists: IdleLists,
    now: datetime,
) -> dict[IdleKind, list[IdlePoster]]:
    """Return the allowed posters for each chosen kind."""
    today = now.date()
    details = _details_lookup(lists)
    result: dict[IdleKind, list[IdlePoster]] = {kind: [] for kind in settings.kinds}
    if PREVIOUSLY_SHOWN in result:
        result[PREVIOUSLY_SHOWN] = _previously_shown(history_titles, details, settings, now)
    if COMING_SOON in result:
        first = today + timedelta(days=1)
        last = today + timedelta(days=COMING_SOON_DAYS)
        candidates = (*lists.coming_soon, *lists.just_released)
        result[COMING_SOON] = _released(COMING_SOON, candidates, settings, first, last)
    if JUST_RELEASED in result:
        first = today - timedelta(days=JUST_RELEASED_DAYS)
        candidates = (*lists.just_released, *lists.coming_soon)
        result[JUST_RELEASED] = _released(JUST_RELEASED, candidates, settings, first, today)
    return result
