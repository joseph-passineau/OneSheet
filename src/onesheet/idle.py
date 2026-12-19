"""Choose which idle posters are allowed, and which one comes next."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from random import Random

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

PosterKey = tuple[IdleKind, TitleKind, int]
TitleKey = tuple[TitleKind, int]
Available = Mapping[IdleKind, Mapping[PosterKey, "IdlePoster"]]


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


def _poster_key(poster: IdlePoster) -> PosterKey:
    return (poster.kind, poster.title.kind, poster.title.tmdb_id)


def _title_key(poster: IdlePoster) -> TitleKey:
    return (poster.title.kind, poster.title.tmdb_id)


PosterSource = Mapping[IdleKind, Sequence[IdlePoster]] | Sequence[IdlePoster]


def _group_posters(posters: PosterSource) -> dict[IdleKind, list[IdlePoster]]:
    grouped: dict[IdleKind, list[IdlePoster]] = {}
    if isinstance(posters, Mapping):
        items = [(kind, poster) for kind, group in posters.items() for poster in group]
    else:
        items = [(poster.kind, poster) for poster in posters]
    for kind, poster in items:
        group = grouped.setdefault(kind, [])
        if all(_poster_key(existing) != _poster_key(poster) for existing in group):
            group.append(poster)
    return grouped


class IdleRotation:
    """Alternate kinds and shuffle each kind without repeats within a pass."""

    def __init__(self, random_source: Random) -> None:
        self._random = random_source
        self._current: IdlePoster | None = None
        self._shown_at: datetime | None = None
        self._last_kind: IdleKind | None = None
        self._last_title: TitleKey | None = None
        self._remaining: dict[IdleKind, list[IdlePoster]] = {}
        self._seen: dict[IdleKind, set[PosterKey]] = {}

    def pause(self) -> None:
        """Forget the current poster so the next choice is a new one."""
        self._current = None
        self._shown_at = None

    def _available(
        self, grouped: Mapping[IdleKind, Sequence[IdlePoster]]
    ) -> dict[IdleKind, dict[PosterKey, IdlePoster]]:
        available = {
            kind: {_poster_key(poster): poster for poster in posters}
            for kind, posters in grouped.items()
        }
        for kind in list(self._remaining):
            if kind not in available:
                self._remaining.pop(kind, None)
                self._seen.pop(kind, None)
        for kind, by_key in available.items():
            remaining: list[IdlePoster] = []
            remaining_keys: set[PosterKey] = set()
            for stale in self._remaining.get(kind, []):
                key = _poster_key(stale)
                if key in by_key and key not in remaining_keys:
                    remaining.append(by_key[key])
                    remaining_keys.add(key)
            seen = {key for key in self._seen.get(kind, set()) if key in by_key}
            for key, poster in by_key.items():
                if key not in remaining_keys and key not in seen:
                    position = self._random.randint(0, len(remaining))
                    remaining.insert(position, poster)
                    remaining_keys.add(key)
            self._remaining[kind] = remaining
            self._seen[kind] = seen
        return available

    def _next_kind(self, kinds: list[IdleKind]) -> IdleKind:
        if self._last_kind in kinds:
            index = kinds.index(self._last_kind)
            return kinds[(index + 1) % len(kinds)]
        return kinds[0]

    def _kind_has_other_title(self, kind: IdleKind, available: Available) -> bool:
        if self._last_title is None:
            return True
        bag = self._remaining[kind]
        candidates = bag if bag else available[kind].values()
        return any(_title_key(poster) != self._last_title for poster in candidates)

    def _refill(self, kind: IdleKind, available: Available) -> list[IdlePoster]:
        self._seen[kind] = set()
        bag = list(available[kind].values())
        self._random.shuffle(bag)
        self._remaining[kind] = bag
        return bag

    def _bag(self, kind: IdleKind, available: Available) -> list[IdlePoster]:
        bag = self._remaining[kind]
        return bag if bag else self._refill(kind, available)

    def _avoid_last(
        self,
        bag: list[IdlePoster],
        avoid_title: TitleKey | None = None,
    ) -> None:
        for banned in (
            (self._last_title, avoid_title),
            (self._last_title,),
        ):
            for index, poster in enumerate(bag):
                if _title_key(poster) not in banned:
                    bag[0], bag[index] = bag[index], bag[0]
                    return

    def _next_forced_title(self, kind: IdleKind, available: Available) -> TitleKey | None:
        kinds = list(available)
        if kind not in kinds:
            return None
        next_kind = kinds[(kinds.index(kind) + 1) % len(kinds)]
        next_bag = self._remaining[next_kind]
        if next_kind != kind and len(next_bag) == 1:
            return _title_key(next_bag[0])
        return None

    def _choose(self, kind: IdleKind, now: datetime, available: Available) -> IdlePoster:
        bag = self._bag(kind, available)
        self._avoid_last(bag, self._next_forced_title(kind, available))
        poster = bag.pop(0)
        key = _poster_key(poster)
        self._seen.setdefault(kind, set()).add(key)
        self._last_kind = kind
        self._last_title = _title_key(poster)
        self._current = poster
        self._shown_at = now
        return poster

    def _choose_kind(self, kinds: list[IdleKind], available: Available) -> IdleKind:
        kind = self._next_kind(kinds)
        start = kinds.index(kind)
        for offset in range(len(kinds)):
            following = kinds[(start + offset) % len(kinds)]
            if self._kind_has_other_title(following, available):
                return following
        if self._last_title is not None and self._any_other_title(available):
            self._refill(kind, available)
        return kind

    def current(
        self,
        posters: PosterSource,
        time_per_poster: timedelta,
        now: datetime,
    ) -> IdlePoster | None:
        """Return the poster to show at now, changing it when its time has passed."""
        available = self._available(_group_posters(posters))
        kinds = list(available)
        if not kinds:
            self._current = None
            self._shown_at = None
            return None
        if self._current is not None:
            key = _poster_key(self._current)
            by_key = available.get(self._current.kind)
            if by_key is not None and key in by_key:
                self._current = by_key[key]
                if self._shown_at is not None and now - self._shown_at < time_per_poster:
                    return self._current
            else:
                self._current = None
                self._shown_at = None
        kind = self._choose_kind(kinds, available)
        return self._choose(kind, now, available)

    def _any_other_title(self, available: Available) -> bool:
        return any(
            _title_key(poster) != self._last_title
            for by_key in available.values()
            for poster in by_key.values()
        )
