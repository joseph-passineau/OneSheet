# Epic 04: idle posters

**Branch:** `epic/04-idle-posters`

## Goal

A display that is alive when nothing is playing: posters of past and upcoming titles, filtered by a rating limit. It remembers what was played, and the phone can change how it behaves.

**Not in this epic:**

| Left out | Comes with |
|---|---|
| Image shift and dimming settings, dark screen after a while and at night, the other posters of a playing title, posters kept for when the internet is down | epic 05, also milestone 3 |
| Setup screens, players to follow, poster language, PIN, TMDB key, diagnostics | milestone 4 |
| Classic theme | later |

## Before starting

- [x] Epic 03 is reviewed and merged.
- [x] The service stops reliably with Python 3.11, and the GitHub checks pass on `main`. `asyncio.wait_for` in `Runner.run` can ignore a stop in that version, so the tests never end. `asyncio.timeout` doesn't have the problem (both tried on 2026-12-18).
- [x] The owner has approved this epic (2026-12-18), and:
  - [x] [0010](../adr/0010-rating-levels.md), how ratings are compared
  - [x] PG as the rating limit until setup asks for one (milestone 4)

No new dependency is needed.

**Coder: if a box above is not ticked, stop and say so.**

## Order

| # | Task | Needs |
|---|---|---|
| 1 | [Make room](#task-1-make-room) | nothing |
| 2 | [Database and settings](#task-2-database-and-settings) | nothing |
| 3 | [Rating levels](#task-3-rating-levels) | nothing |
| 4 | [History](#task-4-history) | 2 |
| 5 | [Titles from TMDB](#task-5-titles-from-tmdb) | 2 |
| 6 | [Idle posters](#task-6-idle-posters) | 3, 4, 5 |
| 7 | [What the display shows](#task-7-what-the-display-shows) | 6 |
| 8 | [Service](#task-8-service) | 1, 7 |
| 9 | [Display page](#task-9-display-page) | 8 |
| 10 | [Companion settings](#task-10-companion-settings) | 8 |
| 11 | [Simulator and live command](#task-11-simulator-and-live-command) | 9, 10 |

## Decisions for every task

**One database.** A single SQLite file, `.onesheet/onesheet.db` in the user's home folder, beside the logs. Only the event loop uses it, through one connection. Its writes are small and rare, so they don't need a thread. In FastAPI, every route that touches it is `async def`: a plain `def` runs in another thread.

**Two kinds of data** ([0003](../adr/0003-tmdb.md)). History and settings are ours and are kept. Everything from TMDB is a copy with the time it was fetched, and can be deleted at any moment without losing anything of ours.

**Rules stay plain.** Counting a play, comparing ratings, choosing the next poster and wording have no database, network, clock or threads. They receive the time, and the random generator, as arguments.

**Time can jump.** A Raspberry Pi has no clock of its own when it starts without a network. A rule that adds up time adds at most 5 seconds per update, so that a jump never counts as hours of play.

**Python 3.11.** It must work as well as newer versions. In the application, use `asyncio.timeout` and never `asyncio.wait_for`, which can ignore a stop in 3.11.

**Guards.** Don't edit `tools/`, `.github/`, `package.json` or `biome.json`. If a check refuses code that you believe is right, stop and say so in the Report. Never write it in a way that hides it from the check.

**Tests.** Write expected limits as plain numbers, not with the constants of the code: a test that uses the same constant can't notice when it is wrong. Every wait in a test has a time limit. Invented titles only. No network, except the computer's own address. Never use the real home folder: pass a temporary one.

## Task 1: make room

**Goal:** several files are close to the limit of 300 lines. Split them first, without changing any behaviour.

| From | To |
|---|---|
| `web/views.py` | `web/display_view.py`, `web/companion_view.py`, and what they share in `web/view_parts.py` |
| `web/app.py` | `web/app.py` (building the application) and `web/routes.py` (pages, events, search and pick) |
| `tmdb.py` | `tmdb.py` (requests) and `tmdb_parsing.py` (reading answers) |
| `display_content.py` | `display_content.py` (the types and the choice between cases) and `playing_content.py` (a playing title) |
| `static/companion.js` | `companion.js` (screens and start), `now.js` (display screen), `pick.js` (search and pick), `elements.js` (small helpers) |

Import each name from its new place: leave no copies and no re-exports. Also put a limit of 5 seconds around `runner.run()` in `test_early_entry_failure_is_logged`, as noted in the verdict of [epic 03](03-screens.md#verdict).

**Done when** every existing test passes with only its imports changed, apart from that limit.

## Task 2: database and settings

**Files:** `src/onesheet/database.py`, `src/onesheet/settings.py`

`open_database(path)` returns a connection that is ready to use:

- It creates the folder and the tables. `PRAGMA user_version` holds the version of the tables, and a list of numbered steps brings an older file up to date. Each step is one transaction.
- A file from a newer version of OneSheet is refused with one clear sentence, and left as it is.
- It sets `secure_delete` to on. Without it, the text of removed titles stays readable in the file (tried on 2026-12-18).
- It sets `check_same_thread` to false, because tests start the application from another thread.
- **Damaged file:** power cuts happen. If opening raises `sqlite3.DatabaseError`, or `PRAGMA quick_check` doesn't answer `ok`, close it, rename it to `onesheet-damaged-DATE-TIME.db`, log an error and start with a new one. Keep only the latest damaged file. A file that is merely locked or can't be opened (`sqlite3.OperationalError`) isn't damaged: never rename it, stop with one clear sentence.

`Settings` is a frozen Pydantic model, saved as one JSON text per page of settings:

| Page | Setting | Values | Default |
|---|---|---|---|
| `idle` | Kinds of idle posters | any of `previously-shown`, `coming-soon`, `just-released` | the first two |
| `idle` | Rating limit | `G`, `PG`, `PG-13`, `R`, `any` | `PG` |
| `idle` | Time per poster | 30 seconds, 1, 5 or 15 minutes | 1 minute |

`SettingsStore(connection)` has `settings` and `save_idle(idle)`. A saved page that can't be read gives its defaults, and a warning in the log.

**Done when** tests cover each bullet, with a file of random bytes, an empty file, a file cut in half and a locked file.

## Task 3: rating levels

**File:** `src/onesheet/rating.py`

- `rating_level(certification)` returns `G`, `PG`, `PG13`, `R` or `ABOVE_R`, or `None` for a title without a usable rating. The table is in [0010](../adr/0010-rating-levels.md). Ignore capitals and spaces around the text.
- `is_allowed(certification, limit)` is true for everything when the limit is `any`. Otherwise, a title without a level is refused, and so is one above the limit.

A text that isn't in the table gives `None`. Never guess from its shape.

**Done when** a test covers every line of the table, an unknown text, an empty text, `None`, and each limit with the level just below and just above it.

## Task 4: history

**Files:** `src/onesheet/play_counter.py`, `src/onesheet/history.py`

`PlayCounter` follows the choice of the engine. `update(choice, now)` returns a `Play` at the two moments when there is something to save: when the title has just been shown for 10 minutes, and when a play that was saved ends.

- Time counts while a known title is Now Playing, detected or picked by hand. A pause doesn't count and doesn't start over.
- A play ends when another title is shown, or after 30 minutes in which the title wasn't shown. Several episodes of one show in a row are one play.
- A `Play` has an identifier, the kind and TMDB identifier, the moment it started, the moment it was last shown, the time counted, the source (`cast` or `manual`), and what the player reported: title, app and player name, when there are any.

`History(connection)`:

| Method | Effect |
|---|---|
| `save(play)` | Adds the play, or updates it when it was already added. A play that has been removed stays removed. |
| `titles()` | One line per title, latest first: kind, identifier, reported name, number of plays, last played |
| `remove(kind, tmdb_id, now)` | Hides all plays of a title |
| `restore(kind, tmdb_id)` | Shows them again. Returns false when there is nothing to restore. |
| `clear()` | Deletes everything at once |
| `purge(now)` | Really deletes what was hidden for 10 minutes or more. Runs at the start and every minute. |

**The title being watched can be removed.** It must not come back when that play ends. It comes back only with a new play ([brief](../brief.md#companion)).

When the service stops, the current play is saved as ended if it had reached 10 minutes. After a restart, the same film counts as a new play: that is accepted.

**Done when** tests cover each bullet, 9 minutes 59 and 10 minutes, a time jump of 3 hours, the removal of a title while it plays, with and without undo, and a search of the database file that finds nothing of a removed title after the purge.

## Task 5: titles from TMDB

**Files:** `src/onesheet/tmdb.py`, `tmdb_parsing.py`, `titles.py`, `src/onesheet/title_cache.py`

**Release date.** `Title` gets `release_date`. For a movie, it is the first theatrical date (type 3, otherwise type 2) in Canada, otherwise in the United States, otherwise unknown. For a show, it is unknown. Read it from the `release_dates` already requested by `details`. It is a date, without a time: take the first 10 characters.

**Lists.** `TmdbCatalog.released_between(first, last)` returns the candidates of the first 3 pages of `/discover/movie`, with:

```text
region=CA  with_release_type=3|2  release_date.gte  release_date.lte
sort_by=popularity.desc  include_adult=false  language  page
```

`|` means "or". These parameters were checked in [TMDB's reference](https://developer.themoviedb.org/reference/discover-movie) on 2026-12-18. TMDB asks clients to respect status 429, which `_get_json` already does.

**`TitleCache(connection)`** keeps `Title` values by kind, identifier and language, and lists of identifiers by name, each with the time it was fetched:

- An entry that is 150 days old is never returned, and is deleted at the next purge. TMDB allows 6 months at most.
- An entry that can't be read counts as missing.
- It never holds anything that isn't from TMDB.

**Done when** tests cover the date rules, each parameter, a page that fails, and each bullet at 149 and 150 days.

## Task 6: idle posters

**Files:** `src/onesheet/idle.py` (rules), `src/onesheet/idle_updater.py` (fetching)

An `IdlePoster` has its kind, its `Title` and a date: last played, or release.

**Which posters.** `idle_posters(settings, history_titles, lists, today)` returns the allowed ones for each chosen kind:

| Kind | Titles |
|---|---|
| Previously Shown | Everything in history |
| Coming Soon | Released from tomorrow to 90 days from now, the 20 most popular that are allowed |
| Just Released | Released from 60 days ago to today, the 20 most popular that are allowed |

A title without a poster or above the rating limit is left out of all three. A title without a release date is left out of the last two. Dates are checked against `today` each time, so a film changes kind on its release day without a new request.

**Which one now.** `IdleRotation(random)` has `current(posters, time_per_poster, now)`:

- It changes poster when the time per poster has passed.
- It alternates between the kinds that have posters. Inside a kind, the order is random, and nothing comes back before all the others were shown.
- The same poster never follows itself, unless it is the only one.
- If the current poster is no longer allowed or was removed, another takes its place at once.
- `pause()` is called when a known title starts. Afterwards, the rotation starts with a new poster.

**Fetching.** `IdleUpdater.run()` is a coroutine that keeps the cache ready:

- A list older than 24 hours is fetched again, and the details of a title older than 7 days. Lists are fetched only for the chosen kinds.
- One request at a time, through `run_in_daemon`.
- After a `CatalogError`, it continues with what it has and tries again 10 minutes later. Old entries stay in use until then.
- It looks again every hour, and at once after a change of settings or history.

**Done when** tests cover each bullet and each limit of the tables, including the day a film is released, a TMDB that never answers, and an evening of 100 changes of poster with a fixed random seed.

## Task 7: what the display shows

**Files:** `src/onesheet/idle_content.py`, `display_content.py`, `engine.py`

| Situation | Display |
|---|---|
| A known title plays | As today, whatever its rating |
| An unknown title plays, with an idle poster to show | The idle poster, with the question instead of its facts |
| An unknown title plays, without any | As today, the notice with the question |
| Nothing plays, first minute after the start | The "Welcome" notice |
| Nothing plays, with an idle poster to show | The idle poster |
| Nothing plays, no kind chosen | Dark |
| Nothing plays, kinds chosen but no poster yet | The "Welcome" notice |

- `DisplayState` gets `IDLE` and `DARK`. `DisplayContent` gets `ask`, with a question and a detail. A dark display has no marquee, facts, message or notice.
- The marquee is "Previously shown", "Coming soon" or "Just released".
- Facts, when they are known, as in the mockup's scenarios `previously-shown`, `coming-soon` and `just-released`: "Last played", "In theaters" or "Released", then "Runtime", then "Rated". Coming Soon has no runtime.
- `format_date(value, today)` gives "October 12", and "October 12, 2024" when the date is more than 300 days away.
- The question is worded as in the mockup's scenario `unknown-title`: "What are you watching?", then "Netflix is playing. Scan to show its poster, or open ADDRESS". Without an address, the idle poster keeps its facts and nothing is asked.
- The engine receives the idle posters and the settings through `set_idle(posters, settings)`. The first minute, the 10 minutes and the 30 minutes are fields of a frozen `Timing`, so the simulator can shorten them.

**Done when** a test covers every line of the table, and one follows an evening: start, idle posters, an unknown title with the question, a pick of a film above the limit, its end, then idle posters without that film.

## Task 8: service

**Files:** `web/app.py`, `web/routes.py`, `web/settings_routes.py`, `web/settings_view.py`, `runner.py`

| Request | Answer |
|---|---|
| `GET /api/settings` | The line of each page in the menu, and the values of each page |
| `PUT /api/settings/idle` | Saves the whole page. A value that isn't in the table of task 2 gives 422. |
| `GET /api/history` | The worded lines of the history page |
| `POST /api/history/remove`, `/restore` with `kind` and `tmdb_id` | 204, or 404 with "This can no longer be undone." |
| `POST /api/history/clear` | 204 |

- Pages never word or calculate anything. The menu says, for example, "Previously shown, coming soon · up to PG" and "4 titles", "1 title" or "Nothing yet". With no kind chosen, it says "Screen stays dark".
- A history line has the name, "TV show · 14+", "Played December 14" or "Played 6 times, last December 12", the small poster, and a note when a limit hides it: "Above your rating limit, not shown" or "No rating, not shown". Without cached details, it uses the reported name.
- A change applies to the display within one second, without a restart.
- The runner passes each state to the history through a hook given at its creation. Group its optional arguments in a small dataclass to stay within 5 arguments.
- If the updater fails with an exception, it is logged and the service stops with exit code 1, like the runner.
- The rule of epic 03 about other sites covers the new requests, including `PUT`. Test it on each.
- The database is closed last, when nothing uses it anymore.

**Done when** tests cover each request and bullet, and one starts the real server twice on the same file: the history and settings are still there the second time.

## Task 9: display page

**Files:** `web/templates/display.html`, `web/static/display.css`, `theme-modern.css`, `display.js`

- Copy the `.ask` part of the mockup, HTML and CSS. Its QR code follows the address, like the one of the notice.
- **Dark:** the whole page is black, with nothing lit and no animation running.
- Between idle posters, the power-on plays as it does today: when the title or the marquee changes. It doesn't play when the question appears or disappears under the same poster.
- The next idle poster is loaded before it is shown, as today. If one can't be loaded, the previous one stays instead of a notice with its name: that notice is only for a title that is playing.

**Done when** the mockup's scenarios `previously-shown`, `coming-soon`, `just-released` and `unknown-title` are drawn the same way at 1080 × 1920, and JavaScript tests cover the last two bullets. The reviewer compares them in a browser.

## Task 10: companion settings

**Files:** `web/templates/companion.html`, `web/static/companion.css`, `settings.js`, `history.js`

- **Tabs** "Display" and "Settings" at the bottom, as in the mockup. The search screen belongs to the first.
- **Display screen** when idle: the mockup's state `idle`, with the poster, its title, its kind and "Nothing is playing". When dark, only "Nothing is playing".
- **Settings menu** with only the pages that work: "When nothing is playing", "History" and "About". The link at the bottom of the display screen goes away.
- **When nothing is playing:** the mockup's `settings-idle`. Each change is saved at once, with no button. If saving fails, the control goes back to its previous value and one sentence says so. Leave out the link to "its own setting", which comes with epic 05.
- **History:** the mockup's `settings-history` and `settings-history-clear`, with undo after one removal. An empty history says "Nothing yet. Titles appear here after 10 minutes of play." and has no button to remove everything. The sentence about diagnostics is left out until they exist.
- Each screen has its own address, as in the mockup, so the back button works. Values are loaded again each time a screen opens.

**Done when** each screen looks like the mockup at 390 px wide, buttons and fields are at least 48 px high, and JavaScript tests cover a failed save, two quick changes where the first answer arrives last, and undo.

## Task 11: simulator and live command

- The simulator keeps its database in memory, so it never touches the real one. It starts with made-up history and lists that cover each kind, each level, a title without a rating and one without a poster. Draw the few extra posters as SVG, in the style of the existing ones.
- `--empty` starts without any, to see the first evening of a new display.
- `--fast` shortens the first minute to 5 seconds, and the 10 and 30 minutes of history to 10 and 30 seconds. The page of scenarios says when it is on.
- `--real-titles` fills Coming Soon and Just Released from TMDB, still with the database in memory.
- The live command opens the real database, and logs each saved play, each list that was fetched and each change of settings.
- Update `README.md`, `docs/engineering.md` and the first paragraph of `CLAUDE.md`. Record in [G4](../gaps.md#g4-rating-levels) what was learned, if anything.

**Done when** tests cover each bullet, and a test checks that the simulator never opens a file in the home folder.

## Finishing

Run every check, then the tests with the oldest supported Python: `uv run --isolated --python 3.11 pytest`. Fill in the Report, commit it and stop. Don't push or merge.

The reviewer then compares the new screens with the mockup in a browser, at both sizes, and asks the owner to run `--real-titles` with each rating limit to see how many upcoming films remain ([G4](../gaps.md#g4-rating-levels)).

## Report

*Filled in by the coder.*

- **Tasks done:** All eleven tasks, one commit each on `epic/04-idle-posters`.
- **Differences from the plan, and why:**
  - Task 1 split the files as listed. `DisplayContent` passes a content builder into `playing_content` to avoid a circular import, and `tmdb_parsing.py` holds `CatalogError` (all imports updated). `web/settings.css` holds the companion settings, history and tab styles so `companion.css` stays under 300 lines.
  - `Timing` lives in `display_content.py` so both `Engine` and `PlayCounter` can use it; `PlayCounter` accepts an optional `Timing`. `PlayCounter.update` takes an optional `player_name` because `Playback` has only the player identifier and `Play` keeps the player name. `RunnerOptions` groups the runner's optional `view_builder` and `on_state` hook.
  - `idle_posters(settings, history_titles, lists, today)` takes an `IdleLists` dataclass for the ordered Coming Soon and Just Released lists and cached details needed by Previously Shown.
  - `DisplayContent.ask` stores the question and a detail template with `{address}`. `build_display_view` fills in the companion address and hides the facts and question when there is no address; `CompanionKind.IDLE` was added for the companion's idle display.
  - `GET /api/settings` returns `pages` and `values.idle` (with `time_per_poster_seconds`); `PUT /api/settings/idle` returns 204. `IdleService` in `settings_routes.py` wires the engine, history, play counter and updater. `open_memory_database()` provides the simulator's in-memory database.
  - The simulator seeds made-up history and lists in `simulator/seed.py`, with six new SVG posters. `--real-titles` keeps the made-up history (its SVG posters still come from the simulator) but leaves both lists for TMDB and selects all three kinds so both are fetched; `--empty` skips seeding. `--fast` sets the three `Timing` values to 5, 10 and 30 seconds and the scenario page says so.
  - The live command uses `.onesheet/onesheet.db` in the supplied home folder and closes its connection at exit. Saved plays, fetched lists and settings changes are logged through the existing logging setup.
- **Not tested, or not certain:**
  - No real browser comparison was done here against the mockup at 1080 × 1920 and 390 px; the JavaScript logic is tested with Node and the reviewer still needs to compare the pages. Dark-screen CSS is in the modern theme only, since classic comes later.
  - No real TMDB token or network request was used; the release date rules, list fetching, cache and `--real-titles` paths were tested with fakes. G4 (how many upcoming titles remain under each rating limit) is still open for the owner to check with `--real-titles`.
  - No real Cast player, Raspberry Pi, phone QR scan or real terminal `Ctrl+C` was tried; the live command and server were tested with fakes and temporary home folders.
  - `--fast` was checked through the resulting `Timing` values and the scenario page, not through a full 10/30-second history run.
  - `uv run --isolated --python 3.11 pytest` passed: 531 tests passed, 1 Starlette/httpx deprecation warning.
- **Questions for the owner:** None.

## Review

*Filled in by the reviewer.*
