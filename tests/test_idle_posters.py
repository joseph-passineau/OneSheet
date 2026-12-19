"""Tests for which idle posters are allowed."""

from __future__ import annotations

from datetime import timedelta

import pytest
from idle_helpers import START, TODAY, make_history, make_title, release

from onesheet.idle import IdleLists, idle_posters
from onesheet.settings import IdleKind, IdleSettings, RatingLimit
from onesheet.titles import TitleKind

PREVIOUSLY_SHOWN = IdleKind.PREVIOUSLY_SHOWN
COMING_SOON = IdleKind.COMING_SOON
JUST_RELEASED = IdleKind.JUST_RELEASED
POSTER_LIMIT = 20


def _settings(
    kinds: tuple[IdleKind, ...] = (PREVIOUSLY_SHOWN, COMING_SOON, JUST_RELEASED),
    rating_limit: RatingLimit = RatingLimit.ANY,
) -> IdleSettings:
    return IdleSettings(kinds=kinds, rating_limit=rating_limit)


def test_only_chosen_kinds_are_returned() -> None:
    title = make_title(release=release(10))
    history = [make_history(title, last_played=START)]
    lists = IdleLists(coming_soon=[title], just_released=[title], details={})
    posters = idle_posters(_settings(kinds=(COMING_SOON,)), history, lists, START)

    assert list(posters) == [COMING_SOON]
    assert [poster.title.tmdb_id for poster in posters[COMING_SOON]] == [title.tmdb_id]
    assert idle_posters(_settings(kinds=()), history, lists, START) == {}


def test_previously_shown_keeps_every_history_title_in_order() -> None:
    titles = [make_title(100 + index, f"Film {index}") for index in range(25)]
    entries = [
        make_history(title, last_played=START - timedelta(days=index))
        for index, title in enumerate(titles)
    ]
    details = {(title.kind, title.tmdb_id): title for title in titles}
    lists = IdleLists(details=details)

    posters = idle_posters(_settings(kinds=(PREVIOUSLY_SHOWN,)), entries, lists, START)[
        PREVIOUSLY_SHOWN
    ]

    assert [poster.title.tmdb_id for poster in posters] == [title.tmdb_id for title in titles]
    assert all(poster.kind is PREVIOUSLY_SHOWN for poster in posters)
    assert posters[0].date == TODAY
    assert posters[1].date == release(-1)


@pytest.mark.parametrize(
    ("limit", "allowed_ids"),
    [
        (RatingLimit.G, {10}),
        (RatingLimit.PG, {10, 11}),
        (RatingLimit.PG13, {10, 11, 12}),
        (RatingLimit.R, {10, 11, 12, 13}),
        (RatingLimit.ANY, {10, 11, 12, 13, 14, 15}),
    ],
)
def test_each_rating_limit_applies_to_all_three_kinds(
    limit: RatingLimit, allowed_ids: set[int]
) -> None:
    certifications = ["G", "PG", "14+", "R", "NC-17", None]
    history_titles = [10 + index for index in range(len(certifications))]
    future = [
        make_title(10 + index, f"Future {index}", certification=cert, release=release(10))
        for index, cert in enumerate(certifications)
    ]
    past = [
        make_title(10 + index, f"Past {index}", certification=cert, release=release(-1))
        for index, cert in enumerate(certifications)
    ]
    history = [make_history(title) for title in past]
    details = {(title.kind, title.tmdb_id): title for title in future + past}
    lists = IdleLists(coming_soon=future, just_released=past, details=details)

    posters = idle_posters(_settings(rating_limit=limit), history, lists, START)

    assert [p.title.tmdb_id for p in posters[PREVIOUSLY_SHOWN]] == [
        item for item in history_titles if item in allowed_ids
    ]
    assert {p.title.tmdb_id for p in posters[COMING_SOON]} == allowed_ids
    assert {p.title.tmdb_id for p in posters[JUST_RELEASED]} == allowed_ids


def test_a_title_without_a_poster_is_left_out_of_all_three_kinds() -> None:
    title = make_title(20, "No Poster History", poster=None, certification="G")
    future = make_title(10, "Future", release=release(5), certification="G")
    past = make_title(11, "Past", release=release(0), certification="G")
    future_without_poster = make_title(
        12, "No Poster", release=release(5), certification="G", poster="   "
    )
    past_without_poster = make_title(
        13, "No Poster Past", release=release(0), certification="G", poster=None
    )
    history = [make_history(title)]
    details = {
        (title.kind, title.tmdb_id): title,
        (future.kind, future.tmdb_id): future,
        (past.kind, past.tmdb_id): past,
        (future_without_poster.kind, future_without_poster.tmdb_id): future_without_poster,
        (past_without_poster.kind, past_without_poster.tmdb_id): past_without_poster,
    }
    lists = IdleLists(
        coming_soon=[future, future_without_poster],
        just_released=[past, past_without_poster],
        details=details,
    )
    posters = idle_posters(_settings(rating_limit=RatingLimit.ANY), history, lists, START)

    assert posters[PREVIOUSLY_SHOWN] == []
    assert [p.title.tmdb_id for p in posters[COMING_SOON]] == [future.tmdb_id]
    assert [p.title.tmdb_id for p in posters[JUST_RELEASED]] == [past.tmdb_id]


def test_a_film_changes_kind_on_its_release_day_and_uses_date_limits() -> None:
    offsets = [-61, -60, -1, 0, 1, 90, 91]
    titles = [
        make_title(200 + index, f"Film {offset}", release=release(offset))
        for index, offset in enumerate(offsets)
    ]
    lists = IdleLists(coming_soon=titles, just_released=titles)
    posters = idle_posters(
        _settings(kinds=(COMING_SOON, JUST_RELEASED), rating_limit=RatingLimit.ANY),
        [],
        lists,
        START,
    )

    assert [poster.date for poster in posters[COMING_SOON]] == [release(1), release(90)]
    assert [poster.date for poster in posters[JUST_RELEASED]] == [
        release(-60),
        release(-1),
        release(0),
    ]
    assert all(poster.title.release_date is not None for poster in posters[COMING_SOON])
    assert posters[COMING_SOON][0].kind is COMING_SOON
    assert posters[JUST_RELEASED][0].kind is JUST_RELEASED


def test_just_released_uses_films_from_both_lists_on_release_day() -> None:
    film = make_title(10, "Release Day", release=TODAY)
    lists = IdleLists(coming_soon=[film], just_released=[])
    just = _settings(kinds=(JUST_RELEASED,), rating_limit=RatingLimit.ANY)
    coming = _settings(kinds=(COMING_SOON,), rating_limit=RatingLimit.ANY)
    just_posters = idle_posters(just, [], lists, START)[JUST_RELEASED]
    coming_posters = idle_posters(coming, [], lists, START)[COMING_SOON]

    assert [poster.title.tmdb_id for poster in just_posters] == [10]
    assert coming_posters == []


def test_a_film_in_both_lists_is_offered_once_with_its_own_list_first() -> None:
    film = make_title(10, "Release Day", release=TODAY)
    lists = IdleLists(coming_soon=[film], just_released=[film])
    settings = _settings(kinds=(COMING_SOON, JUST_RELEASED), rating_limit=RatingLimit.ANY)
    posters = idle_posters(settings, [], lists, START)

    assert [poster.title.tmdb_id for poster in posters[JUST_RELEASED]] == [10]
    assert posters[COMING_SOON] == []


def test_coming_soon_uses_films_from_both_lists_before_release() -> None:
    film = make_title(10, "Next Week", release=TODAY + timedelta(days=7))
    lists = IdleLists(coming_soon=[], just_released=[film])
    settings = _settings(kinds=(COMING_SOON,), rating_limit=RatingLimit.ANY)
    posters = idle_posters(settings, [], lists, START)[COMING_SOON]

    assert [poster.title.tmdb_id for poster in posters] == [10]


def test_a_title_without_a_release_date_is_left_out_of_the_last_two_kinds() -> None:
    title = make_title(300, release=None)
    lists = IdleLists(coming_soon=[title], just_released=[title])
    posters = idle_posters(
        _settings(kinds=(COMING_SOON, JUST_RELEASED), rating_limit=RatingLimit.ANY),
        [],
        lists,
        START,
    )

    assert posters == {COMING_SOON: [], JUST_RELEASED: []}


@pytest.mark.parametrize("kind", [COMING_SOON, JUST_RELEASED])
def test_each_release_list_is_limited_to_twenty_after_filtering_disallowed(
    kind: IdleKind,
) -> None:
    banned = make_title(
        999,
        release=release(10 if kind is COMING_SOON else -1),
        certification=None,
    )
    no_poster = make_title(
        998,
        release=release(10 if kind is COMING_SOON else -1),
        poster=None,
    )
    allowed = [
        make_title(400 + index, f"Film {index}", release=release(10 if kind is COMING_SOON else -1))
        for index in range(25)
    ]
    ordered = [banned, no_poster, *allowed]
    lists = IdleLists(coming_soon=ordered, just_released=ordered)
    posters = idle_posters(
        _settings(kinds=(kind,), rating_limit=RatingLimit.PG),
        [],
        lists,
        START,
    )[kind]

    assert len(posters) == POSTER_LIMIT
    assert [poster.title.tmdb_id for poster in posters] == [
        title.tmdb_id for title in allowed[:POSTER_LIMIT]
    ]


def test_a_show_in_history_needs_its_details_and_keeps_show_kind() -> None:
    show_title = make_title(500, "Hollow Orbit", kind=TitleKind.TV, certification="14+")
    entries = [make_history(show_title)]
    lists = IdleLists(details={(show_title.kind, show_title.tmdb_id): show_title})
    posters = idle_posters(
        _settings(kinds=(PREVIOUSLY_SHOWN,), rating_limit=RatingLimit.PG13),
        entries,
        lists,
        START,
    )[PREVIOUSLY_SHOWN]

    assert len(posters) == 1
    assert posters[0].title.kind is TitleKind.TV
    assert posters[0].title.tmdb_id == show_title.tmdb_id
