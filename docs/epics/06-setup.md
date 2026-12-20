# Epic 06: setup from the phone

**Branch:** `epic/06-setup`

## Goal

Someone starts OneSheet for the first time with nothing configured, scans the code on the display, answers five questions on their phone, and the show starts. No keyboard, no file to edit, no environment variable. Everything in this epic runs and is tested on a PC.

**Not in this epic:**

| Left out | Comes with |
|---|---|
| Installer, start on boot, full screen, updates | epic 07 |
| Turning the screen itself off instead of showing black ([G5](../gaps.md#g5-kiosk-setup-on-current-raspberry-pi-os)) | epic 07, once tried on a real Raspberry Pi |
| User guide on GitHub Pages | epic 07, with the installer it explains |
| Classic theme, and the theme page | later |

## Before starting

- [x] Epic 05 is reviewed and merged.
- [x] The owner has approved this epic (2026-12-19), and:
  - [x] [0012](../adr/0012-key-and-pin.md), where the key and the PIN are kept
  - [x] [0013](../adr/0013-rotation-in-the-page.md), turning the image in the page
  - [x] the new screens of the mockup: "Turn the image" as the first step, the "Screen" page, and the new PIN field

No new dependency is needed.

**Coder: if a box above is not ticked, stop and say so.**

## Order

| # | Task | Needs |
|---|---|---|
| 1 | [Make room](#task-1-make-room) | nothing |
| 2 | [Settings pages](#task-2-settings-pages) | 1 |
| 3 | [Key and language](#task-3-key-and-language) | 2 |
| 4 | [Start with nothing](#task-4-start-with-nothing) | 3 |
| 5 | [Players to follow](#task-5-players-to-follow) | 2 |
| 6 | [Turning the image](#task-6-turning-the-image) | 2 |
| 7 | [First setup](#task-7-first-setup) | 3, 4, 5, 6 |
| 8 | [Setup screens](#task-8-setup-screens) | 7 |
| 9 | [PIN](#task-9-pin) | 7 |
| 10 | [New settings pages of the companion](#task-10-new-settings-pages-of-the-companion) | 8, 9 |
| 11 | [Diagnostics](#task-11-diagnostics) | 9 |
| 12 | [Simulator and documents](#task-12-simulator-and-documents) | 10, 11 |

## Decisions for every task

The decisions of [epic 04](04-idle-posters.md#decisions-for-every-task) and [epic 05](05-burn-in-and-posters.md#decisions-for-every-task) still apply. In addition:

**The key and the PIN are secrets.** They never appear in a log, an exception, a page, a view, an answer of the service, or the diagnostics file. This includes the 422 answer of FastAPI, which repeats the refused value: check these two values by hand, and answer with a sentence that doesn't contain them. A test for each request searches the answer and the log for a made-up key and PIN.

**A change applies without a restart.** This includes the key, the language and the players.

**The mockup is the reference** for the wording, order and look of every new screen.

## Task 1: make room

**Goal:** these files are near the limit of 300 lines. Split them first, without changing any behaviour.

| From | To |
|---|---|
| `engine.py` | `engine.py` and `match_results.py` (the cached results and the pending lookups) |
| `web/app.py` | `web/app.py` and `web/origin.py` (refusing changes from other sites) |
| `web/settings_view.py` | `web/settings_view.py` and `web/history_view.py` |
| `simulator/command.py` | `simulator/command.py` and `simulator/offline.py` (poster addresses, offline clients) |

Leave no copies and no re-exports.

**Done when** every existing test passes with only its imports changed.

## Task 2: settings pages

**File:** `src/onesheet/settings.py`

| Page | Field | Values | Default |
|---|---|---|---|
| `screen` | `rotation` | `none`, `right`, `left`, `half` | `none` |
| `language` | `posters` | `en-CA`, `fr-CA` | `en-CA` |
| `players` | `followed` | a list of player identifiers, at most 100 and without repeats, or null | null |
| `setup` | `done` | true, false | false |

- `followed` as null means that nobody has chosen yet: follow every player, except those whose `cast_type` is `audio` or `group`.
- The pages are saved and read like the existing ones.

**Done when** tests cover each default, each refused value, and one damaged page beside the good ones.

## Task 3: key and language

**Files:** new `src/onesheet/token_store.py` and `live_catalog.py`; `tmdb.py`, `log_files.py`, `engine.py`, `idle_updater.py`, `title_cache.py`

**`TokenStore(folder, environment)`**

- `token` gives the environment variable if it is set, otherwise the content of `tmdb-token`, otherwise `None`.
- `save(token)` writes another file, then renames it. On Linux, only the owner of the file can read it, from the moment it is created.
- `from_environment` says whether the variable is used. The key can't be replaced then.

**`check_token(token)`** asks `GET /3/authentication`, which answers [200 or 401](https://developer.themoviedb.org/reference/authentication-validate-key).

| Result | Sentence |
|---|---|
| 200 | none, the key is good |
| 401 | "TMDB refused this key. Copy it again." |
| 32 characters, only digits and a to f: don't ask TMDB | "This is the shorter code. Copy the API Read Access Token, the longer one." |
| Empty, over 1000 characters, or with a space inside: don't ask TMDB | "This doesn't look like a TMDB key. Copy it again." |
| Anything else | "TMDB could not be reached. Try again." |

Spaces and line breaks around the key are removed first.

**`LiveCatalog`** is the catalog given to the runner, the updater and the routes. It passes each call to a `TmdbCatalog` made for the current key and language.

- Without a key, every call raises a `CatalogError`, "No TMDB key yet".
- `use(token, language)` replaces the catalog. A request already running finishes with the old client, which is closed afterwards, never during it.
- The log hides every key used since the start, not only the first one. A key is hidden before its first request.

**Changing the language** keeps history and settings. The engine forgets its match results, the idle lists are built again in the new language, and a title playing by hand is fetched again. Until a title exists in the new language, the old one may stay on the display.

**Done when** tests cover each bullet and sentence, a key replaced during a request that is running, and a log without either key.

## Task 4: start with nothing

**Files:** `__main__.py`, `web/lifespan.py`, new `src/onesheet/player_source.py`

Today, the service stops at once without a key or a network. From now on it starts, and waits.

- **Without a key:** the service runs with the empty `LiveCatalog`. No request is sent, and no warning is repeated every second in the log.
- **Without a network:** the display already has its "No network connection" notice. The address is checked every 5 seconds while there is none, and every minute otherwise.
- **`PlayerSource`** starts the `PlayerRecorder` when an address appears. When the address changes, it stops it and starts a new one. An `OSError` at the start is logged, and tried again 30 seconds later. It stops with the service, within 10 seconds.
- Stopping and starting a `PlayerRecorder` blocks: never do it on the event loop.
- A port already in use, or a database that can't be opened, still prints its sentence and gives exit code 1.
- The command prints the addresses when they are known, and again when they change.

**Done when** tests cover each bullet with fake addresses and recorders: no network then a network, a new address, a start that fails twice, and a stop during a start.

## Task 5: players to follow

**Files:** `engine.py`, new `src/onesheet/players.py`, `web/routes.py`

- `PlayerList` remembers each player seen since the start: identifier, name, `cast_type`, and whether it is connected. It learns from the entries the engine already receives.
- A player that isn't followed is ignored by the engine, as if nothing was playing on it. Its messages are still read, so following it again shows its title at once, and diagnostics can show them.
- With `followed` as null, the rule of task 2 applies. Once the owner has chosen, a new player isn't followed until it is ticked.
- `GET /api/players` gives every known player, sorted by name, with `followed`. A followed player not seen since the start is in the list too, under its saved name: save the names beside the identifiers.
- `PUT /api/settings/players` saves the whole list.

**Done when** tests cover each bullet, a speaker and a group before and after the choice, and a player ignored during its film, then followed again.

## Task 6: turning the image

**Files:** `web/display_view.py`, `web/static/display.js`, `display_logic.js`, `display.css`

- The display view carries `rotation`. The page turns the whole display, and scales it to fit: with `right` and `left`, the width of the window gives the height of the display.
- `right` is a quarter turn clockwise, `left` a quarter turn counterclockwise, `half` a half turn.
- It applies at once, without the power-on effect, and stays after a reload.
- The image shift, fades, notices and long marquee labels work in each direction.
- The page hides the mouse cursor.
- `PUT /api/settings/screen` saves it.

Write the calculation in `display_logic.js`, where Node can test it.

**Done when** JavaScript tests cover the four directions in a 1920 × 1080 window and in a 1080 × 1920 window. The reviewer checks them in a browser.

## Task 7: first setup

**Files:** new `src/onesheet/web/setup_routes.py`; `engine.py`, `display_content.py`, `web/display_view.py`

**What the display shows** until `setup.done` is true, whatever is playing and whatever the hour:

| Situation | Notice of the mockup |
|---|---|
| No network | "No network connection" |
| No phone has opened the companion yet | "Set up your display", with the code |
| A phone has opened it | "Almost showtime" |

- A phone counts while its companion page is open, and for 2 minutes after. Then the code comes back, in case someone closed the page too early.
- Nothing is added to history, and no poster is downloaded, before setup is done.

**The requests**

| Request | Answer |
|---|---|
| `GET /api/setup` | `done`, `has_key`, `key_from_environment`, and the values of each step |
| `PUT /api/key` | 204 when the key is good and saved, otherwise 422 with the sentence of task 3, or 502 when TMDB can't be reached |
| `POST /api/setup/done` | 204, or 409 with "Add your TMDB key first." when there is none |

- The other steps use the existing settings requests.
- The settings requests of each page are the same before and after setup. Don't write a second version.
- When setup ends, the display goes to its usual first minute, and the idle posters start loading. `done` never goes back to false.
- The rule about other sites covers the new requests. Test it on each.

**Done when** tests cover each line of both tables and each bullet, and one goes through the five steps from an empty folder to the first idle poster, with a fake TMDB.

## Task 8: setup screens

**Files:** `web/templates/companion.html`, `web/static/companion.js`, new `setup.js`

- Until setup is done, the companion opens on "Turn the image", and the tabs are hidden. Any other address leads there too.
- Each step saves when it is left with its main button, except turning the image, which applies at each tap.
- "Back" never loses anything. After a reload, setup continues at the first step without an answer saved in this setup.
- The key step is skipped when the key comes from the environment. The steps are then "1 of 4" to "4 of 4".
- While the key is checked, the button is disabled and says "Checking…". The field is never filled again with the saved key.
- The list of players is refreshed every 3 seconds while its step is open. A refresh never changes a box the person has touched. With no player found, it says "No player found yet. Turn on your TV or your Chromecast." and setup can still be finished.
- Two phones at once: when setup ends on one, the other goes to the display tab.

**Done when** each screen looks like the mockup at 390 px wide, and JavaScript tests cover each bullet.

## Task 9: PIN

**Files:** new `src/onesheet/pin.py` and `web/pin_routes.py`; `settings.py`, `__main__.py`, `web/app.py`

The rules are in [0012](../adr/0012-key-and-pin.md).

| Request | Answer |
|---|---|
| `POST /api/pin/open` | 204 and a cookie, 403 with "Wrong PIN.", or 429 with "Too many tries. Wait one minute." |
| `PUT /api/pin` | 204. Sets, replaces or removes the PIN. 422 unless it has 4 to 6 digits. |

- **Protected:** every request for settings, history, players, the key and diagnostics, to read or to change. Without an open session, they answer 401.
- **Never protected:** the two pages, live views, posters, search, picking, pausing, ending, and "Light up".
- Protect by default: a new request under `/api/` needs the PIN unless it is in the list of open ones. A test goes through every route of the application and fails when one is in neither group.
- The cookie holds a random value of 32 bytes, with `HttpOnly` and `SameSite=Strict`. Compare hashes with `hmac.compare_digest`.
- Setting or changing the PIN closes every other session. `--remove-pin` removes it and stops, and works while the service is running.
- During setup there is no PIN.

**Done when** tests cover each bullet, the 30 minutes to the second, the fifth wrong try, and a clock that jumps.

## Task 10: new settings pages of the companion

**Files:** `web/templates/companion.html`, `web/settings_view.py`, new `settings_screen.js`, `settings_players.js` and `settings_access.js`, new `pin_screen.js`

- The pages "Screen", "Players" and "Language, PIN and TMDB key" of the mockup, with the same change controller as the others.
- The menu has every line of the mockup except Theme. The service words them:

| Page | Line |
|---|---|
| `screen` | "Image not turned", "Image turned right", "Image turned left" or "Image upside down" |
| `players` | "Following 2 of 3", or "No player found yet" |
| `access` | "English (Canada) · no PIN", or "Français (Canada) · PIN on" |

- When a request answers 401, the PIN screen appears, then the page that was asked for. A wrong PIN empties the field and says why.
- The PIN field and its button appear when the box is ticked. Unticking it removes the PIN at once.
- A key from the environment can't be replaced: the field is replaced by "This key comes from the computer's environment."

**Done when** each screen looks like the mockup at 390 px wide, buttons and fields are at least 48 px high, and JavaScript tests cover each bullet.

## Task 11: diagnostics

**Files:** new `src/onesheet/diagnostics.py` and `web/diagnostics_routes.py`, new `diagnostics.js`

**On the page:** for each known player, its name, its app, how long ago its last message came, whether a title was reported, and its last raw message of each type. Kept in memory only, at most 100 KB per message.

**The file:** `GET /api/diagnostics` gives a ZIP archive, `onesheet-2026-12-19.zip`:

| Content | Detail |
|---|---|
| `logs/` | Every log file |
| `report.json` | Version of the app, of Python and of the system, model of the device when `/proc/device-tree/model` exists, time since the start, settings, players, number of titles in history, number and size of stored posters |

- The archive never contains the key, the PIN or its hash, the database, or the token file. Before it is sent, its content is searched for the current key. If it is there, the request fails with "The report could not be made safely." and the log says which file, without the key.
- It is made in a daemon thread, in a temporary file deleted once it is sent, or when the phone disconnects.
- The sentence of the mockup about what the file contains is above the button.

**Done when** tests cover each bullet, one with a key written in a log on purpose, and one with 50 MB of logs.

## Task 12: simulator and documents

- `--setup` starts the simulator with nothing configured: no key, no choice, and three made-up players, one of them a speaker. Any key made of `made-up` followed by a word is accepted, so nobody types a real one. Without `--setup`, setup is already done.
- The scenario page gets two buttons: "Network lost" and "Network back".
- The simulator never reads or writes `.onesheet/tmdb-token`.
- Update `README.md` ("Run it live" no longer needs the variable), `docs/engineering.md`, `docs/glossary.md`, `docs/mockup/README.md` and the first paragraph of `CLAUDE.md`.

**Done when** tests cover each bullet.

## Finishing

Run every check, then the tests with the oldest and the newest supported Python: `uv run --isolated --python 3.11 pytest`, then the same with `3.13`, the version of Raspberry Pi OS. Fill in the Report, commit it and stop. Don't push or merge.

Then the owner tries two things:

- the simulator with `--setup --lan`, going through setup on a real phone
- `python -m onesheet` without the variable, with the real TMDB key typed on the phone

## Report

*Filled in by the coder.*

- **Tasks done:** All 12 tasks, in order, each with its own commit. Every check passed (`uv run python -m tools.check`), and the full test suite passed on Python 3.11.18 and 3.13.18: 880 passed on each, with only the existing deprecation warnings from Starlette and `httpx` cookies.
- **Differences from the plan, and why:** The setup JavaScript was split into `setup_state.js`, `setup_actions.js`, `setup_context.js` and `setup_players.js` to stay within the JavaScript function and file limits. Task 12 extracted the view builder from `web/app.py` into `web/view_builder.py` so the application module stays within the 300-line limit. The simulator's `--setup` mode ignores `ONESHEET_TMDB_TOKEN` so the setup key step is always shown with no key; `--real-titles` still uses the variable. The network buttons change the simulator's `AddressTracker` address, so the display shows its no-network notice during setup and the companion code disappears.
- **Not tested, or not certain:** Nothing was tried on a real phone, Raspberry Pi, Chromium display or real Cast player. The device model read from `/proc/device-tree/model` is covered with a temporary file, not on a Pi. Diagnostics was not downloaded across a real phone disconnect; its 50 MB, secret-in-log and stream-close cases are covered by tests. TMDB itself was not called in tests. The owner still needs to run `uv run python -m onesheet.simulator --setup --lan` through setup on a phone, and `uv run python -m onesheet` with a real key typed on the phone.
- **Questions for the owner:** None.

## Review

**Changes needed**, 2026-12-19. The whole branch was read, every check passed, and all 880 tests passed on Python 3.11 and 3.13. Each problem below was reproduced, unless it says otherwise.

What works well: setup from the first screen to the last, the wording and layout of the mockup, the turned image in the four directions and both window shapes, a language change during a film, and the PIN's 30 minutes and five tries.

Fix them in order, one commit each, with a test that fails without the fix.

- [x] **Must fix 1: checking a key freezes the whole service.** `web/setup_routes.py`, `api_put_key`. `checker(raw)` asks TMDB on the event loop. With an answer that takes 2 seconds, another request waited 2 seconds. Without internet it can be 10 seconds or more, and the display stops too. Use `run_in_daemon`, as `api_search` does. Test that another request is answered while a key is being checked.
- [x] **Must fix 2: a key with an unusual character gives error 500.** `tmdb.py`, `check_token`. Copying on a phone often adds one. "…", an accent and an invisible space (U+200B) all raise `UnicodeEncodeError`. Accept only visible ASCII characters (`!` to `~`), otherwise answer `BAD_KEY_MESSAGE` without asking TMDB. Test an accent, "…", U+200B, a NUL character and a lone surrogate (`"\ud800"` in the JSON).
- [x] **Must fix 3: a short wrong key ruins the log.** `web/setup_routes.py`, `api_put_key`. Every typed text is hidden from the log, even when it can't be a key. After typing `e`, "The player Television is here" is logged as `Th[hidden] play[hidden]r T[hidden]l[hidden]vision…` until a restart. Hide a key only when its format is accepted, just before the request to TMDB. A key with a refused format must still never be logged.
- [x] **Must fix 4: finishing setup before a player is found means none is ever followed.** `setup_actions.js`, `savePlayersAndFinish`. With no box on the screen, it saves an empty list, which means "follow nobody". A TV turned on later is never shown, and nothing says why. When no player is listed, including when the list couldn't be loaded, don't save the players: `followed` stays null. An empty list is saved only when players are listed and the person has unticked them all.
- [x] **Must fix 5: changing the language can bring back the wrong title.** `web/settings_routes.py`, `_apply_language`. The picked title is fetched again. If someone picks another title before the answer, the answer replaces the new pick with the old one: a wrong poster. Replace it only if the current pick is still the same kind and TMDB identifier. Make `replace_pick_title` check it.
- [x] **Must fix 6: a busy database shows the setup screen and opens the settings.**
  - `web/view_builder.py`, `_safe_settings`: when the database can't be read, it returns the defaults, where setup isn't done and the image isn't turned. The display then shows "Set up your display", upright, during a film. Keep the last settings that were read.
  - `web/pin_routes.py`, `_protection_active`: the same error answers "not protected", so `/api/diagnostics/players` was given without the PIN. When in doubt, refuse: answer 503 with "Try again in a moment."
- [x] **Must fix 7: setting the first PIN locks out the phone that set it.** `web/pin_routes.py`, `api_put_pin`. No session exists yet, so the next page asks for the PIN just chosen. Task 9 closes every *other* session. Open a session for this phone and send the cookie when it has none.
- [x] **Must fix 8: "Download the file" can leave the companion.** `diagnostics.js`. It opens `/api/diagnostics` as a page. After 30 minutes the person sees `{"detail":"Enter the PIN."}` on a white page, and "The report could not be made safely." appears the same way. Ask for it with `fetch`, use `ensureOk`, then save the answer as a file. Disable the button and say "Preparing the file…" meanwhile. An error is shown under the button.
- [x] **Must fix 9: a second phone can stay stuck in setup.** `setup_context.js`, `readDone`. If a PIN was set before this phone looks again, `/api/setup` answers 401 and the phone waits forever. A 401 means that setup is done, since there is no PIN during setup: leave setup.
- [x] **Must fix 10: the search for players can stop forever, or pile up.** `player_source.py`.
  - Only an `OSError` is tried again. Any other error ends the thread without a line in the log, and no player is found until a restart. Log every `Exception` with its trace and try again after 30 seconds. The same goes for stopping.
  - When `PlayerRecorder.__enter__` fails after opening `Zeroconf`, nothing closes it: after 6 failed starts, 6 were still open. Close what was opened before raising the error.
- [x] **Must fix 11: a damaged key file prevents the start.** `token_store.py`, `token`. After a power cut the file can contain anything, and `UnicodeDecodeError` stops the service. Treat an unreadable file as no key, with a warning that doesn't show its content.
- [x] **Must fix 12: remove the duplicates.**
  - `CONNECTED_STATUSES` is in `engine.py` and `players.py`; `UNKNOWN_PLAYER_NAME` is in `engine.py` and `diagnostics.py`. Keep one of each.
  - `showError` and `clearError` are written again in `settings_access.js`, `setup_context.js`, `diagnostics.js` and `pin_screen.js`. Put one pair in `elements.js`.
  - The player's box is written in `settings_players.js` and `setup_players.js`. Share it.
  - `setup.js` exports again the texts of `setup_context.js`, only for tests. Import them from their own file.
  - `ReportContext.token` and `ReportContext.pin` are never used. Remove them: a report builder shouldn't receive secrets.
- [x] **Must fix 13: these behaviours aren't protected by a test.** The tests still pass after each of these changes:
  - `web/idle_service.py`, `on_state`: without its check of `setup_done`, a film is counted in history before setup is done.
  - `web/setup_routes.py`: without `restart_first_minute`, and without `forget_lookups` when a key is replaced.
  - `web/settings_routes.py`, `_apply_language`: without `forget_lookups`, and without `set_language`.
  - `web/routes.py`: without `presence.closed()`, so the code never comes back after the phone leaves; and with `names = {}`, so a followed player that is off loses its name.
  - `player_source.py`, `_try_start`: without stopping a recorder that started during the stop.
  - `token_store.py`, `save`: writing straight into the file instead of renaming.
  - `web/diagnostics_routes.py`: with `carry = b""`, so a key split between two blocks of a log isn't found; and without `_cleanup_future`, so the file stays when the phone leaves early.
- [x] **Suggestion 1: say that the PIN or the key was saved.** `settings_access.js`. The field is emptied and nothing else changes, so it looks like nothing happened. Show "PIN saved." or "Key saved." under the button.
- [x] **Suggestion 2: let "The text is upright" try again.** `setup.js`, `onScreenNext`. If saving the direction failed, the button does nothing until another direction is chosen. Save the chosen direction again instead.

**Not verified:** a real phone, Raspberry Pi, Chromium in full screen, Cast player, TMDB key or network cut. Must fix 9 was reproduced with the page's own code, not with two phones.

### Fixes checked

**Accepted** (2026-12-19). The thirteen must fixes and both suggestions work. Every check passes, and so do the 913 tests on Python 3.11 and 3.13. Every bug of the review was replayed and is gone. The tests caught 30 of 31 new breakages, including every one listed in must fix 13; the last one would only leave an extra session, without effect. In the browser, setup, the first PIN, the retry of the direction and the download work.

Two small things are left for [epic 07](07-install-and-guide.md#task-6-updates-page), since neither stops anyone.
