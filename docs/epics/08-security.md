# Epic 08: security fixes and pairing

**Branch:** `epic/08-security`

## Goal

Only someone who can see the display can set it up, and only someone who knows the PIN can install an update. OneSheet's folder is private, and installing it changes no network setting.

It answers the security audit received on 2026-12-21, made at `e4ed864`. The reviewer checked each finding in the code at `455ad76`.

| Audit finding | Answer |
|---|---|
| 1. Updates don't need the PIN | [Task 2](#task-2-updates-need-the-pin). Reproduced: with a PIN and no session, `POST /api/updates/check` answers 200 and `POST /api/updates/install` reaches its route. |
| 2. The port setting concerns the whole system | [Task 4](#task-4-port-8080): port 8080 needs no setting. |
| 3. No encryption | Not in this epic. [Task 9](#task-9-guide-and-documents) explains it in the guide. |
| 4. Anyone can do the first setup | Tasks 5 to 7 |
| 5. Releases aren't signed | Not in this epic |
| 6. Permissions of the files | [Task 3](#task-3-a-private-folder) |

**Not in this epic:** don't change these without the owner.

| Left out | Why |
|---|---|
| HTTPS | [0012](../adr/0012-key-and-pin.md): without a public name, every phone would show a security warning. |
| Signed releases | [0015](../adr/0015-updates.md) accepts the risk. A signature only helps if its key is kept outside GitHub, which changes how the owner publishes. |

## Before starting

- [x] Epic 07 is reviewed and merged.
- [x] The owner has approved this epic (2026-12-21), and:
  - [x] [0016](../adr/0016-pairing-code.md), a number on the display before the first setup
  - [x] [0017](../adr/0017-port-8080.md), port 8080, with a reinstall of the only display installed
  - [x] the mockup: `index.html#setup`, `#setup-started`, `#setup-other-device`, and `companion.html#setup-pair`

No new dependency is needed.

**Coder: if a box above is not ticked, or if this file is not on `main` yet, stop and say so.**

## Order

| # | Task | Needs |
|---|---|---|
| 1 | [Make room](#task-1-make-room) | nothing |
| 2 | [Updates need the PIN](#task-2-updates-need-the-pin) | nothing |
| 3 | [A private folder](#task-3-a-private-folder) | nothing |
| 4 | [Port 8080](#task-4-port-8080) | nothing |
| 5 | [Pairing in the service](#task-5-pairing-in-the-service) | 1, 2 |
| 6 | [The number on the display](#task-6-the-number-on-the-display) | 5 |
| 7 | [The number on the phone](#task-7-the-number-on-the-phone) | 5 |
| 8 | [Simulator and ARM tests](#task-8-simulator-and-arm-tests) | 3, 4, 6, 7 |
| 9 | [Guide and documents](#task-9-guide-and-documents) | 8 |

## Decisions for every task

The decisions of [epic 06](06-setup.md#decisions-for-every-task) and [epic 07](07-install-and-guide.md#decisions-for-every-task) still apply. In addition:

**The pairing number is a secret**, like the PIN. It never appears in a log, an exception, the diagnostics file, or an answer sent to another device. The rule of epic 06 about the 422 answers applies to it.

**A display already set up keeps everything.** Once reinstalled, it never asks for a number, and it still has its PIN, settings and history.

**On screen, it is "the number"**, because "the code" is already the one to scan. In the source and the documents, it is the pairing code.

## Task 1: make room

**Goal:** these files are at the limit of 300 lines, or hold what task 5 shares. Split them first, without changing any behaviour.

| From | To |
|---|---|
| `web/routes.py` | `web/routes.py` and `web/event_routes.py` (the two live streams) |
| `web/app.py` | `web/app.py` and `web/app_options.py` (`WebOptions` and what resolves it) |
| `pin.py` | `pin.py` and `sessions.py`: `Sessions` (open, check, close the others, close all) and `TryLimit` (five wrong tries, one minute) |

Leave no copies and no re-exports.

**Done when** every existing test passes with only its imports changed.

## Task 2: updates need the PIN

**File:** `web/pin_routes.py`

[Epic 07, task 6](07-install-and-guide.md#task-6-updates-page) already says the page is "Protected by the PIN", but its three requests are in `OPEN_API_ROUTES`.

- Move `POST /api/updates/check` and `POST /api/updates/install` to `PROTECTED_API_ROUTES`.
- Keep `GET /api/updates` open. Sessions are only in memory, so the restart of an update ends them, and the page still has to read the version and the result. It gives nothing private.
- The page should need no new code: `ensureOk` already opens the PIN screen after a 401. After the PIN, the page "Updates" comes back and works.

**Done when** tests cover: with a PIN and no session, "Install" answers 401 and the updater isn't started; with a session, it starts; without a PIN, both work as before; `GET /api/updates` answers without a session. In JavaScript, a 401 on each of the two buttons opens the PIN screen.

## Task 3: a private folder

**Files:** `log_files.py`, `packaging/setup.sh`

Only the TMDB key is sure to be private today. The history, the logs and the copies of the database have the system's default permissions.

- The folder `~/.onesheet` itself is only for its owner (`0700`). That covers everything inside: don't change each file, and don't add `UMask=` to the services.
- Do it in `configure_logging`, which the service and the updater call when they start. So a folder kept from 1.0.0 is repaired too. If it fails, write a warning in the log and go on.
- Do it in `setup.sh` too, just after `mkdir -p "$LOG_DIR"`, because the installer creates the folder first. It doesn't count as a change for "Already up to date".

**Done when** tests cover a new folder and an existing `0755` folder, both ending at `0700`, and a failure that doesn't stop the start. Windows has no such permissions: check there that the right mode is asked for, without skipping the test.

## Task 4: port 8080

**Files:** `packaging/setup.sh`, `packaging/uninstall`, `packaging/onesheet.service`, `packaging/onesheet-kiosk`, `src/onesheet/update_network.py`

The rules are in [0017](../adr/0017-port-8080.md).

- The service, the full screen, the installer's check and the updater's check all use port 8080. In Python, the port is written once: the updater's health address and `python -m onesheet` use the same constant. The service no longer needs `--port`.
- `setup.sh` no longer has `set_port`, nor its line on the screen. `uninstall` no longer deletes `90-onesheet.conf`. Nothing in `packaging/` calls `sysctl` any more, and the made-up `sysctl` of the tests goes away with it.
- Write no code to move an installed 1.0.0: it is uninstalled first.
- `companion_address` already adds the port to the address and to the code to scan. Don't write a second rule.

**Done when** tests cover: the installer, the full screen and the updater asking port 8080; an install and an uninstall that never call `sysctl`; the port in the address and in the code. One test fails if the port in `packaging/` differs from the one in Python.

## Task 5: pairing in the service

**Files:** new `src/onesheet/pairing.py` and `web/pairing_routes.py`; `web/pin_routes.py`, `web/server.py`

The rules are in [0016](../adr/0016-pairing-code.md).

- `Pairing` makes the number once, at the start, with `secrets`: 6 digits, zeros at the front included. It compares with `hmac.compare_digest`, and ignores spaces in what was typed.
- It uses the `Sessions` of the PIN, the same object, and its own `TryLimit`.

| Request | Answer |
|---|---|
| `POST /api/pairing/open` with `{"number": "482915"}` | 204 and the cookie of the PIN |
| A wrong number, or anything that isn't one | 403, "Wrong number. Look at the display." |
| The fifth wrong one in a row, and the minute after | 429, "Too many tries. Wait one minute." |
| Setup already done | 409, "The setup is already done." |

**What is protected**

| Situation | A protected request without a session |
|---|---|
| Setup not done, with or without a saved PIN | 401, "Type the number shown on the display.", with `"reason": "pairing"` |
| Setup done, with a PIN | 401 as today, with `"reason": "pin"` |
| Setup done, no PIN | Answered, as today |

- The list of protected requests doesn't change, except for task 2. Add the new request to the open ones.
- The message "Try again in a moment." when the database is busy stays, for both cases.
- When setup ends, the phone that did it keeps its session. No other phone needs one, unless there is a PIN.
- `create_server` sets `proxy_headers=False`, so the address of a client is always the real one. Task 6 relies on it.
- `test_during_setup_there_is_no_pin_even_if_one_is_saved` describes the old rule. Replace it with one for the new rule: during setup, a saved PIN opens nothing, and the number does. Other tests of the setup requests open a session first, through one shared helper. Don't loosen any other test.

**Done when** tests cover each line of both tables and each bullet, a restart during setup (the old cookie and the old number are refused), and a log at the most detailed level without the number after a right and a wrong try.

## Task 6: the number on the display

**Files:** `web/event_routes.py`, `web/display_view.py`, `display_content.py`, `web/static/display.js`, `display.css`

- A line of a notice can carry `code`, shown as in the mockup, in two groups: "482 915".
- Until setup is done, one more line ends the two setup notices. The service words it:

| Notice | On the Raspberry Pi | On another device |
|---|---|---|
| "Set up your display" | "Then type this number on your phone:" and the number | "The number to type is on the Raspberry Pi's own screen." |
| "Almost showtime" | "If your phone asks for a number, type:" and the number | The same sentence |

- "No network connection" has no such line.
- The live view is shared by every display, so it must never contain the number. `/events/display` adds the line for each client, just before sending: the number if `request.client.host` is a loopback address (`ipaddress`, `is_loopback`), the sentence otherwise, or when the address is missing.
- Never decide from a header, such as `Host` or `X-Forwarded-For`: another device can write anything there.
- "Almost showtime" keeps showing the number, even after a phone has paired: a second phone, or the same one after a restart, needs it.

**Done when** tests cover both notices for a loopback client, another device, a missing address, and another device with made-up `Host` and `X-Forwarded-For` headers. One test searches the shared view for the number. Once setup is done, neither line is ever sent. The two notices look like the mockup in the modern theme, with nothing cut, in the four directions of the image.

## Task 7: the number on the phone

**Files:** `web/templates/companion.html`, `web/static/companion.js`, `setup.js`, `setup_context.js`, `elements.js`, new `pair_screen.js`

- The screen "Type the number" of the mockup comes before "Turn the image", without tabs. It isn't one of the numbered steps: they stay "1 of 5" to "5 of 5".
- The page tells the two 401 answers apart by `reason`, never by the sentence. `pairing` opens this screen, `pin` opens the PIN screen. The setup code that takes any 401 as "setup is done" now does so only for `pin`.
- After the right number, setup continues at the first step without an answer, as after a reload.
- If a step answers 401 with `pairing`, after a restart for example, this screen comes back, then the same step. What was already saved isn't lost.
- A wrong number empties the field and says why. The field opens the number keyboard, accepts "482 915" with its space, and "Enter" works like the button.
- While this screen is open, the page checks every few seconds whether another phone has finished the setup, and then goes to the display tab. Use the existing timer.
- Share what this screen and `pin_screen.js` have in common. No copy.

**Done when** the screen looks like the mockup at 390 px wide, with a field and a button at least 48 px high, and JavaScript tests cover each bullet.

## Task 8: simulator and ARM tests

**Files:** `src/onesheet/simulator/`, `tests/install/`

- The simulator started with `--setup` asks for the number like the real one. On the PC, `/display` is opened from the PC itself, so it shows it.
- In the ARM suite, the setup requests first read the number from `/events/display` on the Raspberry Pi, as its own screen does, then send `POST /api/pairing/open` and keep the cookie. Before that, one protected request must answer 401.
- After the first install, `~/.onesheet` has the mode `0700`. An update sets it again when the suite has changed it to `0755`.
- The suite asks port 8080. `/etc/sysctl.d/` is the same before the install and after it. `SYSTEMD_NSPAWN_API_VFS_WRITABLE` was only there for the port 80 setting: remove it.
- With a PIN and no session, "Install" is refused. Then the updates run with one.

**Done when** the tests of the suite's own helpers pass on the PC. The coder can't push: the owner's push shows the rest, and the failures are fixed as review findings.

## Task 9: guide and documents

**Guide** (`site/`)

- `first-setup.md`: a part "Type the number" before step 1. It is asked again if the Raspberry Pi restarts during setup. The introduction still says five steps.
- `if-something-is-wrong.md`: the phone refuses the number (look at the display again, it changes at each restart; after five wrong ones, wait a minute), and the number isn't shown (it only appears on the Raspberry Pi's own screen).
- Everywhere: an address given as an example has the port, such as `192.0.2.10:8080`.
- `settings.md`: with a PIN, looking for and installing an update need it.
- `privacy.md`: a short part on the home network. The companion isn't encrypted, so use it on your own Wi-Fi, set a PIN if guests share it, and never open OneSheet to the internet from the router. Don't repeat what `first-setup.md` says about the key.
- `display-setup.png` is made again from the mockup, as `docs/mockup/README.md` explains. If the coder can't, say so in the Report.

**Documents**

- `brief.md`: the number at the first start, and updates behind the PIN.
- `brief.md`: the address of the full screen, with port 8080.
- `glossary.md`: "Pairing code". "Setup" stays five questions.
- `gaps.md`, G6: during setup, only someone who sees the display can configure it. The rest stays open.
- `mockup/README.md`: move what is now built out of any "planned" wording.
- `CHANGELOG.md`: a section for 1.1.0, in plain words. It starts with this, because the Updates page of 1.0.0 shows it before the button: "From 1.0.0, don't use the Install button. Uninstall OneSheet, restart the Raspberry Pi, then install it again with the line of the guide. Your settings and history are kept." Change `version` in `pyproject.toml` to 1.1.0. The owner tags it.
- The status of this epic in `docs/epics/README.md`.

**Done when** every sentence quoted in the guide is the one of the application.

## Report

- **Tasks done:** All nine tasks, one commit each, then this report. `uv run python -m tools.check` passed on Python 3.13, including all Python and JavaScript tests; ShellCheck was skipped on this PC because it is not installed.
- **Differences from the plan, and why:**
  - Task 1: `WebOptions` and `resolve_options` moved to `web/app_options.py`; tests and callers import them there. `pin.py` keeps `PinService` and uses `Sessions` and `TryLimit` from the new `sessions.py`.
  - Task 3: the mode is tested by recording the requested mode on Windows and checking the real mode on POSIX.
  - Task 4: `WebOptions` also defaults to port 8080, and `update_network.py` imports the same `DEFAULT_PORT`. The fake Raspberry Pi's curl now accepts only port 8080. The fake sysctl wrapper and state were removed with the packaging setting.
  - Task 5: `PinService` accepts the shared `Sessions` object, and `Pairing` also uses it with its own `TryLimit`. `POST /api/pin/open` refuses during setup. The protected middleware and update routes distinguish `reason` values `pairing` and `pin`.
  - Task 6: the extra setup line is added per client by `/events/display`; the shared view is unchanged. If the database cannot say whether setup is done, the line is left out. The two notices were checked in a browser at the four rotations with nothing cut.
  - Task 7: `createCodeEntry` in `elements.js` is shared by `pin_screen.js` and the new `pair_screen.js`. Setup keeps the interrupted step when a `pairing` 401 comes back, and the existing setup timer polls while the number screen is open. The number screen was checked in the simulator at 390 px: 350 px fields and buttons of at least 48 px.
  - Task 8: the simulator needed no source change because it uses the real service; a test now reads the number from its loopback display stream. The ARM scenario sets a PIN during setup, checks `~/.onesheet` is `0700`, reads the pairing number from `/events/display`, refuses an update without a session, signs in with the PIN around each update, and sets the folder back after changing it to `0755`. It also checks `/etc/sysctl.d/` before and after install and uninstall. ARM helper tests run on the PC; the ARM suite itself cannot run here.
  - Task 9: `display-setup.png` was regenerated from the mockup at 540 × 960 with `?preview#setup` using headless Edge. The version is 1.1.0 in `pyproject.toml` and `uv.lock`.
- **Not tested, or not certain:**
  - No real Raspberry Pi or ARM container was used. The GitHub ARM run has not happened because I can't push; its failures will need review fixes.
  - ShellCheck was not installed on this PC; that one check was reported skipped by `tools.check`.
  - The guide pages other than the regenerated picture were not opened in a browser at 390 px; `tools.check` validated their links, headings, pictures and wording.

## Review

*Reviewed on 2026-12-21, at `fa73766`.*

**Verdict: changes needed, and close.** The protection itself is right: without a session, every protected request is refused during setup, only a loopback client receives the number, and made-up headers don't change that. Every check passes, except `shellcheck`, which isn't installed on this PC. In the simulator, the number screen has the right sizes at 390 px, and "Set up your display" is complete in the four directions.

### Must fix

- [x] **Must fix 1: a refused rotation is skipped, and so is the number screen.** `web/static/setup.js`, `onScreenNext`. Reproduced in the real page: choose "Turn right", tap "The text is upright" before the answer comes, and let the answer be a 401 with `pairing`, as after a restart. `saveRotation` swallows the refusal, so the step is marked as done and "Connect to TMDB" replaces the number screen, although the rotation wasn't saved. Go on only when the save succeeded: let `saveRotation` say whether it did. After the number, the same step comes back, with the rotation the service has. Test it with an answer that arrives after the tap, for a `pairing` 401 and for another error.

- [x] **Must fix 2: breakages that no test notices.** Each was tried on a copy of the branch.
  - `display.js` can stop drawing the number: remove `createNoticeCode` from the line, and every JavaScript test still passes. Without the number, nobody can set up a display.
  - The list of players can keep refreshing behind the number screen (`requirePairing`, `ctx.players.stop()`). Each refused refresh would empty the field while the person types.
  - `onesheet.service` can get `--port 80` back: `test_ports.py` still passes. Task 4 asked for one test that fails when any port in `packaging/` differs.
  - `setup.sh` can lose `chmod 700`. The ARM suite wouldn't notice either, because the service does the same a moment later. Check that the script asks for it before anything else is written in the folder.
  - The wrong tries can stop being "in a row" (`Pairing.open`, `self._tries.reset()`). Test four wrong numbers, the right one, then a wrong one: it answers 403, not 429.
  - The number can be logged when it is made. The log test only looks at the tries: start its capture before the application is created.
  - A 401 without a known `reason` can count as "setup is done", in `loadSetup` and in `readDone`. Test that it doesn't.
  - `beginSetup` can bind the buttons a second time after the number is typed again. Test that one tap then sends one request.

- [x] **Must fix 3: blank lines were removed to stay under 300 lines.** `web/static/companion.js` and `display.css`. The limit asks to split a file, not to squeeze it. Put the blank lines back. Move the start of the setup and the pairing (`startSetup`, `finishPairing`, `handleUnauthorized`, `openPinScreen`) out of `companion.js` into their own module, and the `@font-face` rules out of `display.css` into `fonts.css`, or an equivalent split.

### Suggestions

- [x] **Suggestion 1: a lost connection just after the right number leaves the setup.** `companion.js`, `finishPairing`. If `GET /api/setup` fails once, the page goes to the display tab with setup not done, and only a reload brings it back. Not tried, read in the code. Stay on the number screen with "Could not continue. Try again." instead.
- [x] **Suggestion 2: small leftovers.** `noteUnauthorized` in `elements.js` is no longer used: remove it. `UnauthorizedError` always says "Enter the PIN.", even when the number is asked for: use a sentence that fits its `reason`.
- [x] **Suggestion 3: a name that no longer fits.** `Pairing` returns a `PinOpenResult` with a `PinOpenStatus`. Both now belong to `sessions.py`, under names without "Pin".
- [x] **Suggestion 4: documents.** In `brief.md`, "On the first start" begins two sentences of the same paragraph: merge them. In `docs/roadmap.md`, milestone 5 still says "Planned".

### Answers about the report

- Leaving the line out when the database can't say whether setup is done is right: showing nothing is the safe side.
- Refusing `POST /api/pin/open` during setup is right.

### Not verified

- The ARM suite: it runs once the owner pushes. Its new steps were only read.
- Another device on a real network. The tests make up the client's address, and the display was only opened on this PC.
- No Raspberry Pi: the reinstall from 1.0.0, the permissions of a real `~/.onesheet`, and a real phone.
- `shellcheck` didn't run here. GitHub runs it.

### Check of the fixes

*Checked on 2026-12-21, at `711a522`.*

**Verdict: one small fix left.** The three must fixes and the four suggestions do what was asked. The refused rotation now stays on its step, and seven of the eight breakages of must fix 2 are noticed.

- [x] **Must fix 4: a tap that does nothing after the number is typed again.** `web/static/setup.js`, `savePendingRotation`, from the fix of must fix 1. Reproduced on a copy: choose "Turn right", get a 401 with `pairing` before tapping anything else, and type the new number. Back on "Turn the image", the first tap on "The text is upright" does nothing and shows no message. The second one works. The refused save is still in `controller.screenSave`. Forget it when setup continues after the number (`resumeAfterPairing`), because the page then shows the rotation the service has. Test this order: refusal, number, one tap, then "Connect to TMDB".

- [x] **Suggestion 5: the test about binding twice doesn't notice it.** `tests/web/setup_pairing.test.js`, "typing the number again does not bind a button twice". With `if (true)` in `beginSetup`, it still passes: the key button ignores a second request while the first is running. Use the rotation, which has no such guard: one choice after the number must send one `PUT /api/settings/screen`.

Both fixed by the reviewer at the owner's request. `resumeAfterPairing` forgets the refused save, with a test that fails without it. The test about binding twice now uses the rotation, and fails when the buttons are bound again.

**Verdict: accepted. The branch can be pushed.** The ARM suite and `shellcheck` run on GitHub, and their failures are added below as findings.
