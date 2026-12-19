# Epic 05: burn-in protection and posters

**Branch:** `epic/05-burn-in-and-posters`

## Goal

A display that can stay on for years. It moves, dims and goes dark to protect the screen. It shows a title's other posters during a film, and keeps its posters when the internet is down.

**Not in this epic:**

| Left out | Comes with |
|---|---|
| Turning the screen itself off instead of showing black ([G5](../gaps.md#g5-kiosk-setup-on-current-raspberry-pi-os)) | milestone 4 |
| Starting without any home network, for example when the router is slower than the Raspberry Pi after a power cut | milestone 4, with the start on boot |
| Setup screens, players to follow, poster language, PIN, TMDB key, diagnostics | milestone 4 |
| Classic theme, and the theme page | later |

## Before starting

- [x] Epic 04 is reviewed and merged.
- [x] The owner has approved this epic (2026-12-19), and:
  - [x] [0011](../adr/0011-posters-on-the-device.md), keeping posters on the device
  - [x] the button "Light up for 30 minutes" in the companion, which isn't in the mockup (tasks 4 and 9)

No new dependency is needed.

**Coder: if a box above is not ticked, stop and say so.**

## Order

| # | Task | Needs |
|---|---|---|
| 1 | [Make room](#task-1-make-room) | nothing |
| 2 | [Settings pages](#task-2-settings-pages) | 1 |
| 3 | [A title's other posters](#task-3-a-titles-other-posters) | nothing |
| 4 | [Dark screen](#task-4-dark-screen) | 2 |
| 5 | [Posters on the device](#task-5-posters-on-the-device) | 1 |
| 6 | [What the display shows](#task-6-what-the-display-shows) | 2, 3, 4 |
| 7 | [Service](#task-7-service) | 5, 6 |
| 8 | [Display page](#task-8-display-page) | 7 |
| 9 | [Companion pages](#task-9-companion-pages) | 7 |
| 10 | [Simulator and documents](#task-10-simulator-and-documents) | 8, 9 |

## Decisions for every task

The decisions of [epic 04](04-idle-posters.md#decisions-for-every-task) still apply: one database used only by the event loop, plain rules without clock or network, Python 3.11, guards and tests. In addition:

**Two ways to measure time.**

| Measure | How |
|---|---|
| A duration, such as "nothing has played for 2 hours" | Add up the time between updates, at most 5 seconds each, like `PlayCounter`. The clock of a Raspberry Pi can jump by years when it finds the network. |
| A time of day, such as 11 PM | The local time of the clock. It is right again as soon as the clock is. |

**The TMDB key goes only to the TMDB API.** Images come from another server, `image.tmdb.org`, and need no key. Use a separate `httpx.Client` without the `Authorization` header. Test it.

**The mockup is the reference** for `settings-playing` and `settings-protection` in the companion, and for shifting and dimming on the display.

## Task 1: make room

**Goal:** these files are at the limit of 300 lines, or close. Split them first, without changing any behaviour.

| From | To |
|---|---|
| `idle.py` | `idle.py` (which posters) and `idle_rotation.py` (which one now) |
| `web/app.py` | `web/app.py` (building the application) and `web/lifespan.py` (starting and stopping the tasks) |
| `web/settings_routes.py` | `web/settings_routes.py` (routes) and `web/idle_service.py` (`IdleService`) |
| `static/display.css` | `display.css` and `protection.css` (shift and dimming) |
| `static/settings.js` | `settings.js` (the menu and the change controller) and `settings_idle.js` (the idle page) |

Leave no copies and no re-exports.

**Done when** every existing test passes with only its imports and file names changed.

## Task 2: settings pages

**File:** `src/onesheet/settings.py`

Two more pages, saved like `idle`:

| Page | Field | Values | Default |
|---|---|---|---|
| `playing` | `other_posters` | true, false | true |
| `playing` | `minutes_per_poster` | 5, 10, 20, 30 | 10 |
| `protection` | `shift` | true, false | true |
| `protection` | `dim` | `never`, `playing`, `always` | `playing` |
| `protection` | `dark_after_minutes` | 30, 120, 360, or null for never | 120 |
| `protection` | `night` | true, false | true |
| `protection` | `night_from`, `night_to` | a time, hours and minutes | 23:00, 07:00 |

- `night_from` and `night_to` can't be equal.
- Write loading and saving once for the three pages. A page that can't be read gives its own defaults and a warning. The other pages aren't affected.

**Done when** tests cover each default, each refused value, and one damaged page beside two good ones.

## Task 3: a title's other posters

**Files:** `titles.py`, `tmdb.py`, `tmdb_parsing.py`, `title_cache.py`, `match_command.py`, new `poster_turns.py`

**Fetching.** `details` asks for the images in the same request:

```text
append_to_response=release_dates,images     (content_ratings,images for a show)
include_image_language=en,null
```

`en` is the poster language without its region: TMDB doesn't support regions for images. `null` means images without text. Both are in [TMDB's documentation](https://developer.themoviedb.org/docs/image-languages), read on 2026-12-19.

**Which ones.** `Title` gets `other_poster_paths`, a tuple:

- From `images.posters`, keep the ones whose `iso_639_1` is the poster language or null, and whose `width` is at least 1000. Smaller ones would be blurred.
- Sort by `vote_average`, then `vote_count`, both from high to low.
- Leave out `poster_path`, which is always shown first, and keep the first 4. That makes 5 in all.
- A malformed image is skipped. If `images` is missing or unreadable, there are no other posters: never fail the whole title for that.

`TitleCache` saves the new field. Entries saved before this epic count as missing, and are fetched again.

**Which one now.** `PosterTurns.current(title, settings, now)` returns a path:

- It starts with `poster_path`, changes every `minutes_per_poster`, and starts over after the last one.
- It continues during a pause. Another title starts from its first poster. The next episode of the same show changes nothing.
- With `other_posters` off, or a single poster, it is always `poster_path`.

**Trying it.** `match_command` prints how many posters the matched title has.

**Done when** tests cover each bullet, a film with 12 posters in three languages, and a whole film of 2 h 10.

## Task 4: dark screen

**File:** new `src/onesheet/darkness.py`, without clock, database or network

`Darkness` is told at each update whether something is playing, known or not. `reason(settings, now)` returns why the screen is dark, or `None`:

| Reason | When |
|---|---|
| Night | `night` is on, and the local time is from `night_from` up to, but not including, `night_to`. The hours can pass midnight. |
| Quiet | Nothing has played for `dark_after_minutes`, counted from the end of the last title or the start of the service |

- While something plays, the screen is never dark.
- A title that ends during the night hours makes the screen dark at once.
- `light_up()` lights the screen for 30 minutes, whatever the reason. Then the rules apply again. Pressing it again starts the 30 minutes over. A title that starts ends it.
- A change of settings counts at the next update, without starting the count over.

**Done when** tests cover each limit to the minute, hours that pass midnight and hours that don't, a clock that jumps 3 years, and an evening: film, idle posters, dark after 2 hours, light up, dark again, film, dark at once because it is night.

## Task 5: posters on the device

**Files:** new `src/onesheet/poster_store.py` and `poster_keeper.py`

**`PosterStore(folder)`** keeps image files. Reading, writing and deleting go through `run_in_daemon`.

| Method | Effect |
|---|---|
| `has(path)` | Whether the image is there and younger than 150 days. Answers from memory, without touching the disk. |
| `file(path)` | The file, or `None` |
| `save(path, content)` | Writes another file, then renames it, so a power cut never leaves half an image |
| `keep_only(paths)` | Deletes every other image, the ones of 150 days or more, and unfinished files |

- The name of a file is TMDB's path without its slash. Accept only letters, digits, `-`, `_` and a `.jpg` or `.png` ending. Refuse everything else, so a path can never lead outside the folder.
- The age of an image is the modification time of its file.

**`download_poster(client, path)`** fetches the `original` size. Accept only status 200, a content type that starts with `image/`, and 1 byte to 20 MB. Stop reading beyond that size. Anything else is a `CatalogError`.

**`PosterKeeper.run()`** is a coroutine that keeps the folder equal to what the display may show now:

- `wanted_posters(playing, idle)` is a plain function. It gives every poster of the playing title, then the first poster of each allowed idle title, 500 at most.
- It downloads the missing ones, one at a time, and reports each arrival. It starts again at once when the list changes.
- After a failure, it goes on with the next one, and tries the failed ones again 10 minutes later. After 3 failures in a row, it waits the 10 minutes: the internet is probably down.
- At the start and every hour, it calls `keep_only`. So the posters of a removed title disappear within the hour.
- A full or read-only disk is logged and tried again 10 minutes later. It never stops the service.

**Done when** tests cover each bullet with a fake image server, names such as `/../a.jpg`, images of 149 and 150 days, a file cut in half, and a server that never answers while the service stops.

## Task 6: what the display shows

**Files:** `engine.py`, `display_content.py`, `playing_content.py`, `idle_content.py`

| Situation | Display |
|---|---|
| A known title plays | As today, with the poster given by `PosterTurns` |
| An unknown title plays | As today. It lights a dark screen too. |
| Nothing plays, first minute after the start | The "Welcome" notice, even at night |
| Nothing plays, no kind of idle poster chosen | Dark. "Light up" changes nothing. |
| Nothing plays, dark for a reason of task 4 | Dark |
| Nothing plays otherwise | As today |

- The engine receives all the settings instead of only the idle ones.
- The rotation is paused while the screen is dark. Afterwards, it starts with a new poster.
- `DisplayContent` gets `shift` and `dimmed`. `dimmed` is true for `always`, and for `playing` while a known title is shown, also during an intermission.
- `Timing` gets `minute`, one minute by default. The minutes of `minutes_per_poster`, `dark_after_minutes` and `light_up` use it, so the simulator can shorten them.
- `EngineState` carries the reason for the dark screen, for the companion.

**Done when** a test covers every line of the table and each value of `dim`.

## Task 7: service

**Files:** `web/app.py`, `web/lifespan.py`, `web/routes.py`, `web/settings_routes.py`, `web/settings_view.py`, `web/display_view.py`, `web/companion_view.py`, `__main__.py`

| Request | Answer |
|---|---|
| `PUT /api/settings/playing`, `/protection` | Like `/idle`: the whole page, 204, or 422 for a missing or refused value |
| `POST /api/light-up` | 204 |
| `GET /posters/{name}` | The stored image. If it isn't stored, it is downloaded, saved and returned. 404 for a refused name, 502 if TMDB can't be reached. |

- **Display posters come from the service**, at `/posters/NAME`. The small ones of the companion still come from TMDB.
- **An idle poster is shown only when its image is stored.** Without the internet, the display goes on with the ones it has. When an image arrives, its poster joins the rotation within one second. When none is stored yet, the "Welcome" notice stays, as today.
- The folder is `.onesheet/posters`, beside the database.
- `PosterKeeper` starts and stops with the service. If it fails with an exception, it is logged and the service stops with exit code 1, like the updater.
- The menu lines, worded by the service:

| Page | Line |
|---|---|
| `playing` | "Change posters every 10 minutes", or "One poster per title" |
| `protection` | "Image shift on · dark from 11 PM to 7 AM". Without night hours: "dark after 2 hours", "dark after 30 minutes" or "never dark". |

- The display screen of the companion, while dark: "Nothing is playing", then "The screen is dark until 7 AM." or "The screen went dark after 2 hours without a title.", and whether lighting up is possible. With no kind chosen: only "Nothing is playing".
- The rule about other sites covers the new requests. Test it on each.

**Done when** tests cover each request and bullet. One starts the real server, stores a poster, makes the image server unreachable, restarts on the same folder, and still gets an idle poster and its image.

## Task 8: display page

**Files:** `web/templates/display.html`, `static/display.js`, `display_logic.js`, `display.css`, `protection.css`, `theme-modern.css`

- **Shift:** the animation of today runs when `shift` is true. Otherwise the image stays centred.
- **Dimming:** the mockup's `is-dimmed`, with its slow change.
- **Other posters of the same title** fade into each other over 3 seconds, with two stacked images. The marquee and footer don't change, and the power-on doesn't play. If the next one can't be loaded, the current one stays, without a notice.
- **Another title: everything changes together.** Today, the marquee and footer change at once while the previous poster stays until the new one is loaded. So the wrong poster can be seen under "Now playing". Wait until the new poster is loaded, then change the marquee, poster and footer together. If it fails, or takes more than 10 seconds, show the notice with the title, as today for a failure. A view without a poster, or dark, applies at once.
- A view that arrives while another one waits replaces it.

Keep the decisions in `display_logic.js`, where Node can test them.

**Done when** JavaScript tests cover each bullet, including A, B, A with B still loading, and a pause that arrives while the poster loads. The reviewer compares shift, dimming and fading with the mockup in a browser.

## Task 9: companion pages

**Files:** `web/templates/companion.html`, `static/companion.js`, `now.js`, new `settings_playing.js` and `settings_protection.js`

- **When something is playing:** the mockup's `settings-playing`.
- **Burn-in protection:** the mockup's `settings-protection`. The two times are hidden when "Go dark at set hours" is off.
- Both use the same change controller as the idle page: saved at once, one at a time, back to the last saved value after a failure.
- An emptied time, or two equal ones, isn't sent: the field goes back to its value and one sentence says why.
- The menu gets both lines, in the order of the mockup. The idle page gets back its link to "its own setting".
- **Display screen, while dark:** the sentence of task 7 and a button "Light up for 30 minutes". Update the mockup with it.

**Done when** each screen looks like the mockup at 390 px wide, buttons and fields are at least 48 px high, and JavaScript tests cover a failed save on each page and the refused times.

## Task 10: simulator and documents

- Three made-up titles get other posters: draw 2 or 3 more for each as SVG, in the style of the existing ones. One title keeps a single poster.
- Made-up posters still come from the simulator, and count as stored. `--real-titles` uses a temporary folder, deleted at the end.
- `--fast` also turns the minutes of task 6 into seconds. The page of scenarios says so.
- `--offline` makes every request to TMDB and its images fail. Without `--real-titles`, it shows the made-up posters as usual.
- Update `README.md`, `docs/engineering.md`, `docs/glossary.md` and the first paragraph of `CLAUDE.md`.

**Done when** tests cover each bullet, and one checks that the simulator never opens a file in the home folder.

## Finishing

Run every check, then the tests with the oldest supported Python: `uv run --isolated --python 3.11 pytest`. Fill in the Report, commit it and stop. Don't push or merge.

Then the owner tries two things with the real TMDB:

- `match_command` on a well-known film and show, to see that they have several posters
- the simulator with `--real-titles`, then the internet unplugged, to see that the idle posters continue

## Report

*Filled in by the coder.*

- **Tasks done:** All ten tasks, one commit each on `epic/05-burn-in-and-posters`.
- **Differences from the plan, and why:**
  - Task 1 split the listed files with no re-exports. `TitleKey` stayed in `idle.py` because poster selection also uses it; `IdleRotation` imports it.
  - Task 3 added `tmdb_images.py` for image parsing so `tmdb_parsing.py` stayed under the 300-line limit. `detail` requests ask for `images` and the language without its region. `match_command` prints `Posters: N`.
  - Task 5 added `wait_for_wake` to `background.py` so `IdleUpdater` and `PosterKeeper` share it instead of duplicating the timeout wait. `PosterStore` also exposes its `folder`.
  - Task 6 moved protection styling into `display_content.apply_protection`, and shortened `Timing.minute` is passed to `PosterTurns` and `Darkness`.
  - Task 7 extended `WebOptions` with `poster_folder`, `poster_store`, `image_client` and `display_poster_url`, so tests and the simulator can inject a fake image server or poster store. Display view now carries `shift` and `dimmed`. Poster image failures use the existing TMDB error message. `IdleService` filters idle posters by whether the store has them.
  - Task 9 added `.hours` styles to `settings.css`, updated the mockup with the dark-screen light-up button, and shared `putSettings` through `settings.js`.
  - Task 10 added `SimulatorPosterStore` so made-up `.svg` posters come from the simulator's files but count as stored. All simulator runs use a temporary poster folder that is deleted on exit. `--fast` sets `Timing.minute` to one second. `--offline` uses an offline httpx transport for TMDB and a separate offline image client for poster downloads; with `--real-titles` it still asks for the TMDB token as before.
- **Not tested, or not certain:**
  - No real TMDB token or real network was used; poster image downloads, offline failures and other-poster parsing were tested with fakes.
  - No real browser comparison against the mockup was done here at 390 px or 1080 × 1920; the shift, dimming and fade CSS and the new companion screens were checked by the JavaScript/CSS checks and tests only.
  - No real Raspberry Pi, Cast player, phone or real terminal run was done.
  - `uv run python -m tools.check` passed every check. `uv run --isolated --python 3.11 pytest` passed: 708 tests, with one Starlette/httpx deprecation warning.
- **Questions for the owner:** None.
- **Review fixes:** All eight **must fix** items and both suggestions are done in one commit each.
  - Must fix 1 refuses timezone-aware and numeric night hours. Must fix 2 accumulates poster turn time in capped steps shared with `Darkness` and `PlayCounter`, and resets it when a title starts or stops. Must fix 3 tries unfailed posters before failed ones after the wait, including overdue failed paths. Must fix 4 identifies display posters by kind and TMDB identifier. Must fix 5 keeps the previous screen only when a failed idle poster follows an idle poster; otherwise it applies the notice. Must fix 6 shares the settings page, runner message wrapper, wake notifier and image client transport, and removes the unused poster state code and its tests. Must fix 7 adds a protecting test for every listed behaviour and confirms each fails when that behaviour is broken. Must fix 8 removes the repeated glossary term and sorts the entries.
  - Suggestion 1 fades the new poster in above the old one and hides the old one at the end. Suggestion 2 ignores temporary folder cleanup errors in the simulator.
- **Checks after review fixes:** `uv run python -m tools.check` passed every check. `uv run --isolated --python 3.11 pytest` passed: 734 tests, with one Starlette/httpx deprecation warning.
- **Follow-up review fixes:** Must fix 9 removes the hidden `# type: ignore` by using a real `PosterKeeper` with `notify_change` patched in `tests/test_idle_service_keeper.py`. Must fix 10 removes the unused `posterTitle` function from `display_logic.js`.
- **Final checks:** `uv run python -m tools.check` passed every check. `uv run --isolated --python 3.11 pytest` passed: 734 tests, with one Starlette/httpx deprecation warning.

## Review

**Changes needed** (2026-12-19). The plan was followed, no check was weakened, no dependency was added, and no private data was found. Every check passes, and so do the 708 tests on Python 3.11. In the browser, the settings pages and the dark screen match the mockup at 390 px, and the shift, dimming and fades work at 1080 × 1920. Of 43 deliberate breakages, the tests caught 30. Must fixes 1 to 5 were reproduced by running the code.

Fix every **must fix**, one commit each, starting with a test that fails. Never hide anything from a check.

- [x] **Must fix 1: a night hour with a time zone stops the service for good.** `settings.py`, `ProtectionSettings`. `PUT /api/settings/protection` with `"night_from": "23:00Z"`, or the number `3600`, answers 204. `darkness.py` then compares it with a time without a zone: `TypeError`, and the service stops with exit code 1. The value is saved, so it stops again at every start. Refuse a time that has a `tzinfo` in `_whole_minutes`. Test 422 for `"23:00Z"`, `"23:00+02:00"` and `3600`, and that a saved page with such a time gives the defaults and a warning.
- [x] **Must fix 2: poster turns follow the clock, and don't start over.** `poster_turns.py`. The turn is the difference between two clock times, which the decisions of this epic forbid.
  - When the clock jumps 3 years forward, the poster changes at once. When it jumps back, the first poster stays until the clock catches up.
  - A film played again the next evening started with its third poster. A title must start from its first poster each time it starts. A pause must still change nothing.

  Add up the time between updates, at most 5 seconds each. `Darkness` and `PlayCounter` already do this calculation: write it once and use it in all three. Forget the title when nothing plays, or when an unknown title plays. Count the time even when `other_posters` is off. Test both clock jumps and the second evening. The test of the 2 h 10 film must then advance in steps of 5 seconds or less.
- [x] **Must fix 3: three posters that can't be downloaded block all the others.** `poster_keeper.py`, `_download_pass`. With six titles whose first three images give 404, the keeper asked for the same three every 10 minutes, and never for the others. After the wait, start with the posters that haven't failed yet, then try the failed ones. Test it with this case.
- [x] **Must fix 4: two films with the same name are taken for the same title.** `display_logic.js`, `isSameTitle` and `reusePending`. They compare names. Correct "Dune" of 1984 to "Dune" of 2021: the marquee and footer change at once under the wrong poster. If the new image fails, the wrong poster stays, without a notice. Add an identifier to `DisplayPoster`, made from the kind and the TMDB identifier, and compare it instead, also in `shouldPlayPowerOn`. Test a fade between two posters of one title, and two films with one name.
- [x] **Must fix 5: a film that has ended can stay under "Now playing".** `display_logic.js`, `fullFailed`. When the idle poster that follows can't be loaded, nothing is applied: the display keeps the film, its poster and "Now playing" until another view succeeds. Keep the previous screen only if it was an idle poster. Otherwise apply the new marquee and footer, with the notice that shows the title. Test an idle poster that fails after a film, after an unknown title, and after another idle poster.
- [x] **Must fix 6: repeated and unused code.**
  - `settings_idle.js`, `settings_playing.js` and `settings_protection.js` each contain the same loading, saving and error code. Write one `createSettingsPage({ companion, errorElement, page, selector, read, write, refuse })` in `settings.js`.
  - `web/lifespan.py`: `_run_updater`, `_run_keeper` and `_run_purge` are the same function with another message. Write it once.
  - `poster_keeper.py` and `idle_updater.py` have nearly the same `notify_change`. Share it beside `wait_for_wake`.
  - `simulator/command.py`: give `create_image_client` an optional `transport`, and remove `_offline_image_client` and `IMAGE_TIMEOUT_SECONDS`.
  - `display_logic.js`: nothing uses `decidePoster`, `posterFailureState`, `createPosterState` and `loadState` any more, except their tests. Remove them, and the tests that only cover them.
- [x] **Must fix 7: behaviours of the plan that no test protects.** The tests still pass after each of these changes:
  - `darkness.py`: a title that starts no longer ends the 30 minutes of "Light up".
  - `poster_keeper.py`: a download that succeeds no longer resets the count of failures in a row.
  - `poster_keeper.py`, `use_wanted`: a new list no longer clears `failed_until`, or no longer clears `stop_until`. Test each one.
  - `poster_keeper.py`, `_download_pass`: a change of list no longer interrupts the downloads in progress.
  - `web/idle_service.py`, `on_state`: a title that starts no longer wakes the keeper, so its other posters aren't downloaded in advance.
  - `web/routes.py`, `api_light_up`: `notify_change()` is removed.
  - `display_logic.js`, `fadeFailed`: the next poster is no longer tried again.
- [x] **Must fix 8: "Dark screen" is in the glossary twice.** `docs/glossary.md`. Keep one, and put the five new terms in alphabetical order with the others.
- [x] **Suggestion 1: keep the light even during a fade.** `display.js`, `fadeToPoster`. Both posters are partly transparent in the middle, so the black behind them shows and the image darkens. Put the new poster on top, fade only that one in, and hide the old one at the end.
- [x] **Suggestion 2: don't let the cleanup of the simulator fail.** Found by reading the code. `simulator/command.py`: on Windows, a poster being saved when the simulator stops can make the deletion of the temporary folder raise an error. Use `ignore_cleanup_errors=True`.

**Not verified:** the real TMDB and its images, a real internet cut, a Raspberry Pi, a phone, a Cast player, and how smooth a fade is with large images. The owner's two trials above remain to be done after the fixes.

### Fixes checked

**Two small changes needed** (2026-12-19). The eight must fixes and both suggestions work. Every check passes, and so do the 734 tests on Python 3.11. Every bug of the review was replayed and gives the expected result. The tests caught all 19 new breakages, including each one listed in must fix 7. In the browser, the new poster fades in over the old one, and the three settings pages save as before.

- [x] **Must fix 9: a warning is hidden from the type check.** `tests/test_idle_service_keeper.py`, line 50, has `# type: ignore[assignment]`. It is the only one in the repository, and the rule is to never hide anything from a check. Make `FakeKeeper` a subclass of `PosterKeeper` that counts the calls to `notify_change`, or use a real `PosterKeeper` and replace that method with `monkeypatch`. Remove the comment.
- [x] **Must fix 10: one unused function is left.** `display_logic.js`, `posterTitle`. Nothing uses it since must fix 4. Remove it.

### Verdict

**Accept** (2026-12-19). All ten must fixes and both suggestions are done. Every check passes, and so do the 734 tests on Python 3.11. The test changed by must fix 9 still fails when the behaviour it protects is broken, and nothing is hidden from a check any more.

**Not verified:** the real TMDB and its images, a real internet cut, a Raspberry Pi, a phone, a Cast player, and how smooth a fade is with large images.
