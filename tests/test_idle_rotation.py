"""Tests for choosing the next idle poster and alternating kinds."""

from __future__ import annotations

from datetime import datetime, timedelta
from random import Random

import pytest
from idle_helpers import START, make_poster, make_title

from onesheet.idle import IdlePoster
from onesheet.idle_rotation import IdleRotation
from onesheet.settings import IdleKind
from onesheet.titles import TitleKind

PREVIOUSLY_SHOWN = IdleKind.PREVIOUSLY_SHOWN
COMING_SOON = IdleKind.COMING_SOON
JUST_RELEASED = IdleKind.JUST_RELEASED
FOUR_POSTERS = 4


def _posters(kind: IdleKind, count: int, first_id: int = 100) -> list[IdlePoster]:
    return [
        make_poster(make_title(first_id + index, f"Film {first_id + index}"), kind)
        for index in range(count)
    ]


@pytest.mark.parametrize("seconds", [30, 60, 300, 900])
def test_the_poster_changes_when_its_time_has_passed(seconds: int) -> None:
    rotation = IdleRotation(Random(1))
    posters = _posters(PREVIOUSLY_SHOWN, 2)
    duration = timedelta(seconds=seconds)
    first = rotation.current(posters, duration, START)
    assert first is not None
    before = START + duration - timedelta(seconds=1)
    assert rotation.current(posters, duration, before) == first
    after = rotation.current(posters, duration, START + duration)
    assert after is not None
    assert after != first


def test_it_alternates_between_kinds_that_have_posters() -> None:
    rotation = IdleRotation(Random(2))
    first_kind = _posters(PREVIOUSLY_SHOWN, 2)
    second_kind = _posters(COMING_SOON, 3, first_id=200)
    empty_kind: list[IdlePoster] = []
    posters = {
        JUST_RELEASED: empty_kind,
        PREVIOUSLY_SHOWN: first_kind,
        COMING_SOON: second_kind,
    }
    duration = timedelta(minutes=1)
    kinds: list[IdleKind] = []
    now = START
    chosen = rotation.current(posters, duration, now)
    assert chosen is not None
    kinds.append(chosen.kind)
    for step in range(1, 10):
        now = START + duration * step
        chosen = rotation.current(posters, duration, now)
        assert chosen is not None
        kinds.append(chosen.kind)
    assert kinds == [PREVIOUSLY_SHOWN, COMING_SOON] * 5


def test_each_kind_is_shuffled_without_repeats_until_all_were_shown() -> None:
    rotation = IdleRotation(Random(3))
    posters = {PREVIOUSLY_SHOWN: _posters(PREVIOUSLY_SHOWN, FOUR_POSTERS)}
    duration = timedelta(minutes=1)
    shown: list[IdlePoster] = []
    for step in range(10):
        chosen = rotation.current(posters, duration, START + duration * step)
        assert chosen is not None
        shown.append(chosen)
    for start in (0, FOUR_POSTERS):
        cycle = shown[start : start + FOUR_POSTERS]
        assert {poster.title.tmdb_id for poster in cycle} == {
            poster.title.tmdb_id for poster in posters[PREVIOUSLY_SHOWN]
        }
    for previous, current in zip(shown, shown[1:], strict=False):
        assert previous != current


def test_the_same_seed_gives_the_same_order_and_another_seed_can_differ() -> None:
    posters = {PREVIOUSLY_SHOWN: _posters(PREVIOUSLY_SHOWN, FOUR_POSTERS)}
    duration = timedelta(minutes=1)
    now = START + duration

    def run(seed: int) -> list[int]:
        rotation = IdleRotation(Random(seed))
        rotation.current(posters, duration, START)
        chosen = rotation.current(posters, duration, now)
        assert chosen is not None
        return [chosen.title.tmdb_id]

    assert run(9) == run(9)
    first_cycle: list[int] = []
    rotation = IdleRotation(Random(9))
    for step in range(FOUR_POSTERS):
        chosen = rotation.current(posters, duration, START + duration * step)
        assert chosen is not None
        first_cycle.append(chosen.title.tmdb_id)
    assert len(set(first_cycle)) == FOUR_POSTERS


def test_two_seeds_can_give_different_first_passes() -> None:
    posters = {PREVIOUSLY_SHOWN: _posters(PREVIOUSLY_SHOWN, FOUR_POSTERS)}
    duration = timedelta(minutes=1)
    received = tuple(poster.title.tmdb_id for poster in posters[PREVIOUSLY_SHOWN])

    def first_pass(seed: int) -> tuple[int, ...]:
        rotation = IdleRotation(Random(seed))
        order: list[int] = []
        for step in range(FOUR_POSTERS):
            chosen = rotation.current(posters, duration, START + duration * step)
            assert chosen is not None
            order.append(chosen.title.tmdb_id)
        return tuple(order)

    orders = {first_pass(seed) for seed in range(20)}
    assert len(orders) > 1
    assert any(order != received for order in orders)


def test_posters_added_later_are_inserted_at_random_positions() -> None:
    duration = timedelta(minutes=1)
    initial = _posters(PREVIOUSLY_SHOWN, 3)
    added = [
        make_poster(make_title(200, "New Film"), PREVIOUSLY_SHOWN),
        make_poster(make_title(201, "Another New Film"), PREVIOUSLY_SHOWN),
    ]
    old_ids = {poster.title.tmdb_id for poster in initial}

    def later_pass(seed: int) -> tuple[int, ...]:
        rotation = IdleRotation(Random(seed))
        first = rotation.current({PREVIOUSLY_SHOWN: initial}, duration, START)
        assert first is not None
        everything = [poster for poster in initial if poster != first] + added
        order: list[int] = []
        for step in range(1, 5):
            chosen = rotation.current(
                {PREVIOUSLY_SHOWN: everything}, duration, START + duration * step
            )
            assert chosen is not None
            order.append(chosen.title.tmdb_id)
        return tuple(order)

    orders = {later_pass(seed) for seed in range(20)}
    assert any(set(order[:2]) - old_ids for order in orders)


def _title_id(poster: IdlePoster) -> tuple[TitleKind, int]:
    return (poster.title.kind, poster.title.tmdb_id)


def test_a_film_does_not_follow_itself_across_kinds_for_200_changes() -> None:
    rotation = IdleRotation(Random(20261218))
    films = [make_title(100 + index, f"Film {index}") for index in range(3)]
    posters = {
        PREVIOUSLY_SHOWN: [make_poster(film, PREVIOUSLY_SHOWN) for film in films],
        JUST_RELEASED: [make_poster(film, JUST_RELEASED) for film in films],
    }
    duration = timedelta(minutes=1)
    sequence: list[IdlePoster] = []
    for step in range(201):
        chosen = rotation.current(posters, duration, START + duration * step)
        assert chosen is not None
        sequence.append(chosen)
    for previous_poster, current_poster in zip(sequence, sequence[1:], strict=False):
        assert _title_id(previous_poster) != _title_id(current_poster)


def test_a_kind_with_only_the_last_film_is_skipped_for_the_following_kind() -> None:
    rotation = IdleRotation(Random(7))
    film_a = make_title(100, "Film A")
    film_b = make_title(101, "Film B")
    posters = {
        PREVIOUSLY_SHOWN: [make_poster(film_a, PREVIOUSLY_SHOWN)],
        JUST_RELEASED: [make_poster(film_a, JUST_RELEASED)],
        COMING_SOON: [make_poster(film_b, COMING_SOON)],
    }
    duration = timedelta(minutes=1)
    first = rotation.current(posters, duration, START)
    second = rotation.current(posters, duration, START + duration)
    third = rotation.current(posters, duration, START + duration * 2)
    assert first is not None and second is not None and third is not None
    assert (first.kind, _title_id(first)) == (PREVIOUSLY_SHOWN, (film_a.kind, 100))
    assert (second.kind, _title_id(second)) == (COMING_SOON, (film_b.kind, 101))
    assert (third.kind, _title_id(third)) == (PREVIOUSLY_SHOWN, (film_a.kind, 100))


def test_a_film_may_follow_itself_when_no_other_film_exists() -> None:
    rotation = IdleRotation(Random(8))
    film = make_title(100, "Only Film")
    posters = {
        PREVIOUSLY_SHOWN: [make_poster(film, PREVIOUSLY_SHOWN)],
        JUST_RELEASED: [make_poster(film, JUST_RELEASED)],
    }
    duration = timedelta(minutes=1)
    first = rotation.current(posters, duration, START)
    second = rotation.current(posters, duration, START + duration)
    assert first is not None and second is not None
    assert _title_id(first) == _title_id(second)


def test_a_single_poster_repeats_only_when_it_is_the_only_one() -> None:
    rotation = IdleRotation(Random(4))
    single = _posters(PREVIOUSLY_SHOWN, 1)
    posters = {PREVIOUSLY_SHOWN: single}
    duration = timedelta(minutes=1)
    first = rotation.current(posters, duration, START)
    second = rotation.current(posters, duration, START + duration)
    assert first == second == single[0]

    many = {PREVIOUSLY_SHOWN: _posters(PREVIOUSLY_SHOWN, 2)}
    many_rotation = IdleRotation(Random(4))
    first = many_rotation.current(many, duration, START)
    second = many_rotation.current(many, duration, START + duration)
    assert first is not None and second is not None
    assert first != second


def test_a_poster_no_longer_available_is_replaced_at_once() -> None:
    rotation = IdleRotation(Random(5))
    posters = _posters(PREVIOUSLY_SHOWN, 2)
    duration = timedelta(minutes=5)
    first = rotation.current(posters, duration, START)
    assert first is not None
    remaining = [poster for poster in posters if poster != first]
    replacement = rotation.current(remaining, duration, START + timedelta(seconds=1))
    assert replacement is not None
    assert replacement != first
    assert replacement in remaining


def test_pause_makes_the_rotation_start_with_a_new_poster() -> None:
    rotation = IdleRotation(Random(6))
    posters = {PREVIOUSLY_SHOWN: _posters(PREVIOUSLY_SHOWN, 3)}
    duration = timedelta(minutes=5)
    first = rotation.current(posters, duration, START)
    assert first is not None
    rotation.pause()
    second = rotation.current(posters, duration, START + timedelta(seconds=1))
    assert second is not None
    assert second != first
    assert (
        rotation.current(
            posters, duration, START + timedelta(seconds=1) + duration - timedelta(seconds=1)
        )
        == second
    )


def test_an_evening_of_one_hundred_changes_with_a_fixed_seed() -> None:
    rotation = IdleRotation(Random(20261218))
    previous = _posters(PREVIOUSLY_SHOWN, 5)
    coming = _posters(COMING_SOON, 4, first_id=200)
    just = _posters(JUST_RELEASED, 3, first_id=300)
    posters = {
        PREVIOUSLY_SHOWN: previous,
        COMING_SOON: coming,
        JUST_RELEASED: just,
    }
    by_kind = {kind: group for kind, group in posters.items()}
    all_keys = {
        (poster.kind, poster.title.tmdb_id) for group in posters.values() for poster in group
    }
    duration = timedelta(minutes=1)
    chosen_at: dict[IdleKind, list[int]] = {kind: [] for kind in posters}
    sequence: list[IdlePoster] = []
    for step in range(101):
        now: datetime = START + duration * step
        chosen = rotation.current(posters, duration, now)
        assert chosen is not None
        sequence.append(chosen)
        chosen_at[chosen.kind].append(chosen.title.tmdb_id)
    for previous_poster, current_poster in zip(sequence, sequence[1:], strict=False):
        assert previous_poster != current_poster
    for position in range(1, len(sequence)):
        expected_kind = list(posters)[position % len(posters)]
        assert sequence[position].kind is expected_kind
    for kind, ids in chosen_at.items():
        cycle_size = len(by_kind[kind])
        for start in range(0, len(ids) - cycle_size + 1, cycle_size):
            assert len(set(ids[start : start + cycle_size])) == cycle_size
    assert {(poster.kind, poster.title.tmdb_id) for poster in sequence} == all_keys
