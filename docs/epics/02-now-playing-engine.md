# Epic 02: now playing engine

**Branch:** `epic/02-now-playing-engine`

## Goal

The logic between a player's messages and what the display shows: understand the messages, find the title on TMDB, decide what is Now Playing, and produce the content of the screen. No web page yet.

**Not in this epic:** web pages, the simulator and live connections to players (epic 03); history, idle posters, the rating limit and cycling posters (milestone 3).

## Before starting

- [x] Epic 01 is reviewed and merged.
- [x] The owner has approved this epic, including `httpx` as a runtime dependency (2026-12-18).

## Order

| # | Task | Needs |
|---|---|---|
| 1 | [Shared types](#task-1-shared-types) | nothing |
| 2 | [TMDB client](#task-2-tmdb-client) | 1 |
| 3 | [Matching](#task-3-matching) | 1 |
| 4 | [Player tracker](#task-4-player-tracker) | 1 |
| 5 | [Choosing what is shown](#task-5-choosing-what-is-shown) | 1 |
| 6 | [Display content](#task-6-display-content) | 5 |
| 7 | [Whole path and match command](#task-7-whole-path-and-match-command) | 2, 3, 4, 6 |

## Decisions for every task

**Files.** Code goes in `src/onesheet/`, tests in `tests/`, with the same names.

**Plain logic.** Tasks 3 to 6 have no network, disk or clock access. The current time is always an argument. Every `datetime` is aware.

**Dependency.** Add `httpx` with `uv add httpx` in task 2. Add no others.

**The key.** The application uses TMDB's *API Read Access Token*, sent in the `Authorization: Bearer` header. Never use the `api_key` query parameter: it would put the key in URLs, which end up in logs and errors.

**Test data.** Invented titles only, in the style of `docs/mockup/scenarios.js`. Tests never use the network.

## Task 1: shared types

**Goal:** one definition of the things every other task talks about.

**File:** `src/onesheet/titles.py` for the first three, `src/onesheet/playback.py` for the others. Frozen dataclasses and `StrEnum`, with no behaviour except what is described.

| Type | Fields |
|---|---|
| `TitleKind` | `MOVIE`, `TV` |
| `Candidate`: a search result | `kind`, `tmdb_id`, `name`, `original_name`, `year`, `poster_path` |
| `Title`: a known title | `kind`, `tmdb_id`, `name`, `year`, `runtime`, `certification`, `poster_path` |
| `ReportedTitle`: what a player said | `name`, `kind`, `year`, `season`, `episode` |
| `PlaybackState` | `PLAYING`, `PAUSED` |
| `Playback`: what one player is doing | `player`, `app_name`, `reported`, `state`, `position`, `duration`, `updated_at`, `first_seen_at`, `position_when_first_seen` |

- Everything a player or TMDB may leave out is optional: `year`, `poster_path`, `runtime`, `certification`, `season`, `episode`, `app_name`, `position`, `duration`, `position_when_first_seen`, the `kind` of a `ReportedTitle`, and `reported` itself, which is `None` when the player gives no title.
- Durations and positions are `timedelta`.
- `Playback.position_at(now)`: the reported position plus the time since `updated_at` while playing, and just the reported position while paused. Never more than `duration`. `None` if no position is known.

**Done when** tests cover `position_at` while playing, while paused, past the end, and without a position or a duration.

## Task 2: TMDB client

**Goal:** search titles and get their details.

**File:** `src/onesheet/tmdb.py`

`Catalog` is a `Protocol`, so other code can be tested with a fake:

- `search(name, kind)`: returns candidates. `kind` can be `None` for both.
- `details(kind, tmdb_id)`: returns a `Title`.

`TmdbCatalog` implements it with an `httpx.Client`, received as an argument. A helper creates that client with the base URL `https://api.themoviedb.org/3`, the header and a 10-second timeout.

| Need | Request |
|---|---|
| Search movies, TV, or both | `/search/movie`, `/search/tv`, `/search/multi` |
| Movie details | `/movie/{id}?append_to_response=release_dates` |
| TV details | `/tv/{id}?append_to_response=content_ratings` |

- **Languages:** search in `en-CA` and `fr-CA`, because apps report titles in either. A title found in both gives two candidates if the names differ, and one if they are the same. Details use the poster language, received as an argument.
- **Search results:** first page only, without adult titles. `/search/multi` also returns people: skip them. Movies use `title`, `original_title` and `release_date`; TV uses `name`, `original_name` and `first_air_date`. Dates can be empty.
- **Runtime:** a movie runtime of `0` means unknown. TV shows get `None`.
- **Certification:** Canada first, then the United States, else `None`. A movie has several releases per country and many have an empty certification: take the theatrical one (type 3) if it has a value, otherwise the first with a value.
- **Errors:** any network problem, error status or unreadable answer raises `CatalogError` with a short message. The message never contains the request or its headers. After a 429, wait for `Retry-After`, at most 10 seconds, and try once more. The wait is a function received as an argument, so tests don't really wait.
- `poster_url(path, size)`: builds `https://image.tmdb.org/t/p/{size}{path}`.

**Done when** tests with `httpx.MockTransport` cover each bullet, and one test sets every logger to `DEBUG`, makes a successful and a failed request, and shows that the token appears neither in the logs nor in the exception.

## Task 3: matching

**Goal:** turn a reported title into one TMDB title, or nothing. A wrong poster is worse than none.

**File:** `src/onesheet/matching.py`

`find_match(reported, duration, catalog)` returns a `MatchResult`: the `title` or `None`, the `reason` as a `StrEnum`, the candidates considered, and the `suggestions`. Follow these steps exactly:

1. Search with the reported name and kind.
2. Keep candidates whose `name` or `original_name` equals the reported name after normalizing both: lower case (`casefold`), without accents, `&` read as `and`, punctuation read as spaces, repeated spaces merged. No partial or approximate matches.
3. Merge candidates that are the same title (same kind and identifier).
4. If a year was reported, drop those more than one year away. Keep those without a year.
5. If none is left, stop: `NO_MATCH`. If more than 10 are left, stop: `AMBIGUOUS`.
6. Get the details of each one left.
7. For movies, if both the reported duration and the runtime are known, drop those that differ by more than 10 minutes. This also rejects trailers and clips.
8. Exactly one left: `MATCHED`. None: `DURATION_MISMATCH`. Several: `AMBIGUOUS`.

- Never choose by popularity or by the order of the results.
- **Suggestions** are near matches for a person to choose from, never shown on the display by themselves. When there is no match, they are the first 5 different titles of the search, in TMDB's order, with those that have the exact name first. They are empty when a title matched or the search failed.
- A `CatalogError` gives the reason `CATALOG_ERROR`, so the caller can try again later.
- Log each result once, with the reported title, the reason and the candidates ([0006](../adr/0006-local-diagnostics.md)).

**Done when** tests cover every reason, and: accents, punctuation and `&`; a French name for an English title; a remake settled by the year; a remake settled by the duration; a remake that can't be settled; a movie and a TV show with the same name; a trailer of a real film; suggestions for a title with a slightly different name, for an ambiguous title, and none for a matched one.

## Task 4: player tracker

**Goal:** turn the raw messages of one player into a `Playback`, without ever keeping an old title.

**File:** `src/onesheet/tracker.py`

`PlayerTracker(player)` has `apply(namespace, payload, received_at)` and a `playback` property, `None` when nothing is playing. It receives the same raw messages as the probe, so it works with live players and with recordings. The message shapes are in [epic 01](01-probe.md#decisions-for-every-task).

- **Which app:** from the receiver status. No app, an idle screen or a different `appId` clears the playback.
- **Ignored apps:** those whose `displayName` starts with "YouTube". Their playback is always `None`.
- **Ignored media:** music (`metadataType` 3) and photos (4).
- **State:** `PLAYING`, `BUFFERING` and `LOADING` count as playing; `PAUSED` as paused. `IDLE`, or an empty status list, clears the playback. An unknown value changes nothing.
- **New or same media:** it is new when `mediaSessionId` or `contentId` changes. New media starts from nothing: whatever it doesn't report is unknown, even if the previous one had it. For the same media, a missing field keeps its value. This is the fix for [G2](../gaps.md#g2-stale-titles).
- **Title:** `seriesTitle` if there is one, with kind TV, season and episode. Otherwise `title`, with kind movie for `metadataType` 1, TV for 2, and unknown for the others. Blank text counts as missing. The year comes from `releaseDate`, for movies only.
- **Same app, no media status yet:** `None`, until a media status arrives.
- Any field can be missing or have the wrong type. Ignore that field and carry on: a strange message must never raise an exception.

**Done when** tests cover each bullet, including the three stale-title cases listed in G2, a title in `extendedStatus`, and a set of malformed messages.

## Task 5: choosing what is shown

**Goal:** decide what is Now Playing, from the players and the manual pick.

**File:** `src/onesheet/now_playing.py`

- `MatchedPlayback`: a `Playback` with its `Title`, or `None` when it has no accepted match, and the suggestions from matching.
- `ManualPick`: the `title`, `picked_at`, `paused_at`, the total time paused, and a snapshot of the players at that moment: for each, its identifier and the title it had, or `None`.
- Functions `pause(pick, now)` and `resume(pick, now)` return a new pick. `estimated_end(pick, now)` is `picked_at`, plus the runtime, plus all the time paused so far, or `None` without a runtime.
- `choose(playbacks, pick, now)` returns a `Choice`: the manual pick, a matched playback, an unknown title with its suggestions, or nothing.

A pick is over when any of these is true:

1. It isn't paused and its estimated end has passed.
2. It has no runtime and 6 hours have passed since it was picked, or it has been paused for 6 hours.
3. A player now has a matched title different from the one it had in the snapshot.
4. A player that had an unknown title in the snapshot is no longer playing anything. If someone picks a title because Netflix doesn't report one, the pick ends when Netflix stops.

Order of choice:

1. The manual pick, if it isn't over.
2. Among players with a matched title: playing before paused, then the one first seen last.
3. The same order among players with an unknown title.
4. Nothing.

**Done when** tests cover every rule and each level of the order, plus a pick that is paused and resumed twice.

## Task 6: display content

**Goal:** everything the display needs to draw one screen, already worded.

**File:** `src/onesheet/display_content.py`

`build_content(choice, now)` returns `DisplayContent` with the fields of `docs/mockup/scenarios.js`: `state`, `marquee`, `poster` (path and title), `facts` (an ordered list of name and value), `progress` (0 to 100), `message` and `notice`. The display only draws it and decides nothing.

| Situation | Marquee | Facts, in order |
|---|---|---|
| Detected movie | Now playing | Started, Ends at, Time left, Rated |
| Detected TV | Now playing | Season *n*: Episode *n*, Ends at, Time left, Rated |
| Detected, position or duration unknown | Now playing | Season and episode for TV, Runtime, Rated |
| Manual pick | Now playing | Started, Ends around, Runtime, Rated |
| Any of them, paused | Intermission | Ends at or Ends around, Time left, Rated |
| Unknown title | Now playing, with the notice of the `unknown-title-no-posters` scenario | none |
| Nothing | Welcome, with the notice of the `after-start` scenario | none |

- Leave out any fact whose value is unknown. Never guess one.
- **Started:** for a detected title, only if its position was under 2 minutes when first seen. Otherwise it was resumed, and we don't know.
- **While paused,** the end time is recalculated from `now`, so it moves back.
- **Closing message:** a detected movie with 5 minutes or less left shows "Please remain seated for the credits" instead of facts. Never for TV, a paused title or an estimated end.
- **Progress:** only when the position and duration are known, or for a manual pick with a runtime.
- **Wording:** times as `9:42 PM`, in the time zone of `now`. Durations as `47 min`, `2 h` or `2 h 12`. Minutes left are rounded up, so it never says 0 before the end.
- A title without a poster: `poster` is `None`, and the `notice` has the title's name as its heading.

- **Notices:** `notice` has `heading`, `lines` and `show_code`. The address and the code itself are added by the service in epic 03, which knows them. The unknown-title notice names the app, or says "Something is playing" when the app is unknown.

Until milestone 3 brings idle posters, there is never a poster to show in these two situations, so both use a notice. Asking in the footer, under an idle poster, comes with milestone 3.

**Done when** tests cover each row of the table and each bullet, including an end time after midnight.

## Task 7: whole path and match command

**Goal:** prove the pieces fit, and let the owner try matching on real titles.

**Files:** `tests/test_engine.py`, `src/onesheet/match_command.py`

- One test file follows the whole path with invented data: recording entries, `PlayerTracker`, `find_match` with a fake catalog, `choose`, `build_content`. Cover a film from start to credits with a pause, a switch to an app without titles, and a manual pick replacing it.
- `python -m onesheet.match_command "Title" [--kind movie|tv] [--year YEAR] [--minutes MINUTES]` prints the match or the reason there is none, and the candidates. It reads the token from the environment variable `ONESHEET_TMDB_TOKEN` and explains what to do if it is missing. Print the way the probe's command does: reuse its function, and move it to a shared place if needed.
- Add a short section to `docs/engineering.md` on setting the variable for one terminal session. Never suggest putting the token in a file of the project.

**Done when** the tests pass, and `--help` and the missing-token message work. The coder has no token, so write under "Not tested" that no real request was made.

## Finishing

Run every check, fill in the Report, commit it and stop. Don't push or merge.

Once real recordings exist, the reviewer adds a sanitized one as test data and checks [G1](../gaps.md#g1-what-do-the-players-report) and [G3](../gaps.md#g3-wrong-matches) against it. Expect the tracker and the matching rules to need adjustments then.

## Report

*Filled in by the coder.*

- **Tasks done:** All 7 tasks, one commit each, plus the report commit. Every task ran `uv run python -m tools.check` before its commit.
- **Differences from the plan, and why:**
  - The epic document and its updated reference docs (brief, gaps, glossary, mockups) were only on `origin/docs/epic-02`, not on `main`. They were brought onto the branch in one setup commit before task 1; the code changes stayed on task branches.
  - `ReportedTitle` is in `playback.py` with the other playback types, as task 1 specifies. A small follow-up commit moved it there after the task commits and merged multiple `release_dates` entries for one country instead of keeping only the last.
  - **Shared helpers:** `output.py` now holds `write_line`, used by both commands. `cast_messages.py` holds the Cast message readers shared by the tracker and probe summary. `display_format.py` holds the pure wording and percentage helpers so `display_content.py` stays under the module line limit.
  - **Task 2 choices:** `create_client` builds the client; `TmdbCatalog(client, poster_language, sleep=...)` receives the poster language and wait function. `Retry-After` accepts seconds or an HTTP date, capped at 10 seconds, and waits 0 when the header is missing or invalid. Error messages contain only a short reason or status code. Search deduplicates candidates with the same kind, identifier and name.
  - **Task 3 choices:** `MatchResult.candidates` are the exact-name candidates after merging and year filtering. Suggestions deduplicate by kind and identifier, prefer an exact-named spelling of a title, then stable-order the exact names first and take five. `CATALOG_ERROR` results have no candidates or suggestions.
  - **Task 4 choices:** an accepted status updates `updated_at` to `received_at`. Same-media partial metadata keeps missing fields. Ignored music and photos clear playback and keep their media identity so later updates for the same media stay ignored. A year is the first four digits of `releaseDate` for movies only.
  - **Task 5 choices:** `ManualPick` fields are `title`, `picked_at`, `paused_at`, `total_paused` and `player_snapshot`. `Choice` is `ManualPick | MatchedPlayback | None`; an unknown title is a `MatchedPlayback` with `title` `None` and its suggestions. A pick ends at the exact estimated end (`now >= end`) and after six hours of continuous pause. `pause` and `resume` always return a new pick, unchanged when the call would not change anything.
  - **Task 6 choices:** `DisplayState` is a `StrEnum` with `now-playing`, `intermission` and `notice`. `Poster` has `path` and `title`; `Notice` has `heading`, `lines` and `show_code`; `facts` is a list of `(name, value)` tuples. Progress is a rounded integer from 0 to 100; runtime rounds to the nearest minute and time left rounds up. A known title without a poster keeps its state, marquee and facts, sets `poster` to `None`, and uses a notice whose heading is the title name, with no lines or code. The unknown-title and after-start notices leave the address and code to epic 03.
  - **Task 7 choices:** the match command prints the match or reason, the candidates, and any near matches. It exits 0 after a completed attempt (including no match or a catalog error) and 1 when the token is missing. The poster language for detail lookups defaults to `en-CA`. `docs/engineering.md` explains setting `ONESHEET_TMDB_TOKEN` for one terminal session only.
- **Not tested, or not certain:**
  - No real TMDB request was made because there is no token. The TMDB client and match command were tested with `httpx.MockTransport` and a fake catalog only.
  - No real Cast player or real recording was used. The tracker was tested with invented messages, including the three stale-title cases from G2 and malformed messages. Real apps may report fields differently (G1), and the matching rules still need real reported titles (G3).
  - The display content is tested in memory; no display page exists yet in this epic. Time zones were tested with a fixed offset, not every daylight-saving transition.
  - The match command's `--help` and missing-token message were also run by hand. No real Pi, network or live player was used.
- **Questions for the owner:** None.

## Review

**Changes needed** (2026-12-18). The plan was followed, the structure is clear, no check was weakened, `httpx` is the only new dependency, and no private data was found. Of 18 deliberate breakages, the tests caught 15. The problems below were all reproduced by running the code, except 8, which is duplication.

Fix every **must fix**, one commit each, starting with a test that fails.

- [x] **Must fix 1: the position jumps back when a message has no `currentTime`.** `tracker.py`, `_build_playback`. The old position is kept but `updated_at` moves to now, so the time since the last update is lost. At 100 s, an update without `currentTime` 60 s later gives 100 s instead of 160 s, and "Ends at" is wrong. Use `previous.position_at(received_at)` instead of `previous.position`. Test an update while playing, and a pause, both without `currentTime`.
- [x] **Must fix 2: an episode's name can replace the name of its show.** `tracker.py`, `_merge_reported`. When an update for the same media has `title` but leaves out `seriesTitle`, the reported title changes from the show to the episode, and loses the season and episode. That can match the wrong poster. For the same media, a missing `seriesTitle` keeps its value: if the previous title came from `seriesTitle` and the update has none, keep the previous name, kind, season and episode, taking only a newly reported season or episode. A new `seriesTitle` still replaces it. Media with a different `contentId` still starts from nothing.
- [x] **Must fix 3: some messages raise an exception.** `cast_messages.py`. The task says a strange message never does. `seconds` raises `OverflowError` for `1e300` and for `10**400`. `year_from_date` raises `ValueError` for `"\u00b2\u2070\u00b2\u2070"`, because `isdigit` accepts superscript digits: also require `isascii`. A very long duration that is accepted, such as `1e12`, then raises `OverflowError` in `build_content`. In `seconds`, treat anything above 7 days, in a named constant, as unknown. Test each value.
- [x] **Must fix 4: titles made only of punctuation match each other.** `matching.py`. "..." normalizes to nothing, so it matches "?!" and shows a wrong poster. If the normalized reported name is empty, nothing matches: the result is `NO_MATCH`.
- [x] **Must fix 5: different Japanese titles match each other.** `matching.py`, `_normalize_name`. Removing every combining mark turns `\u30ac` into `\u30ab`, which is another letter. Remove only the marks from U+0300 to U+036F, then normalize to NFC. Test that those two don't match, and that "Amélie" and "Amelie" still do.
- [x] **Must fix 6: the reason for a TMDB failure is lost.** `matching.py`, `find_match`. With a wrong token, the log and the match command only say `catalog_error`, although the `CatalogError` says "TMDB returned status 401". Include its message in the log entry, as a warning, still one entry per result. Add an optional `error` text to `MatchResult`, and print it in the match command.
- [x] **Must fix 7: the matching limits are not tested.** `tests/test_matching.py`. All tests still pass when the year tolerance becomes 2, the duration tolerance becomes 30 minutes, or exactly 10 candidates becomes ambiguous. Write the expected limits as plain numbers, not with the constants of the code: a year 1 away is kept and 2 away is dropped; a duration 10 minutes away is kept and 11 is dropped, in both directions; 10 candidates continue and 11 stop.
- [x] **Must fix 8: the year is read by two copies of the same code.** `tmdb.py` has its own `_year_from_date` and `YEAR_LENGTH`, like `cast_messages.py`. Keep one `year_from_date`, in a small shared module such as `dates.py`. In `tmdb.py`, an unreadable date may simply be unknown.
- [x] **Must fix 9: an invalid `Retry-After` can raise an exception.** `tmdb.py`, `_wait_seconds`. The value `nan` reaches `time.sleep`, which raises `ValueError`. Treat a number that isn't finite as invalid.
- [x] **Suggestion 1:** `display_content.py`: the end time is an hour off on the night the clocks change, because the addition is done in local time. A 3-hour film started at 11:30 PM on October 31, 2026 in Toronto shows 2:30 AM instead of 1:30 AM. Convert `now` to UTC for calculations, and to its time zone only in `format_time`. For the test, add no dependency: write a small `tzinfo` class whose offset changes.
- [x] **Suggestion 2:** `tmdb.py`: one search result with a missing field makes the whole search fail. Skip that result and keep the others. A `results` that isn't a list is still an error.
- [x] **Suggestion 3:** `matching.py`: read `œ` as `oe` and `æ` as `ae`, so "Coeur" matches "Cœur". French apps use both.
- [x] **Suggestion 4:** `tracker.py` imports the namespaces from `onesheet.probe.recording`, so the application depends on the probe. Move both constants to `cast_messages.py`, and import them from there everywhere.
- [x] **Suggestion 5:** `display_format.py` divides seconds by `MINUTES_PER_HOUR`. Add `SECONDS_PER_MINUTE` so the calculation reads correctly.

**For epic 03:** `choose` doesn't say that a pick is over. The service must forget the pick as soon as `choose` returns anything else, or it could come back later.

**Not verified:** a real TMDB request, and the messages of real players. The match command can be tried once the owner has a token.

### Verdict

**Accept** (2026-12-18). All nine must-fix items and five suggestions are fixed. All checks pass, every case that failed now gives the expected result, and the tests catch all 18 deliberate breakages.

**Left for later:** an update for the same episode that has a season or episode number but no title is ignored by `_merge_reported` in `tracker.py`. Look at it again if a real recording shows such a message.

**Not verified:** a real TMDB request, and the messages of real players.
