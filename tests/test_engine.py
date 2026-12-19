"""Follow the whole path from recording entries to display content."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from onesheet.cast.entries import Entry, Kind
from onesheet.cast.messages import MEDIA_NAMESPACE, RECEIVER_NAMESPACE
from onesheet.display_content import (
    DisplayContent,
    DisplayState,
    Poster,
    build_content,
)
from onesheet.matching import find_match
from onesheet.now_playing import Choice, ManualPick, MatchedPlayback, choose
from onesheet.playback import ReportedTitle
from onesheet.playing_content import CREDITS_MESSAGE
from onesheet.titles import Candidate, Title, TitleKind
from onesheet.tmdb_parsing import CatalogError
from onesheet.tracker import PlayerTracker

PLAYER = "00000000-0000-0000-0000-000000000001"
START = datetime(2026, 12, 20, 19, 30, tzinfo=UTC)
NEAR_END_PROGRESS = 97
LIGHTHOUSE = Title(
    kind=TitleKind.MOVIE,
    tmdb_id=10,
    name="The Last Lighthouse",
    year=2024,
    runtime=timedelta(minutes=132),
    certification="PG",
    poster_path="/lighthouse.svg",
)
LIGHTHOUSE_CANDIDATE = Candidate(
    kind=TitleKind.MOVIE,
    tmdb_id=10,
    name="The Last Lighthouse",
    original_name="The Last Lighthouse",
    year=2024,
    poster_path="/lighthouse.svg",
)
NIGHT_EXPRESS = Title(
    kind=TitleKind.MOVIE,
    tmdb_id=11,
    name="Night Express",
    year=2019,
    runtime=timedelta(minutes=105),
    certification="R",
    poster_path="/night-express.svg",
)
NIGHT_CANDIDATE = Candidate(
    kind=TitleKind.MOVIE,
    tmdb_id=11,
    name="Night Express",
    original_name="Night Express",
    year=2019,
    poster_path="/night-express.svg",
)
MOVIE_METADATA = {
    "title": "The Last Lighthouse",
    "metadataType": 1,
    "releaseDate": "2024-05-03",
}
MOVIE_MEDIA = {
    "contentId": "movie-1",
    "duration": 7920.0,
    "metadata": MOVIE_METADATA,
}


class FakeCatalog:
    def __init__(self) -> None:
        self.pairs = [
            (LIGHTHOUSE_CANDIDATE, LIGHTHOUSE),
            (NIGHT_CANDIDATE, NIGHT_EXPRESS),
        ]

    def search(self, name: str, kind: TitleKind | None) -> list[Candidate]:
        found = []
        for candidate, _title in self.pairs:
            if kind is not None and candidate.kind is not kind:
                continue
            if name in (candidate.name, candidate.original_name):
                found.append(candidate)
        return found

    def details(self, kind: TitleKind, tmdb_id: int) -> Title:
        for candidate, title in self.pairs:
            if candidate.kind is kind and candidate.tmdb_id == tmdb_id:
                return title
        raise CatalogError("missing fake title")


def message(at: datetime, namespace: str, payload: object) -> Entry:
    return Entry(
        time=at,
        kind=Kind.MESSAGE,
        player=PLAYER,
        data={"namespace": namespace, "payload": payload},
    )


def receiver(at: datetime, app_id: str, display_name: str) -> Entry:
    app = {"appId": app_id, "displayName": display_name, "isIdleScreen": False}
    payload = {"type": "RECEIVER_STATUS", "status": {"applications": [app]}}
    return message(at, RECEIVER_NAMESPACE, payload)


def status_entry(
    at: datetime,
    session: int,
    state: str,
    current: float | None,
    media: dict[str, object],
) -> Entry:
    item = {
        "playerState": state,
        "mediaSessionId": session,
        "currentTime": current,
        "media": media,
    }
    return message(at, MEDIA_NAMESPACE, {"type": "MEDIA_STATUS", "status": [item]})


def apply_entry(tracker: PlayerTracker, entry: Entry) -> None:
    tracker.apply(entry.data["namespace"], entry.data["payload"], entry.time)


def start_film(tracker: PlayerTracker) -> None:
    apply_entry(tracker, receiver(START, "app-movies", "Example Movies"))
    apply_entry(tracker, status_entry(START, 1, "PLAYING", 0.0, MOVIE_MEDIA))


def matched_playbacks(tracker: PlayerTracker, catalog: FakeCatalog) -> list[MatchedPlayback]:
    playback = tracker.playback
    if playback is None:
        return []
    if playback.reported is None:
        return [MatchedPlayback(playback=playback, title=None, suggestions=[])]
    result = find_match(playback.reported, playback.duration, catalog)
    return [MatchedPlayback(playback=playback, title=result.title, suggestions=result.suggestions)]


def switch_to_netflix(tracker: PlayerTracker, at: datetime) -> None:
    apply_entry(tracker, receiver(at, "app-netflix", "Netflix"))
    apply_entry(tracker, status_entry(at, 2, "PLAYING", 10.0, {"contentId": "netflix-1"}))


def resolve(
    tracker: PlayerTracker,
    catalog: FakeCatalog,
    pick: ManualPick | None,
    now: datetime,
) -> tuple[Choice, DisplayContent]:
    choice = choose(matched_playbacks(tracker, catalog), pick, now)
    return choice, build_content(choice, now)


def test_film_from_start_through_pause_to_credits() -> None:
    tracker = PlayerTracker(PLAYER)
    catalog = FakeCatalog()
    start_film(tracker)

    choice, screen = resolve(tracker, catalog, None, START)
    assert isinstance(choice, MatchedPlayback)
    assert choice.title == LIGHTHOUSE
    assert screen.state is DisplayState.NOW_PLAYING
    assert screen.poster == Poster("/lighthouse.svg", "The Last Lighthouse")
    assert ("Started", "7:30 PM") in screen.facts
    assert ("Ends at", "9:42 PM") in screen.facts
    assert ("Rated", "PG") in screen.facts

    pause_time = START + timedelta(minutes=45)
    apply_entry(tracker, status_entry(pause_time, 1, "PAUSED", 2700.0, {}))
    _choice, paused = resolve(tracker, catalog, None, START + timedelta(minutes=50))
    assert paused.state is DisplayState.INTERMISSION
    assert paused.marquee == "Intermission"
    assert paused.facts == [
        ("Ends at", "9:47 PM"),
        ("Time left", "1 h 27"),
        ("Rated", "PG"),
    ]

    resume_time = START + timedelta(minutes=55)
    apply_entry(tracker, status_entry(resume_time, 1, "PLAYING", 2700.0, {}))
    _choice, resumed = resolve(tracker, catalog, None, resume_time)
    assert resumed.state is DisplayState.NOW_PLAYING
    assert ("Ends at", "9:52 PM") in resumed.facts

    near_end = START + timedelta(minutes=128)
    apply_entry(tracker, status_entry(near_end, 1, "PLAYING", 7680.0, {}))
    _choice, credits = resolve(tracker, catalog, None, near_end)
    assert credits.message == CREDITS_MESSAGE
    assert credits.facts == []
    assert credits.progress == NEAR_END_PROGRESS


def test_switch_to_unknown_app() -> None:
    tracker = PlayerTracker(PLAYER)
    catalog = FakeCatalog()
    start_film(tracker)
    netflix_time = START + timedelta(minutes=130)
    switch_to_netflix(tracker, netflix_time)
    choice, unknown = resolve(tracker, catalog, None, netflix_time)
    assert isinstance(choice, MatchedPlayback)
    assert choice.title is None
    assert unknown.state is DisplayState.NOTICE
    assert unknown.marquee == "Now playing"
    assert unknown.poster is None
    assert unknown.message == "Scan to show the poster"
    assert unknown.notice is not None
    assert "Netflix is playing" in unknown.notice.lines[0]


def test_manual_pick_replaces_unknown_title_until_player_stops() -> None:
    tracker = PlayerTracker(PLAYER)
    catalog = FakeCatalog()
    start_film(tracker)
    switch_to_netflix(tracker, START + timedelta(minutes=130))
    night_match = find_match(
        ReportedTitle(name="Night Express", kind=TitleKind.MOVIE), None, catalog
    )
    assert night_match.title == NIGHT_EXPRESS
    manual = ManualPick(
        title=NIGHT_EXPRESS,
        picked_at=datetime(2026, 12, 20, 21, 41, tzinfo=UTC),
        player_snapshot={PLAYER: None},
    )
    manual_now = datetime(2026, 12, 20, 21, 42, tzinfo=UTC)
    choice, picked = resolve(tracker, catalog, manual, manual_now)
    assert choice is manual
    assert picked.state is DisplayState.NOW_PLAYING
    assert picked.poster == Poster("/night-express.svg", "Night Express")
    assert picked.facts == [
        ("Started", "9:41 PM"),
        ("Ends around", "11:26 PM"),
        ("Runtime", "1 h 45"),
        ("Rated", "R"),
    ]

    stopped_at = datetime(2026, 12, 20, 21, 45, tzinfo=UTC)
    apply_entry(tracker, status_entry(stopped_at, 2, "IDLE", None, {}))
    assert tracker.playback is None
    choice, nothing = resolve(tracker, catalog, manual, stopped_at)
    assert choice is None
    assert nothing.marquee == "Welcome"
    assert nothing.message == "The posters will be right back"
