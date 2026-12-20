"""Turn history into the worded view for the companion."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel

from onesheet.dates import local_date
from onesheet.history import HistoryTitle
from onesheet.idle_content import format_date
from onesheet.rating import is_allowed, rating_level
from onesheet.settings import RatingLimit, Settings
from onesheet.title_cache import TitleCache
from onesheet.titles import Title, TitleKind
from onesheet.web.view_parts import MOVIE_LABEL, SEPARATOR, TV_LABEL, PosterUrl, poster_link

HISTORY_POSTER_SIZE = "w185"
NOTHING_YET = "Nothing yet"
ABOVE_LIMIT_NOTE = "Above your rating limit, not shown"
NO_RATING_NOTE = "No rating, not shown"


@dataclass(frozen=True)
class HistoryViewSource:
    settings: Settings
    cache: TitleCache
    now: datetime
    poster_url: PosterUrl
    language: str


class HistoryLineView(BaseModel):
    kind: TitleKind
    tmdb_id: int
    name: str
    meta: str
    played: str
    poster_url: str | None
    note: str | None = None


class HistoryView(BaseModel):
    lines: list[HistoryLineView]


def history_count_text(count: int) -> str:
    """Word the number of titles in history."""
    if count == 0:
        return NOTHING_YET
    if count == 1:
        return "1 title"
    return f"{count} titles"


def _played_text(item: HistoryTitle, now: datetime) -> str:
    date_text = format_date(local_date(item.last_played, now), now.date())
    if item.play_count == 1:
        return f"Played {date_text}"
    return f"Played {item.play_count} times, last {date_text}"


def _limit_note(certification: str | None, limit: RatingLimit) -> str | None:
    if limit is RatingLimit.ANY:
        return None
    if rating_level(certification) is None:
        return NO_RATING_NOTE
    if not is_allowed(certification, limit):
        return ABOVE_LIMIT_NOTE
    return None


def _history_line(
    item: HistoryTitle,
    detail: Title | None,
    limit: RatingLimit,
    now: datetime,
    poster_url: PosterUrl,
) -> HistoryLineView:
    kind_label = MOVIE_LABEL if item.kind is TitleKind.MOVIE else TV_LABEL
    certification = detail.certification.strip() if detail and detail.certification else ""
    meta = f"{kind_label}{SEPARATOR}{certification}" if certification else kind_label
    return HistoryLineView(
        kind=item.kind,
        tmdb_id=item.tmdb_id,
        name=detail.name if detail is not None else (item.reported_name or ""),
        meta=meta,
        played=_played_text(item, now),
        poster_url=poster_link(
            poster_url,
            detail.poster_path if detail is not None else None,
            HISTORY_POSTER_SIZE,
        ),
        note=_limit_note(detail.certification if detail else None, limit),
    )


def build_history_view(
    history_titles: Sequence[HistoryTitle], source: HistoryViewSource
) -> HistoryView:
    """Build the worded lines of the history page."""
    lines = [
        _history_line(
            item,
            source.cache.get_title(item.kind, item.tmdb_id, source.language, source.now),
            source.settings.idle.rating_limit,
            source.now,
            source.poster_url,
        )
        for item in history_titles
    ]
    return HistoryView(lines=lines)
