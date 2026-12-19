"""Choose which idle poster comes next."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from random import Random

from onesheet.idle import IdlePoster, TitleKey
from onesheet.settings import IdleKind
from onesheet.titles import TitleKind

PosterKey = tuple[IdleKind, TitleKind, int]
Available = Mapping[IdleKind, Mapping[PosterKey, "IdlePoster"]]
PosterSource = Mapping[IdleKind, Sequence[IdlePoster]] | Sequence[IdlePoster]


def _poster_key(poster: IdlePoster) -> PosterKey:
    return (poster.kind, poster.title.kind, poster.title.tmdb_id)


def _title_key(poster: IdlePoster) -> TitleKey:
    return (poster.title.kind, poster.title.tmdb_id)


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
