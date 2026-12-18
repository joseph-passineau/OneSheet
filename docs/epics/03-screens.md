# Epic 03: screens

**Branch:** `epic/03-screens`

## Goal

Something to look at: a service that follows the players, the display page, a basic companion to pick a title, and a simulator to try it all on a PC.

**Not in this epic:**

| Left out | Comes with |
|---|---|
| Idle posters, the question in the footer, history, settings pages, rating limit, dimming, dark screen, several posters per title | milestone 3 |
| Setup screens, entering the TMDB key, PIN, starting on boot, diagnostics download | milestone 4 |
| Classic theme | later |

When nothing is playing, the display shows the "Welcome" notice of epic 02.

## Before starting

- [x] Epic 02 is reviewed and merged.
- [x] The owner has approved this epic (2026-12-18), and:
  - [x] `segno` as a runtime dependency, for the QR code. FastAPI, Uvicorn and Jinja are already approved ([0009](../adr/0009-web-stack.md)).
  - [x] Biome as a development tool, to check the JavaScript and CSS. It needs Node.js on the developer's PC, never on the Pi.
  - [x] Barlow Semi Condensed as the bundled font. Its license is the SIL Open Font License 1.1.
  - [x] [0008](../adr/0008-simulation.md), the simulator.
- [x] The reviewer has added, so the coder never edits the checks:
  - [x] the JavaScript and CSS checks, and the JavaScript tests, to `tools/check.py` and the GitHub workflow
  - [x] the font with its license, and the official TMDB logo, in `src/onesheet/web/static/`

**Coder: if a box above is not ticked, stop and say so.**

## Order

| # | Task | Needs |
|---|---|---|
| 1 | [Shared Cast package](#task-1-shared-cast-package) | nothing |
| 2 | [Settling](#task-2-settling) | nothing |
| 3 | [Engine](#task-3-engine) | 1, 2 |
| 4 | [Runner](#task-4-runner) | 3 |
| 5 | [Web service](#task-5-web-service) | 4 |
| 6 | [Display page](#task-6-display-page) | 5 |
| 7 | [Companion page](#task-7-companion-page) | 5 |
| 8 | [Simulator](#task-8-simulator) | 6, 7 |
| 9 | [Live command and logs](#task-9-live-command-and-logs) | 5 |

## Decisions for every task

**One path for every title source.** A title source is a context manager that calls `record(entry)` with the `Entry` of epic 01. Live players, simulated scenarios and recordings all use it, so the rest of the service can't tell them apart.

**One place for threads.** PyChromecast calls back from its own threads. Only the runner (task 4) knows about threads and async code. The engine is plain, synchronous code, always called from the event loop.

```text
title source (threads) -> runner (event loop) -> engine (plain code)
                              |                      |
                        TMDB (worker thread)    display and companion views
                              |
                         web service -> display and phones
```

**Time.** The engine receives the current time as an argument. The service uses one `SystemTimeZone(tzinfo)` class in `src/onesheet/system_time.py`, which asks the computer for the offset of each date. `datetime.now().astimezone()` isn't enough: it keeps today's offset, so end times are wrong on the night the clocks change.

**Dependencies.** Add `fastapi`, `uvicorn`, `jinja2` and `segno` with `uv add`, in the task that first needs each. Use FastAPI's own `fastapi.sse`, not another library. Accept JSON, not forms, so `python-multipart` isn't needed. Add nothing else.

**Pages.** Plain HTML, CSS and JavaScript modules, with no build step and nothing loaded from another site except TMDB posters. Never put text in a page with `innerHTML`: use `textContent`, because titles come from outside.

**Guards.** Don't edit `tools/`, `.github/`, `package.json` or `biome.json`. If a check seems wrong, stop and say so. Biome checks the JavaScript and CSS, and `tools/check_pages.py` checks the rules for pages. Suppression comments and skipped tests are refused.

**Test data.** Invented titles only, as in `docs/mockup/scenarios.js`. Tests never use the network, except the computer's own address.

## Task 1: shared Cast package

**Goal:** the application and the probe read players with the same code.

Move, without changing behaviour:

| From | To |
|---|---|
| `Entry` and `Kind` in `probe/recording.py` | `cast/entries.py` |
| `probe/listener.py`, `probe/discovery.py` | `cast/listener.py`, `cast/discovery.py` |
| `cast_messages.py` | `cast/messages.py` |

Use `git mv` for whole files. Move their tests too. Import each name from its new place: leave no copies and no re-exports. The probe keeps its command, recording file, summary and sanitizer.

**Done when** nothing outside `onesheet.probe` imports from it, and every existing test passes with only its imports changed.

## Task 2: settling

**Goal:** no flicker. Between two episodes a player stops for a moment, and a new title takes a second or two to be found.

**File:** `src/onesheet/settling.py`

`Settling` keeps, for each player, the last `MatchedPlayback` worth showing. `update(current, now)` receives the current ones and returns the settled ones:

- A playback with a title is settled at once.
- When a player's playback has no title, or the player stops, its previous settled value stays until this has lasted **10 seconds** without a break. Then the unknown title is settled, or the player is removed.
- A player that has no previous value and an unknown title gives nothing until the 10 seconds have passed.
- Once a player is settled as unknown, it stays unknown while its unknown titles change, or while it stops for less than 10 seconds.
- An update to the same title, such as a new position or a pause, is settled at once.

**Done when** tests cover each bullet, a stop of 9 seconds and one of 10, and two players at once.

## Task 3: engine

**Goal:** hold everything that is going on, and say what to show.

**File:** `src/onesheet/engine.py`

`Engine` uses `PlayerTracker`, `Settling`, `choose` and `build_content`. It has no network, disk, clock or threads.

| Method | Effect |
|---|---|
| `handle(entry)` | Learns a player's name, applies a message, or notes a connection change |
| `match_requests(now)` | Returns the titles to look up, each only once |
| `match_finished(request, result, now)` | Stores the result |
| `pick(title, now)`, `pause_pick(now)`, `resume_pick(now)`, `end_pick()` | Manual pick |
| `state(now)` | Returns an `EngineState`: the choice, the display content, the name of the player and the name it reported |

**Lookups**

- A `MatchRequest` has the reported title without season and episode, and the duration in whole minutes. Two equal requests are the same lookup, so a new episode or a new position doesn't search again.
- Results are reused for 24 hours, then forgotten.
- After `CATALOG_ERROR`, the same request is made again 60 seconds later, as long as something still needs it.
- Until its result arrives, a playback has no title. Settling hides the wait.

**Players**

- An unknown player is named "A player" until its name is known.
- When a connection status is neither `CONNECTED` nor `CONNECTING`, the player counts as stopped if it isn't connected again within 2 minutes. Short Wi-Fi problems must not change the display.

**Manual pick**

- The snapshot is made from the settled playbacks.
- As soon as `choose` returns anything other than the pick, forget the pick. Otherwise it could come back later.
- Pausing, resuming or ending when there is no pick does nothing.

**Done when** tests cover each method and bullet, and one test follows an evening: a film, a pause, an unknown app, a pick, the end of the pick, then two TV episodes with a 5-second stop between them that the display never shows.

## Task 4: runner

**Goal:** the one place where threads and async code meet.

**Files:** `src/onesheet/runner.py`, `src/onesheet/feed.py`

`Feed` holds the latest value and gives it to any number of listeners:

- `publish(value)` does nothing when the value is equal to the last one.
- `listen()` is an async iterator. It gives the latest value at once, then each new one. A slow listener skips to the latest; nothing piles up.
- `close()` ends every iterator normally.

`Runner(engine, catalog, clock)`:

- `record(entry)` can be called from any thread, and passes the entry to the event loop with `call_soon_threadsafe`. After the loop has closed, it does nothing.
- After each change, and at least once per second, it asks the engine for its state and publishes the views to two feeds, `display` and `companion`.
- It runs lookups in worker threads, at most two at a time, so a slow TMDB never delays a pause.
- If the runner fails with an exception, it logs it and the service stops with exit code 1. It must never continue with a frozen display.

**Done when** tests cover each bullet, including 1,000 entries recorded from several threads in the right order for each player, and a catalog that takes long to answer while a pause goes through. Tests wait for events, never for a fixed time.

## Task 5: web service

**Goal:** the pages, live updates and changes.

**Files:** `src/onesheet/web/app.py`, `views.py`, `server.py`, `address.py`, with templates and static files in `src/onesheet/web/`

| Request | Answer |
|---|---|
| `GET /` | The companion |
| `GET /display` | The display |
| `GET /events/display`, `GET /events/companion` | Live views, as an event named `content` |
| `GET /code.svg` | The QR code of the companion |
| `GET /api/search?name=` | Up to 20 different titles |
| `POST /api/pick` with `kind` and `tmdb_id` | Gets the details, then picks |
| `POST /api/pick/pause`, `/resume`, `/end` | Changes the pick |

- **Views** are Pydantic models built from `EngineState` by plain functions in `views.py`. The display view has the fields of `DisplayContent`, with the full address of the poster, the address of the companion and whether to show the code. The companion view has a `kind` (`detected`, `manual`, `paused`, `unknown`, `near` or `nothing`) and the worded lines of the mockup. The pages never word or calculate anything.
- **Posters** come straight from TMDB: size `original` on the display, `w185` in the companion. The function that builds the address is an argument of the app, so the simulator can use its own.
- **Search** removes doubles with the function already in `matching.py`; make it public. A blank name returns nothing, without asking TMDB.
- **Errors:** a `CatalogError` gives status 502 and "TMDB could not be reached. Try again." Details go in the log, not in the answer.
- **Other sites:** a page from another site, opened on the same phone, must not change the display. Refuse with 403 any request other than `GET` or `HEAD` whose `Origin` header is present and has a different host and port than `Host`.
- **Address:** the computer's address on the home network, checked again every minute because it can change ([G7](../gaps.md#g7-changing-address)). Find it with a UDP socket connected to `192.0.2.1`, which sends nothing. Without an address, replace a notice that shows the code with the mockup's `setup-no-network` notice.
- **QR code:** made with `segno`, for `HTTP://ADDRESS:PORT/` in capitals, with error correction L and no boost, so it stays as small as possible. Leave out port 80.
- **Stopping:** open live streams would otherwise block the stop and print an error. Use a `uvicorn.Server` subclass whose `shutdown` closes the feeds first, then calls the original, with `timeout_graceful_shutdown=2`. This was tried with FastAPI 0.168.3.
- Turn off FastAPI's documentation pages and Uvicorn's access log.

**Done when** tests cover each request, each kind of view and each bullet. One test starts the real server on a free port, opens a live stream, receives a change, and stops in less than 2 seconds without an error in the log.

## Task 6: display page

**Goal:** the modern display, as in the [mockup](../mockup/README.md).

**Files:** `web/templates/display.html`, `web/static/display.css`, `theme-modern.css`, `display.js` and small modules beside it

- Copy the HTML and CSS of the mockup's display, not its controls. Replace the font with the bundled one, in `web/static/fonts/`, through `@font-face`: regular (400), semi-bold (600) and bold (700). Leave out the parts for idle posters and the classic theme.
- Copy the marquee fitting. Fit it again once the font has loaded and when the size changes.
- **Posters are never cropped.** Load the new poster completely before replacing the old one. If another view arrives meanwhile, only the latest counts. If a poster can't be loaded, show the title's name in the notice instead.
- **Power-on** plays only when the poster's title or the marquee changes, never when only a time changes.
- **Connection:** the browser reconnects by itself after a network problem. If the `EventSource` ends up closed, open a new one after 5 seconds. Meanwhile, keep the last picture.
- Logic that doesn't need a page, such as deciding whether to play the power-on, goes in its own module, with tests in `tests/web/*.test.js` run by Node's own test runner.

**Done when** every scenario of the mockup that belongs to this epic is drawn the same way at 1080 × 1920, and the JavaScript tests cover the bullets that don't need a page. The reviewer compares the screens in a browser.

## Task 7: companion page

**Goal:** see what is on the display, and pick a title from a phone.

**Files:** `web/templates/companion.html`, `web/static/companion.css`, `companion.js` and small modules beside it

- **Display screen:** the mockup's `now` screen in its states `cast`, `manual`, `paused`, `unknown`, `near` and nothing playing, with the same wording and buttons. It follows `/events/companion`.
- **Search screen:** search starts 300 ms after the last key, from 2 characters. An answer to an older search is ignored. Tapping a title picks it at once and returns to the display screen. Show "No title found…" as in the mockup, and an error as one sentence.
- **About screen:** version, TMDB logo (`web/static/tmdb-logo.svg`, unchanged) and the exact notice of the mockup, required by TMDB. Reach it with a link at the bottom of the display screen. There is no settings tab yet: leave out what doesn't work.
- Each screen has its own address (`#now`, `#search`, `#about`), so the phone's back button works.
- While a change is being sent, its button is disabled, so a double tap does it once.
- Titles, names and addresses with accents, `&`, `<` and quotes appear exactly as written.

**Done when** every state looks like the mockup at 390 px wide, buttons and fields are at least 48 px high, and tests cover the search timing and the ignored older answer.

## Task 8: simulator

**Goal:** see the real service and pages on a PC, without a Pi, a player or a TMDB token ([0008](../adr/0008-simulation.md)).

**Files:** `src/onesheet/simulator/`

`python -m onesheet.simulator [--port 8080] [--lan] [--real-titles] [--recording FILE]`

- It starts the same service with a simulated title source and a made-up catalog. Its posters are the mockup's, copied into the simulator.
- It listens only on this PC, unless `--lan` is given to try a phone.
- `/simulator` has one button per scenario, and links to the display and the companion:

  | Scenario | What the simulated player sends |
  |---|---|
  | Film from the start | A known film at 0:00 |
  | Film in the middle | The same film, 1 hour in |
  | Paused | The same film, paused |
  | Nearly finished | The same film, 3 minutes before the end |
  | TV episode | A known show, with season and episode |
  | Next episode | The episode stops, and the next one starts 5 seconds later |
  | Unknown title | Netflix, without a title |
  | Near match | A title that differs slightly from a known one |
  | Two players | A film in the middle, then a TV episode on another player |
  | Nothing | Every player stops |

- The scenarios are written as `Entry` lists by plain functions. The tests of the engine use the same functions.
- `--real-titles` uses TMDB, with the token of `ONESHEET_TMDB_TOKEN`, so search and posters are real. A missing token gives the same message as the match command.
- `--recording FILE` replays a probe recording instead, with today's times and pauses of at most 5 seconds between entries.
- The live command never loads the simulator.

**Done when** tests start each scenario and check the resulting display view, and `docs/engineering.md` has a short section on running the simulator.

## Task 9: live command and logs

**Goal:** the same thing with real players.

**Files:** `src/onesheet/__main__.py`, `src/onesheet/log_files.py`

`python -m onesheet [--port 8080] [--host ADDRESS ...]`

- It follows every player found, using the title source of task 1. `--host` works as in the probe.
- It listens on the home network, and prints the addresses of the display and the companion.
- The TMDB token comes from `ONESHEET_TMDB_TOKEN` until setup exists (milestone 4). When it is missing, explain what to do and return 1.
- A port already in use or a missing network gives one clear sentence, not a traceback.
- **Logs** go to `.onesheet/logs/` in the user's home folder, never in the project, in 10 files of at most 5 MB each. They contain every raw message, each match and each change of the display ([0006](../adr/0006-local-diagnostics.md)). Other libraries log from `INFO`, so their network details stay out.
- The token never appears in the log files. Test this with every logger at `DEBUG`.
- `Ctrl+C` stops everything in less than 10 seconds.

**Done when** tests cover each bullet with fakes, and the README explains how to start the simulator and the live command. The coder has no player, so write under "Not tested" that no real player was used.

## Finishing

Run every check, fill in the Report, commit it and stop. Don't push or merge.

The reviewer then compares every scenario with the mockup in a browser, at both sizes, before accepting.

## Report

*Filled in by the coder.*

- **Tasks done:** All nine tasks, one commit each on `epic/03-screens`.
- **Differences from the plan, and why:**
  - `origin/main` (9911878) did not yet contain the epic document or the approved
    checks, font, logo and Biome setup. Those were on `docs/epic-03` (c08edf6), so I
    branched `epic/03-screens` from that commit, which is `main` plus the epic approval.
  - `matching.py`'s `_merge_same_title` became public as `merge_same_title` for the
    search endpoint.
  - The QR code disables Micro QR (`micro=False`) so it is a standard 21-module code
    matching `setup-qr.svg`, while keeping error correction L, no boost and capitals.
  - The companion's About back link says "Display", since there is no settings tab yet;
    the nothing-playing companion state omits the idle poster, since idle posters are
    not in this epic.
  - Simulator without `--lan` gives the app the local address `127.0.0.1` for the QR
    code, because it listens only on this PC; with `--lan` it uses the home address.
  - The runner received an optional view builder, `notify_change`, a readiness event
    and an early-entry queue so the live source can start before the event loop does.
  - Logging redacts the TMDB token in formatted output and drops third-party debug
    records, even if another logger is later set to DEBUG.
- **Not tested, or not certain:**
  - No real player was used: Cast discovery, following players and `--host` were tested
    with fakes only.
  - The real browser comparison against the mockups was not done here; the logic of
    power-on, poster loading, reconnection and search timing is tested with Node.
  - No real TMDB request was made in the new tests; the missing-token path is tested,
    and the live/simulator TMDB success paths use fakes.
  - Scanning the generated QR code with a phone was not tested.
  - Ctrl+C cleanup was tested with a fake server raising `KeyboardInterrupt`, and the
    real server stop was tested with live streams in task 5; a real OS interrupt on the
    Pi was not tried.
  - Replaying an actual probe recording file was not tried; only the retiming rules and
    simulated source were tested.
- **Questions for the owner:** None.

## Review

**Changes needed** (2026-12-18). The plan was followed, no check was weakened, the four new dependencies are the approved ones, and no private data was found. The display was compared with the mockup at 1080 × 1920 in six situations: same layout, sizes and colours. The companion was checked at 390 px in all its states, against the text and structure of the mockup. Of 26 deliberate breakages, the tests caught 21. Problems 1 to 6 were reproduced by running the code.

Fix every **must fix**, one commit each, starting with a test that fails.

- [x] **Must fix 1: the display can show the wrong poster.** `display.js`, `renderPoster`. Poster A is shown and B is loading. If A comes back before B has loaded, the branch `poster.url === shownPosterUrl` returns without cancelling B. B then replaces A, under the facts of A, until the title changes. In that branch, call `posterLoader.invalidate()` and forget the pending address. Move the choice of what to do with a poster (keep, wait, load, show the failure) to `display_logic.js`, so that a Node test can cover A, B, A.
- [x] **Must fix 2: the QR code keeps an old address.** `display.js`, `renderNotice`, and `display.html`. The image is loaded once, with the page. When the address of the computer changes, the written address changes but the code doesn't, so phones open the wrong page. If there was no address when the page opened, the image stays broken. Load the code again whenever `companion_address` changes, for example with the address as a query in the image's address. Test the function that builds it with Node.
- [x] **Must fix 3: a manual pick ends an hour off on the night the clocks change.** `engine.py`. With Toronto's rules, a pick of 2 h 12 started at 1:00 AM ends after 1 h 12 on March 14, 2027, and after 3 h 12 on November 1, 2026. `picked_at + runtime` in `estimated_end` is calculated in local time. Keep every time inside the pick in UTC: convert `now` in `pick`, `pause_pick` and `resume_pick`. Keep the time zone of `now` for what is displayed. Test both nights with a `tzinfo` class whose offset changes, as in epic 02, without a new dependency.
- [x] **Must fix 4: an entry can be lost while the service starts.** `runner.py`, `record`. A thread reads `self._loop` as `None`, then waits for the lock while `run` starts. It then finds `_started` true and returns without passing the entry on. A player's name or its only message about a film can disappear. Read the loop and decide inside the same lock, and set the loop inside that lock in `run`. Test with a thread held between the two.
- [x] **Must fix 5: an error while handling an entry doesn't stop the service.** `runner.py`, `_on_entry`. An exception in `engine.handle` only reaches asyncio's own error handler. The runner continues with a display that may be frozen, which the plan forbids. Keep the exception in `_failure` and wake the runner, as `_lookup_done` does. Also, `_handle_connection` in `engine.py` raises `TypeError` when `status` is a list or a dictionary: treat anything that isn't text as not connected. Test both.
- [x] **Must fix 6: stopping waits for TMDB.** `runner.py`, `_lookup`, and the searches and details in `web/app.py`. `asyncio.to_thread` uses threads that Python waits for before exiting. With a catalog that takes 20 seconds to answer, the stop took 20 seconds. Each TMDB request may take 10 seconds and a match needs several, so `Ctrl+C` can take longer than the 10 seconds allowed. Run these calls in daemon threads, through one shared helper that passes the result or the exception to the event loop, and does nothing if the loop has closed. Keep at most two matches at a time. Test that the real server stops in less than 3 seconds while a lookup is blocked, and release the lookup at the end of the test.
- [x] **Must fix 7: after a restart on the Pi, the port can look taken when it is free.** `__main__.py`, `_port_is_free`. On Linux, a port whose connections were just closed refuses a plain `bind` for about a minute. Uvicorn avoids this with `SO_REUSEADDR`, but this check doesn't. Set `SO_REUSEADDR` before `bind`, except on Windows, where it would allow a port that is really in use. This one comes from reading the code: it can't be reproduced on Windows.
- [x] **Must fix 8: five rules are not tested.** All tests still pass with each of these changes. Write the expected values as plain numbers, not with the constants of the code.
  - `engine.py`: a lost player stops after 1 minute instead of 2. Test just before 2 minutes and at 2 minutes, then the 10 seconds of settling.
  - `engine.py`: the snapshot of a pick is made from the playbacks before settling. Pick while a film is being held by settling, and check that the same film coming back doesn't end the pick.
  - `feed.py`: `publish` sends a value equal to the last one. Check that a waiting listener receives nothing.
  - `runner.py`: the state is refreshed every 30 seconds instead of every second. Check the interval that is used without waiting for it.
  - `web/address.py`: the address is checked every 6,000 seconds instead of 60. Same method.
- [x] **Must fix 9: `CLAUDE.md` still says that the screens are next.** Update its first paragraph: the service, the display, the companion and the simulator exist. Idle posters, history and settings are next.
- [x] **Suggestion 1:** `display.js`: a poster that failed to load is never tried again, so a short network problem hides it for the whole film. Try again after 60 seconds, as long as the same poster is wanted. Keep the notice until it has loaded.
- [x] **Suggestion 2:** duplicated code. `_local_clock` and `DEFAULT_PORT` are both in `__main__.py` and `simulator/command.py`: move the clock to `system_time.py`. `_base_url` in `__main__.py` repeats the port 80 rule of `companion_address`: use that function. The two feeds are closed in three places: give `Runner` one public `close_feeds`.
- [x] **Suggestion 3:** `simulator/command.py`: when the port is in use, the simulator prints its address, then a system error. Use the check and the sentence of the live command. Giving a folder to `--recording` ends in a `PermissionError` traceback: catch `OSError`.
- [x] **Suggestion 4:** `companion.css`: the TMDB logo fills the width of the page and is larger than the name of the application. Limit it to about 160 px wide.
- [x] **Suggestion 5:** `companion.js`: after a pick, the search screen keeps the old text and results. Empty it, so the next search starts clean.

**Not verified:** a real player, a real TMDB request through the service, a phone scanning the code, a real `Ctrl+C` in a terminal, and a Raspberry Pi.

### Check of the fixes

**Changes needed** (2026-12-18). Must fix 1 to 9 and the five suggestions work: every case that failed now gives the expected result, the server stops in 0.2 seconds while TMDB is blocked, and the pages were checked again in a browser. Of 16 new deliberate breakages, the tests caught 14. Three small problems remain, all in the fixes or beside them.

- [x] **Must fix 10: a check is bypassed.** `background.py`. `WORKER_ERRORS = (Exception,)` hides from Ruff that every exception is caught, which its rule `BLE001` refuses. Bypassing a check is never allowed, even when the code is right: say so in the report instead. Catching everything is needed here, because the error is passed on. Remove the constant, write `except Exception as error:`, and log it in that block with `_LOGGER.debug("A background call failed", exc_info=True)`. Ruff accepts a catch that logs the exception.
- [x] **Must fix 11: two fixes are not protected by a test.** All tests still pass with each of these changes.
  - `runner.py`: `record` drops the entries received before `run` starts, instead of keeping them. Record a player and a film from a thread before starting the runner, then check that the film is displayed.
  - `background.py`: the thread is started with `daemon=False`. Python would then wait for TMDB before exiting. Check inside the function given to `run_in_daemon` that its thread is a daemon.
- [x] **Must fix 12: a failure during the start is not logged.** `runner.py`, `run`. The entries received early are handled before the `try`, so an exception there stops the service without "The runner failed" in the log. Move that loop inside the `try`. Test it with an engine that fails on an early entry.

**Not verified:** the same as above, and must fix 7 on Linux.

### Verdict

**Accept** (2026-12-18). All twelve must-fix items and five suggestions are fixed. All checks pass, every case that failed now gives the expected result, and no check was weakened. The two breakages that went unnoticed are now caught.

**Left for later:** `test_early_entry_failure_is_logged` in `tests/test_runner_start.py` has no time limit. If `record` ever loses early entries again, it waits forever instead of failing. Put its `runner.run()` inside `asyncio.timeout(5)` the next time this file changes.

**Not verified:** a real player, a real TMDB request through the service, a phone scanning the code, a real `Ctrl+C` in a terminal, and a Raspberry Pi, including must fix 7 on Linux.
