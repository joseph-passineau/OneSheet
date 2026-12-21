# Epic 07: installer, updates and user guide

**Branch:** `epic/07-install`

## Goal

Version 1.0. Someone who isn't a developer opens the guide on their Raspberry Pi, copies one line, waits a few minutes, and scans the code on their screen. After that, OneSheet starts by itself, and a button on the phone updates it. They never need to open a terminal again.

**Not in this epic:**

| Left out | Comes with |
|---|---|
| Turning the screen itself off instead of showing black ([G5](../gaps.md#g5-kiosk-setup-on-current-raspberry-pi-os)) | after the first real install, which will tell whether the screen wakes up |
| A ready-made SD card image | later, with the same release |
| Automatic updates | later, if the owner wants them |
| Classic theme, and the theme page | later |

## Before starting

- [x] Epic 06 is reviewed and merged.
- [x] The owner has approved this epic (2026-12-19), and:
  - [x] [0014](../adr/0014-install-layout.md), what the command installs and where
  - [x] [0015](../adr/0015-updates.md), updates started by hand
  - [x] the new "Updates" page of the mockup

No new dependency of the application is needed.

**Coder: if a box above is not ticked, stop and say so.**

## Order

| # | Task | Needs |
|---|---|---|
| 1 | [Version and health](#task-1-version-and-health) | nothing |
| 2 | [The release archive](#task-2-the-release-archive) | 1 |
| 3 | [Installer](#task-3-installer) | 2 |
| 4 | [Full screen](#task-4-full-screen) | 3 |
| 5 | [Updater](#task-5-updater) | 3 |
| 6 | [Updates page](#task-6-updates-page) | 5 |
| 7 | [Trying it all on ARM](#task-7-trying-it-all-on-arm) | 4, 5 |
| 8 | [Publishing a release](#task-8-publishing-a-release) | 7 |
| 9 | [User guide](#task-9-user-guide) | 6 |
| 10 | [Documents](#task-10-documents) | 8, 9 |

## Decisions for every task

The decisions of [epic 06](06-setup.md#decisions-for-every-task) still apply. In addition:

**Every failure speaks to a person.** The installer and the updater end with one sentence that says what happened and what to do, never with a raw error. The details go to a log, and the sentence gives its place.

**Nothing is left half done.** Every step can be interrupted by a power cut. Running it again finishes the work. A version counts as installed only once its `complete` file exists, written last.

**Shell scripts stay short.** They only do what Python can't do yet. They start with `set -euo pipefail` and are checked by `shellcheck`, added to `tools.check`. It runs when it is installed, and always on GitHub. `tools.check` says clearly when it is missing. Never disable one of its rules.

**User files are never deleted**, except by `--remove-data`.

**The actions of GitHub are pinned** by their full identifier, as in `check.yml`.

## Task 1: version and health

**Files:** `web/routes.py`, `web/display_view.py`, `web/companion_view.py`, `web/static/connection.js`, `__main__.py`

- `GET /api/health`, without PIN: `version`, `playing` (true or false), and `ready`, true once the service has published its first view. No title, no name.
- `python -m onesheet --version` prints the version and stops, without opening the database.
- The version is written once, in `pyproject.toml`.
- Both views carry the version. A page that receives another version than its own reloads, once. If the version still differs after that, it waits 10 minutes before trying again, so it can't reload in a loop.
- The companion doesn't reload while a field is being filled in. It waits until the field is left.

**Done when** tests cover each bullet, with a made-up new version.

## Task 2: the release archive

**Files:** new `tools/build_release.py`, `packaging/`

`onesheet-1.0.0-arm64.tar.gz` contains:

| Content | Detail |
|---|---|
| `wheels/` | The app and every package of `uv.lock` without the development ones, for Python 3.13 on 64-bit ARM |
| `requirements.txt` | Their exact versions and fingerprints, from `uv export` |
| `setup.sh` and the service files | Task 3 |
| `VERSION` | The version |

Beside it, `release.json` gives the version, the name of the archive, its size and its SHA-256.

- Build it on the same system as the Raspberry Pi: Debian 13, ARM. Then pip chooses the right files by itself. Refuse any package without a ready-made file.
- The archive never contains tests, documents, or anything from the home folder.
- The build fails if the tag, `pyproject.toml` and `VERSION` don't say the same version.

**Done when** tests cover the contents, the versions that differ, and a package without a ready-made file.

## Task 3: installer

**Files:** new `site/install.sh`, `packaging/setup.sh`, `packaging/onesheet.service`

**`install.sh`** is the line people copy. It is under 60 lines and rarely changes: it checks the system, downloads `release.json` and the archive of the latest release, checks the SHA-256, opens it in a temporary folder, and starts its `setup.sh`. Put everything in a function called on the last line, so a download cut in half does nothing. `--version 1.0.0-rc1` chooses a release.

**It refuses, before any change:**

| Situation | Sentence |
|---|---|
| Not 64-bit ARM, or not Debian 13 | "OneSheet needs Raspberry Pi OS (64-bit) with desktop. See the guide:" and its address |
| No desktop | The same |
| Started as the administrator | "Run this command without sudo. It will ask for the password if needed." |
| Less than 1 GB free | "Not enough space on the card. Free at least 1 GB, then try again." |
| No internet | "The internet can't be reached. Check the Wi-Fi, then try again." |

**`setup.sh`**, each step showing one line:

1. Adds `python3-venv` and `chromium` if they are missing.
2. Creates `versions/<version>/` with its own Python environment, and installs from `wheels/` only: `--no-index`, `--require-hashes`, `--only-binary :all:`.
3. Runs the new version with `--version`. If that fails, it stops there, and the version in use is untouched.
4. Lets a normal program use port 80: `net.ipv4.ip_unprivileged_port_start=80` in `/etc/sysctl.d/90-onesheet.conf`.
5. Installs the user services, and `loginctl enable-linger`, so they start without a login.
6. Turns off the screen blanking with `raspi-config nonint do_blanking 1`.
7. Moves the `current` link, starts the service, and waits until `/api/health` says it is ready.
8. Sets up the full screen of task 4.
9. Ends with "OneSheet is ready. Restart the Raspberry Pi to start the show." and offers to restart. Without a terminal to answer, it doesn't restart.

- Run again, it does only what is missing or different, and says "Already up to date" when nothing is.
- `~/.local/share/onesheet/uninstall` removes everything it added, and keeps `~/.onesheet`. `--remove-data` removes that too, after a confirmation.
- The service restarts 5 seconds after a failure, without a limit. It waits for no network: epic 06 made it start without one.

**Done when** tests cover each refusal and each step with made-up system commands on the `PATH`: a first install, a second one, one stopped after each step then run again, and an uninstall.

## Task 4: full screen

**Files:** new `packaging/onesheet-kiosk`

- The installer adds one marked block to `~/.config/labwc/autostart`, the place used by [Raspberry Pi's tutorial](https://www.raspberrypi.com/tutorials/how-to-use-a-raspberry-pi-in-kiosk-mode/). It keeps every other line of the file. Uninstalling removes only that block.
- `onesheet-kiosk` waits until `/api/health` answers, then starts `chromium --kiosk http://127.0.0.1/display` with its own profile folder. While it waits, the desktop stays visible: that is normal.
- If the browser stops, it starts again after 3 seconds. After a power cut, it must not ask to restore the pages.
- One copy at a time.
- `--exit` closes the browser and leaves the desktop, for someone who plugs in a keyboard. The guide explains it.

**Done when** tests cover each bullet with a made-up browser. Write in the Report every browser option whose effect wasn't seen on a real Raspberry Pi.

## Task 5: updater

**Files:** new `src/onesheet/updates.py` (the rules) and `updater.py` (the work), `packaging/onesheet-update.service`

The rules are in [0015](../adr/0015-updates.md). Nothing starts it except the button of task 6: no timer, and no look at GitHub at the start.

**Looking for a version** reads the `release.json` of the latest release, in a daemon thread of OneSheet. It compares the numbers, so 1.10.0 is newer than 1.9.0. An older one is never offered.

**`python -m onesheet.updater`** installs it:

1. Reads `release.json` again. Stops if it isn't newer, or if something is playing.
2. Downloads the archive, 200 MB at most, and checks its SHA-256.
3. Installs it beside the version in use, with the `setup.sh` of the archive. Only the steps that don't need the administrator.
4. Checks again that nothing is playing.
5. Stops the service, copies the database with SQLite's own backup, moves the link, starts the service.
6. Waits 2 minutes at most for `/api/health` with the new version and `ready`, then 30 seconds more to see that it stays up.
7. If it doesn't: puts back the link and the database, and starts the old version.
8. Deletes the versions older than the previous one.

- The updater is a separate service, so restarting OneSheet doesn't stop it. Two can't run at once.
- A power cut between steps 5 and 7 is repaired at the next start of the Raspberry Pi, before OneSheet starts.
- It restarts the browser only when `onesheet-kiosk` itself changed.
- Each update writes one result for the companion, and its details in `~/.onesheet/logs/`.

**Done when** tests cover each step and bullet with a made-up GitHub and service: a good update, one that never answers, one that answers then stops, one that changes the database, a damaged archive, a full card, and a power cut after each step. One test checks that a service left alone for a week never asks GitHub anything.

## Task 6: updates page

**Files:** `web/settings_view.py`, new `web/update_routes.py`, `web/templates/companion.html`, new `settings_updates.js`

- The mockup's page "Updates": the version, then "Look for a new version". When there is one, its number, its notes, and "Install version 1.1.0". Protected by the PIN.
- The notes come from GitHub: show them as plain text, never as HTML.
- "Install" starts the updater's service. The page shows "Installing… The display will restart.", then the result. The connection is lost while the service restarts: the page says "Restarting…" instead of showing an error, then reloads.
- Outside an installed OneSheet, such as in the simulator or on a PC, the page only gives the version.
- The line of the menu: "Version 1.0.0".
- The results, worded by the service:

| Result | Sentence |
|---|---|
| Nothing newer | "You have the latest version." |
| Done | "Updated to 1.1.0." |
| Undone | "Version 1.1.0 didn't start, so 1.0.0 is back." |
| Something is playing | "Something is playing. Try again after." |
| No internet | "The update server can't be reached. Try again." |
| Card full | "Not enough space on the card to update." |

**Done when** the page looks like the mockup at 390 px wide, and tests cover each bullet and sentence.

## Task 7: trying it all on ARM

**Files:** new `tests/install/`, `.github/workflows/install.yml`

On GitHub's [free ARM computers](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) (`ubuntu-24.04-arm`), with the real archive. Nobody has to lend a Raspberry Pi.

**The system under test** is the official image of Raspberry Pi OS with desktop, started in a container with `systemd-nspawn`. So the installer meets the real `raspi-config`, `labwc` settings, services and packages. Download the image from raspberrypi.com, check its SHA-256, and keep it in GitHub's cache. Its version is written in one place.

**The screen** is a virtual one: `labwc` runs without a graphics chip (`WLR_BACKENDS=headless`), at 1920 × 1080, with the user's own `autostart` file. `grim` takes pictures of it.

| Run | Must end with |
|---|---|
| A first install, then a restart of the container | OneSheet started by itself, `/api/health` ready, and a picture of the full screen with "Set up your display" |
| Setup through the requests, with a made-up TMDB and "Turn right" | A picture with the poster turned a quarter turn |
| The browser is killed | It is back within 15 seconds |
| The container is killed, as in a power cut, then started | The display is back, without a question from the browser |
| The same command again | "Already up to date" |
| An update to a higher version | The new version, with the same settings and history, and the page reloaded |
| An update whose service stops at once | The old version, with the same settings and history |
| An uninstall | Nothing left except `~/.onesheet`, and the `autostart` file as it was before |

- The pictures are kept with the run on GitHub, so the owner and the reviewer can look at them.
- This way of starting the image hasn't been tried. If the image can't start in a container, use a Debian 13 container with systemd and the same packages, with made-up `raspi-config`. If the virtual screen doesn't work either, keep the runs without pictures. Write in the Report which one was used, and why.
- It runs for each pull request that touches `packaging/`, `site/install.sh`, the updater or `uv.lock`, and before each release. It can also be started by hand.

**What it doesn't prove:** the real graphics chip and how smooth it is, the HDMI screen, the Wi-Fi, and finding real players.

**Done when** the runs pass on GitHub. The coder can't push: say in the Report what was tried on the PC. The owner's push shows the rest, and the failures are fixed as review findings.

## Task 8: publishing a release

**Files:** new `.github/workflows/release.yml`, `CHANGELOG.md`, `docs/releasing.md`

- Pushing a tag `v1.0.0` runs every check and task 7, builds the archive, then creates the release with the archive, `release.json` and the notes of that version from `CHANGELOG.md`. If one step fails, there is no release.
- A tag such as `v1.0.0-rc1` creates a trial release, which GitHub doesn't count as the latest.
- The tag must be on `main`.
- Only the last job can write to the repository.
- `CHANGELOG.md` is written for the people who use OneSheet: what changes for them, without technical words.
- `docs/releasing.md` gives the owner the exact commands, and how to withdraw a bad release: publish a higher version, because the displays are never offered an older one.

**Done when** tests cover the choice of notes and the refused tags.

## Task 9: user guide

**Files:** new `site/`, `.github/workflows/site.yml`

The site is at `https://joseph-passineau.github.io/OneSheet/`, made from Markdown by [GitHub's own action](https://github.com/actions/jekyll-build-pages).

| Page | Content |
|---|---|
| Home | What it is, with a large picture of the display, a live demo, and one button: "Install it" |
| What you need | The Raspberry Pi, the screen, the card, the power supply, a free TMDB account. Which Raspberry Pi models work. |
| Install | From an empty card to the show: Raspberry Pi Imager, first start, the line to copy, restarting. One picture per step that needs one. |
| First setup | The five steps on the phone, and how to get the TMDB key |
| Every day | Picking a title by hand first, then what is detected alone, pausing, idle posters, the dark screen |
| Settings | One short part per page of the companion |
| Updates | The button in the companion, and what happens when a version doesn't start |
| If something is wrong | By what is seen: a black screen, "No network connection", the wrong poster, no title found, a forgotten PIN, an image on its side. How to send a report. |
| Privacy | What is kept, where, what is sent to TMDB and GitHub, and how to delete everything |

- Simple words and short sentences. Explain "terminal" and "Wi-Fi network" the first time.
- **Picking by hand is a normal way to use OneSheet**, not a workaround. Say honestly that some apps, such as Netflix, may not give the title.
- Pictures come from the simulator and the mockup, with made-up titles only. The live demo is the mockup, copied when the site is built, never by hand.
- The look is that of the companion: dark, readable on a phone, no outside font, script or counter.
- The TMDB logo and its notice are at the bottom.
- `install.sh` is served from the same site.
- `tools/check_pages.py` also checks the links between the pages and to their titles, that each picture exists and has a description, and that the command in the guide is the one of the installer.
- A pull request builds the site without publishing it. A merge into `main` publishes it.

**Done when** the checks pass, and every page reads well at 390 px and on a computer.

## Task 10: documents

- `README.md` becomes short, for a visitor: a picture, what it does, the link to the guide, the line to install, then a link for developers.
- `docs/engineering.md` (releases, ARM tests, the site), `docs/glossary.md`, `docs/brief.md`, `docs/roadmap.md`, and the first paragraph of `CLAUDE.md`.
- The version becomes 1.0.0.

## Finishing

Run every check, which includes the tests, with Python 3.13. Fill in the Report, commit it and stop. Don't push or merge.

Then, the owner:

1. Once, on GitHub: Settings, Pages, Source, "GitHub Actions". Two-step verification is already on.
2. Pushes the branch. The ARM runs of task 7 must be green, and their pictures must look right.
3. Merges. The guide is online.
4. Publishes `v1.0.0`.
5. Sends the address of the guide to the friend, who installs it as anyone would. No trial evening is needed. It is the first install on a real Raspberry Pi, so ask for a photo and for anything unclear in the guide. A problem is fixed in 1.0.1, installed with the button.

## Report

*Filled in by the coder.*

- **Tasks done:** All ten tasks, then every must fix (1–38) and suggestion (1–10), one commit each, plus this report. Every check passed on Python 3.13.18 (`tools.check` in 129.59s), including ShellCheck 0.10.0 on the PC. The tests passed: 1099 in 127.77s (2:08). Python 3.11 is no longer supported.
- **Differences from the plan, and why:**
  - Task 1: added `onesheet/version.py` and `web/health_routes.py` so shared version reading is not copied and `routes.py` stays under 300 lines. The page version guard is in `connection.js`; it remembers an attempt in `sessionStorage` so a page that stays on the old version waits ten minutes before reloading again. Review fixes added normalized version comparisons for trial versions.
  - Task 2: split the version, platform and wheel checks into `tools/release_checks.py` to stay under 300 lines. `release.json` uses the keys `version`, `name`, `size` and `sha256`. `build_release.py` also refuses to run outside Debian 13 on 64-bit ARM. Trial wheels are matched in normalized form (`1.0.0-rc1` becomes `1.0.0rc1`).
  - Task 3: added `packaging/uninstall` so the uninstaller is also shellchecked. `install.sh` is 56 lines and uses `curl` exit 22 for a missing release or archive. `setup.sh` accepts `--update`, installs the app wheel through a hashed temporary requirements file and syncs before marking a version complete. Initial and updated installs keep the service files, uninstall script and autostart block in each version folder. `tools.check` reports a clear `SKIPPED shell scripts` line when `shellcheck` is missing; `check.yml` installs `shellcheck` so GitHub always runs it.
  - Task 4: `onesheet-kiosk` takes a `flock -n` lock on the outer run and reloads on `USR1` by replacing itself under the same lock. `setup.sh` keeps its files in each version folder and `install_version_files` installs the chosen version's service files, uninstall and autostart block with a `daemon-reload` on switch, rollback and repair. Browser options used and not seen on a real Raspberry Pi: `--kiosk`, `--user-data-dir=…`, `--no-first-run`, `--no-default-browser-check`, `--noerrdialogs`, `--disable-infobars`, `--disable-session-crashed-bubble`, `--hide-crash-restore-bubble`, `--disable-features=TranslateUI` and `--password-store=basic`.
  - Task 5: split the work into `updates.py` (rules), `update_engine.py` (the attempt and recovery), `update_rollback.py` (rollback), `update_files.py` (lock, links, database copy and result), `update_network.py` (GitHub, archive, setup, health and space check) and `update_user_files.py` to stay under 300 lines. The result file is `.onesheet/update-result.json`; details go to `.onesheet/logs/update.log`. I added a `failed` status with the sentence "The update could not finish. Try again." for a damaged archive or another unexpected failure, which is not in task 6's six-row table. Rollback always tries to start the old version and restores its files and database; an unrestored database keeps the backup and unfinished record. A repair script written before the link moves runs recovery with the old version's real Python path, and `onesheet.service` starts it with `ExecStartPre=-`. The update service has no timeout, `run_setup` stops after 30 minutes, and the updater waits up to 2 seconds for its lock. The updater service resolves its real version path at start, checks for 1 GB free before downloading, and catches SQLite errors.
  - Task 6: the routes are `GET /api/updates`, `POST /api/updates/check` and `POST /api/updates/install`. The check runs in a daemon thread and reads the notes from GitHub's latest-release API. The install route deletes the old result before starting the service; the page waits 60 seconds before saying it did not start. The result is worded by the service. Release notes keep line breaks, lose heading `#` marks and stay plain text. Outside an installed OneSheet the page hides everything except the version. Pages and `/static` send `Cache-Control: no-cache` and keep their ETags. I did not take a browser screenshot at 390 px.
  - Task 7: the official image is Raspberry Pi OS 2026-12-18 with its SHA-256 pinned once in `tests/install/image.env`. The suite uses `systemd-nspawn`, a headless `labwc` screen with `grim`, a local TLS fake for GitHub/TMDB and archives built inside the Debian 13 ARM container. Review fixes make the fake origin and health wait use the app's GitHub addresses, set `SSL_CERT_FILE` for user services, allow writable nspawn API files, run on a fresh enlarged copy while caching only the `.xz`, check the filesystem with `e2fsck -f -p` before `resize2fs`, fail on missing pictures, and check the display page reloaded after a good update. It has not run on GitHub because I can't push, and it cannot run on the Windows PC; only static tests and Python compilation were run on the PC. The Debian-container fallback and the screenless fallback were not used.
  - Task 8: added `tools/release_notes.py`, `CHANGELOG.md` with 1.0.0 and 1.0.0-rc1 notes, `docs/releasing.md`, and the draft-then-upload-then-publish release workflow with cleanup on failure. It has not run on GitHub.
  - Task 9: the guide pages are Markdown in `site/` with a dark layout and copied made-up posters from the mockup. The live demo is copied from `docs/mockup/` by the site workflow and hides the classic theme choice when opened with `?guide`. `tools/check_pages.py` now checks page links, heading anchors, navigation titles, picture files and descriptions, and the exact installer command. The guide names Raspberry Pi 3, 4 or 5 and explains `~/.local/share/onesheet/current/onesheet-kiosk --exit`. The site workflow and the 390 px browser look have not been exercised on a machine with Jekyll or a browser.
  - Task 10: set the version to 1.0.0 in `pyproject.toml` and `uv.lock`, and updated `README.md`, `docs/engineering.md`, `docs/glossary.md`, `docs/brief.md`, `docs/roadmap.md` and the first paragraph of `CLAUDE.md`.
  - Review fixes: added a test for each must fix and suggestion, including the 30-second proof, health version and `ready` checks, download size limit, database `-wal`/`-shm` cleanup, exact `RestartSec=5`, `sysctl -p`, linger preservation, page reload guards, uninstall blanking and kiosk stop, and the ARM helper checks.
  - Check of the fixes (18–23): the release workflow and ARM build command set `PYTHONPATH=src`; recovery and rollback share `put_back` and `finish_rollback`, which remove the record before the backup, repair script and new version; the ARM image runs `e2fsck -f -p` and accepts exit codes 0 and 1 before `resize2fs`; the installer tests use fast shell wrappers, real tools where safe, and `ONESHEET_HEALTH_ATTEMPTS` (2 in the health-version test); the WAL test checks sidecars before opening SQLite and the kiosk test checks that a second browser never overlaps the first; and OneSheet now requires Python 3.13 only in `pyproject.toml`, `uv.lock`, `check.yml`, ADR 0014 and `docs/engineering.md`.
  - First runs on GitHub (24–26) and second-check suggestions (8–10): the kiosk test uses `sys.platform == "win32"`, and `tools/check.py` runs mypy with `--platform linux` as well. The ARM container uses `SYSTEMD_NSPAWN_API_VFS_WRITABLE=network` and comments out the card partitions in its copy of `/etc/fstab`. The ARM runner now prints the time at the start of each step; on failure it prints the last 100 lines of `nspawn.log` and the last container command, copies the logs, journal and pictures into `artifacts/` before closing the image, creates `/var/log/journal` before the first start, and never hides the first error. Added a damaged-checksum installer test, started test scripts in their own session, and removed the old Python versions of shell commands plus duplicate constants from `fake_pi_state.py` and `fake_pi_overrides.py`.
  - Second runs on GitHub (27–28): the ARM runner now waits for `/run/user/1000/bus` and `/run/user/1000/wayland-0` in a "Wait for pi's desktop session" step after every container start, up to 120 seconds, and prints `systemctl status lightdm`, `loginctl list-sessions` and `journalctl -b -u lightdm --no-pager` before failing with "The desktop session of pi did not start"; it never enables linger or starts `user@1000.service`. The wait lives in new `tests/install/desktop_session.py` to keep `image_system.py` under 300 lines, while `Machine._wait_boot` still waits for systemd. Failure reporting now reads the journal with `container_run` and `journalctl -b --no-pager` while the container runs, and reads the image folder only after it has stopped; progress and last-command tracking moved to `tests/install/arm_log.py` so `arm_report.py` can import `image_system.py` without a cycle. Tests cover the wait, the diagnostics and the container-first journal.
  - Third runs on GitHub (29): the test image's LightDM configuration now has `[LightDM]` with `logind-check-graphical=false` above `[Seat:*]`, since the container has no graphics device for logind to mark seat0 as graphical; this file is only in the test's copy of the image. Desktop-session diagnostics now include `loginctl show-seat seat0`, and failure artifacts copy the image's `/var/log/lightdm/` to `artifacts/lightdm/`. Tests cover the LightDM configuration, the new diagnostic and the LightDM log copy.
  - Fourth runs on GitHub (30): the test image now masks `lightdm.service`, no longer writes `50-onesheet-test.conf`, and no longer pre-creates `/home/pi` so Raspberry Pi's `userconf` can move the assistant's home. After the first start it runs `/usr/lib/userconf-pi/userconf pi '<password hash>'` as root and requires uid 1000; after every start it starts `labwc` as `pi` with `systemd-run --property=PAMName=login` and the headless WLR environment, then keeps the desktop-session wait. LightDM's automatic login and Raspberry Pi's first-start setup are not tested because they need text consoles that a container doesn't have; they are part of Raspberry Pi OS, not of OneSheet. Tests cover masking, removing the config, the userconf call and uid check, the login-session command and the three starts.
  - Fifth runs on GitHub (31): before the ARM suite the workflow prints `/proc/sys/kernel/apparmor_restrict_unprivileged_userns` and sets `kernel.apparmor_restrict_unprivileged_userns=0` with `sudo sysctl` when the file exists, as Chromium's documentation recommends; it changes only GitHub's temporary runner. Tests check that the workflow does this before the suite and that `--no-sandbox` is absent from the kiosk and test scripts.
  - In-container check (32): after `pi`'s desktop session starts, the runner runs `unshare --user --map-root-user true` as `pi` inside the container; if it fails it stops before any phase with "User namespaces are blocked inside the container" and the command's error. Tests cover the command and user, the failure message, and that `run.py` calls the check after the desktop-session wait.
  - Sixth runs on GitHub (33): the container's stop and power cut now use `machinectl poweroff` or `machinectl terminate` and wait up to 60 seconds for `machinectl show onesheet-test` to fail and the `systemd-nspawn` process to end; this lives in `tests/install/machine_control.py`. `start` refuses a still-registered container and prints `nspawn.log` if `systemd-nspawn` ends during start. Tests cover terminating, stopping, the timeout, a registered start refusal and the start log.
  - Poster in the turned picture (34): the logs from run 50698176077 (`onesheet.log` line 54) show the chosen poster with `url='/posters/poster.svg'`, followed by no `httpx` request to `image.tmdb.org`; the cause was in the test fake. `fake_origin.py` advertised `/poster.svg` with `image/svg+xml`, but OneSheet's `poster_store.py` accepts only file names matching `[A-Za-z0-9_-]+\.(jpg|png)`, so the poster keeper skipped it and the server returned 404, leaving the red failure curtain. The fake now generates a purple and gold "PAPER FOXES" PNG at `/poster.png`; before the picture, the test waits up to 30 seconds for `GET /posters/poster.png` to answer 200 and fails with "The poster was not downloaded" plus the end of `onesheet.log` if it doesn't. Tests cover the accepted PNG path and the wait before the picture.
  - Seventh runs on GitHub (35): disk reporting lives in `tests/install/disk_usage.py`. Every step prints `df -h /` inside the container and `df -h` of the runner's work folder; after the build and after each phase it prints `du -sh` of `/opt/onesheet-test`, `/home/pi/.cache` and `/home/pi/.local/share/onesheet`. After the build it removes the `uv` and pip caches while keeping `/opt/onesheet-test/releases`; must fix 37 corrected an earlier version that also removed `/opt/onesheet-test/repos`. Before each phase it checks for at least 1.5 GB free and stops with "The test card is too small" plus the last numbers if not. The 1 GB limits of the installer and updater are unchanged. Tests cover the reports, cleanup paths, phase checks and wiring.
  - Eighth runs on GitHub (36): `IMAGE_EXTRA_BYTES` is now 8 GB. Before starting the fake origin the runner prints `ss -ltnp 'sport = :443'` inside the container and stops with "Port 443 is already in use on the runner" and that output if a listener is found. If `onesheet-origin.service` stops during startup it prints `journalctl -u onesheet-origin --no-pager` immediately. Tests cover the card size, port check, journal output and wiring.
  - Ninth runs on GitHub (37): removed `/opt/onesheet-test/repos` from `CLEANUP_PATHS`, because the phases still read `/opt/onesheet-test/repos/current/site/install.sh`; build cleanup keeps removing only the `uv` and pip caches. Tests check that no cleanup path is used in `arm_scenarios.py` or `run.py`.
  - Tenth runs on GitHub (38): `enable_linger` now runs `loginctl show-user "$USER_NAME" --property=Linger --value` and treats anything other than `yes` as linger off. The made-up `loginctl` answers that query and fails on any command the real tool does not have, `show-linger` included. Tests cover the made-up command's answers and rejection, the second install saying "Already up to date" without `enable-linger`, and a first install with linger already on not writing `linger-enabled` so uninstall leaves linger on. I searched every command and option in `packaging/` and `site/` against the made-up wrappers and the real tools' accepted syntax: no other command was accepted by the made-up Raspberry Pi but rejected by the real one; `loginctl show-linger` was the only case. The Chromium flags are still unverified on a real Chromium, as noted under Task 4.
- **Not tested, or not certain:**
  - No real Raspberry Pi, real Chromium, real `labwc`, HDMI screen, Wi-Fi or Cast player was used. The kiosk `USR1` reload, lock and desktop-close command were tested with made-up commands, not real Chromium or `labwc`.
  - The ARM checks on this PC are source-level and made-up tests because the suite cannot run on Windows. The owner's GitHub runs on pull request 10 reached the tenth run: must fix 37 works, and the first install, restart, phone setup, killed browser and power cut passed; the second install failed because the broken linger check made it think linger had changed. The corrected linger check has not run on GitHub yet. LightDM's automatic login and Raspberry Pi's first-start setup are not tested because they need text consoles that a container doesn't have; they are part of Raspberry Pi OS, not of OneSheet. Release publishing, GitHub Pages deploy and real Raspberry Pi use remain unverified.
  - `shellcheck` is not installed on this PC; the check passed using the temporary ShellCheck 0.10.0 binary, and `tools.check` plainly skips that one check when the binary is missing.
  - The restart question was tested without a terminal (`/dev/tty` unavailable); the interactive yes path and real reboot were not tried.
  - The guide was checked by `tools/check_pages` and Markdown structure, not read in a real browser at 390 px.
  - The tests ran on Python 3.13.18 only; Python 3.11 was not run after support was removed.
- **Questions for the owner:** None. The review answered the earlier questions.

## Review

*Reviewed once, as a whole, on 2026-12-20, at `7d14c3c`.*

**Verdict: changes needed.** The structure is good: small modules, clear names, real refusals, and nothing hidden from the checks. But an installed OneSheet would not start the show (must fix 1), an update can leave the display off (2 to 5), and the ARM runs can't pass as written (12).

**What was run:** every check passed, and the tests passed on Python 3.11 and 3.13 (1007 each). The code was also broken on purpose in 40 ways: the tests noticed 30. The failures below were reproduced, except where the text says otherwise. The Updates page and the guide were looked at in a browser, at 390 px and on a computer.

### Must fix

- [x] **Must fix 1: the installed service listens on the wrong port.** `packaging/onesheet.service`. It runs `python -m onesheet` without `--port`, and the default is 8080. `setup.sh`, the kiosk, the updater and the guide all use port 80, so the installation ends with "could not finish" and the screen stays on the desktop. Use `ExecStart=… -m onesheet --port 80`. Keep 8080 as the default for developers. The made-up Raspberry Pi answers on port 80 whatever the service file says: make it read the port of the installed `ExecStart`, so this mistake fails a test.

- [x] **Must fix 2: a database error leaves OneSheet off.** `update_engine.py`, `updater.py`. Only `OSError` is caught, and `sqlite3.Error` isn't one. With "database or disk is full" during the copy, the service is stopped and never started again, the unfinished record stays, and no result is written. The same happens when restoring. Catch `sqlite3.Error` wherever `OSError` is caught in `_activate`, `_rollback`, `recover` and `main`. Give "Not enough space on the card to update." when SQLite's code is `SQLITE_FULL`.

- [x] **Must fix 3: going back can stop halfway.** `update_engine.py`, `_rollback`. If deleting the new version fails, `start()` is never reached and the old version stays off. Put the link and the database back, start the old version, and only then delete the new one. A failed deletion is a warning in the log. Whatever fails, always try to start the service. If the database can't be restored, keep the backup and the unfinished record for the next start.

- [x] **Must fix 4: the repair after a power cut depends on the version that may be broken.** `packaging/onesheet.service`. `ExecStartPre` uses `current/bin/python`, which is the new version after a cut. If that version can't start, the repair can't either, and it fails again every 5 seconds. Any other error of the repair also prevents OneSheet from starting. Before moving the link, write in `~/.local/share/onesheet/` a small script that runs the repair with the Python of the **old** version, by its real path. Start it from the service with `ExecStartPre=-`, so its failure never blocks the start. Remove it when the update ends. Test with a new version whose Python fails.

- [x] **Must fix 5: systemd can stop the updater in the middle.** `packaging/onesheet-update.service`. `TimeoutStartSec=10min` covers the download, the installation on a slow card and 2 to 5 minutes of proof. If it ends between "stop" and "start", OneSheet stays off. Use `TimeoutStartSec=infinity`, and give `run_setup` its own limit of 30 minutes, before anything is stopped. Its end gives "The update could not finish. Try again."

- [x] **Must fix 6: after an update, the pages keep the old scripts.** `web/app.py`. `/static` and the pages are sent without `Cache-Control`, so a browser may reuse old files. Reproduced with files 30 days old: the page reloaded as 1.1.0, with the scripts and styles of 1.0.0. The kiosk keeps its profile folder, so even a restart may not help. Send `Cache-Control: no-cache` with the pages and everything in `/static`. The `ETag` already there keeps it fast. Test the header.

- [x] **Must fix 7: the Updates page gives a wrong result after "Install".** `settings_updates.js`, `update_routes.py`. Reproduced:
  - The result of the previous update is still in the file. One second after the button, the page shows "Updated to 1.1.0." and stops looking, while 1.2.0 is being installed.
  - The updater needs a few seconds to start on a Raspberry Pi. After 3 empty answers, the page says "Could not start the update. Try again.", although it is starting.

  Delete the old result in the install route, before starting the service. Wait 60 seconds, not 3, before saying that it didn't start.

- [x] **Must fix 8: the notes of a version can't be read.** `settings_updates.js`, `companion.css`. The line breaks are lost, and the signs of the changelog show: "### Install from the phone - One line on… - After a restart…". Keep the line breaks (`white-space: pre-line`), and have the service remove the `#` at the start of titles. Still plain text, never HTML.

- [x] **Must fix 9: the display can lose its browser after an update.** `update_files.py`, `restart_browser`. The new kiosk is started from `onesheet-update.service`. When that service ends, systemd stops everything it started, so the browser closes, and it was outside the desktop's session anyway. (From systemd's documented behaviour, not reproduced here.) Let the running kiosk do it: on a signal such as `USR1`, it closes the browser and replaces itself with `exec "$ROOT/current/onesheet-kiosk" --run`. `restart_browser` only sends the signal. Keep the lock during the `exec`, and test it.

- [x] **Must fix 10: going back leaves the new version's services.** `setup.sh`, `run_update`. The service files, the `autostart` block and `uninstall` are replaced before the new version has proved itself, and the return to the old version doesn't put them back. A mistake in a new service file would also break the old version. Keep these files in each version folder. The updater installs those of the new version just before the switch, and those of the old one when it goes back, including in the repair after a power cut. Run `systemctl --user daemon-reload` each time.

- [x] **Must fix 11: a trial version can't be built, installed or updated.** Python writes `1.0.0-rc1` as `1.0.0rc1`.
  - `tools/release_checks.py` refuses to build it: "has no ready-made wheel". Reproduced.
  - In `setup.sh`, the name of the wheel and the answer of `--version` wouldn't match either.
  - `is_newer("1.0.0", "1.0.0-rc1")` is false, so someone on a trial is never offered the final version.

  Compare the versions in one normalized form, in one place, and find the app's wheel by `onesheet-*.whl`. A trial version is older than the final version with the same number. A trial is still never offered.

- [x] **Must fix 12: the ARM runs can't pass, or could pass without proving enough.** `tests/install/`, `install.yml`.
  - `fake_origin.py` serves `/OneSheet/releases/…`, but the real address is `/joseph-passineau/OneSheet/releases/…`: it answers 404 to the installer and to the updater. Reproduced. `wait_origin` uses the same wrong address, so it doesn't notice. Take the address from `update_network.py`.
  - `httpx` uses its own list of certificates (`certifi`), not the system's, so OneSheet will refuse the made-up GitHub and TMDB. Set `SSL_CERT_FILE` for the user services of the container.
  - `systemd-nspawn` without a private network makes `/proc/sys` read-only, so `sysctl -p` will fail. (From systemd's source, not tried.) Set `SYSTEMD_NSPAWN_API_VFS_WRITABLE=yes` in the test only.
  - The image is changed by the run, then kept in GitHub's cache: the next run starts from a used system. Work on a copy, and cache only the `.xz`.
  - The image isn't enlarged, and the installer asks for 1 GB free after three builds. Enlarge the copy before starting it.
  - A missing picture only prints "picture skipped": it must fail the run.
  - After the good update, nothing checks that the page reloaded. Check it, for example in the requests received by the service.

- [x] **Must fix 13: the restart is never offered.** `setup.sh`, `finish`. With `curl … | bash`, the input is the script, not the keyboard, so `[ -t 0 ]` is always false. Ask and read through `/dev/tty` when it can be opened, otherwise don't ask.

- [x] **Must fix 14: uninstalling doesn't put everything back.** `packaging/uninstall`.
  - `do_blanking 0` runs after the cleaning and adds a `swayidle` line to the same `autostart` file, even if the blanking was already off before OneSheet. Save the state before the installation (`raspi-config nonint get_blanking`), turn it on again only if it was on, and do it before the cleaning. Make the fake `raspi-config` write that line like the real one.
  - The kiosk keeps running until the restart. Close it first with `onesheet-kiosk --exit`.

- [x] **Must fix 15: the guide is wrong or incomplete in two places.**
  - `what-you-need.md` lists the Zero 2 W and asks for 1 GB of memory. It has 512 MB. Remove it from the list, and say "Raspberry Pi 3, 4 or 5".
  - Task 4 asks the guide to explain `onesheet-kiosk --exit`. Add it to "If something is wrong", with the full command: "To see the desktop".

- [x] **Must fix 16: two leftovers of epic 06.** `diagnostics.js`.
  - The error "Enter the PIN." of the download stays when the page is opened again. Clear it in `loadDiagnostics`.
  - `saveFile` releases the file right after the click, which can cancel the download on some phones. Release it one minute later.

- [x] **Must fix 17: ten breakages that no test notices.** Add a test for each:
  - The 30 seconds of proof can be removed. In `updater_helpers.py`, the two questions "is something playing" use up `good_polls`, so "answers then stops" really tests a version that never answers. Count only the answers of the new version.
  - The health check can accept another version, or a version that isn't `ready`.
  - The 200 MB limit during the download can be removed.
  - Going back can leave the `-wal` and `-shm` files of the new database beside the old one, which can damage it.
  - `RestartSec=5` can become 500.
  - `setup.sh` can skip `sysctl -p`, so port 80 only works after a restart.
  - `uninstall` can turn off `linger` even when OneSheet didn't turn it on.
  - `display.js` and `companion.js` can ignore the new version, so the open pages never reload. Only the function is tested, not its use.

### Suggestions

- [x] **Suggestion 1: full card during the installation.** `pip` without space gives "The update could not finish." Check for 1 GB free before the download, as `install.sh` does, and give "Not enough space on the card to update."
- [x] **Suggestion 2: power cut just after the installation.** Run `sync` before writing `complete`, so a version marked complete can't contain empty files.
- [x] **Suggestion 3: `install.sh` blames the Wi-Fi for everything.** A version that doesn't exist, or GitHub answering with an error, isn't a Wi-Fi problem. When `curl` exits with 22, say "This version can't be downloaded. Try again later."
- [x] **Suggestion 4: check the right version at the end of an installation.** `setup.sh`, `activate` accepts any version that answers `ready`. Compare it with `VERSION`.
- [x] **Suggestion 5: the updater reads its files through `current`.** Once the link has moved, what it still has to load comes from the new version. Reproduced on Linux. Start it by the real path of the version.
- [x] **Suggestion 6: reading the state takes the updater's lock.** `update_is_running` holds it for a moment. An updater starting right then gives up without a result. Try for 2 seconds before giving up.
- [x] **Suggestion 7: the live demo shows the classic theme,** which 1.0 doesn't have. Hide that choice when the demo is in the guide.

### Answers to the coder's questions

- **The extra sentence:** "The update could not finish. Try again." is good. Keep it.
- **`shellcheck` missing on a PC:** the clear "SKIPPED" message is enough, since GitHub always runs it.
- **If the official image doesn't start on GitHub:** repair the setup of the image first. Use the Debian 13 container only if the image can't work, as task 7 says.

### Documents

Set epic 06 to "Done" and epic 07 to "Being built" in `docs/epics/README.md`.

### Not verified

- No GitHub workflow has run: ARM runs, release, site. The owner's push will show them, and their pictures must be looked at.
- The guide was looked at through a simple conversion of its pages, not through GitHub's own tool.
- No real Raspberry Pi, `labwc`, Chromium on ARM, phone or player. In particular, whether a user `autostart` file replaces the system's own, which starts the panel of the desktop.
- `shellcheck` isn't installed on this PC, so the scripts were only read.

### Check of the fixes

*Checked on 2026-12-20, at `7259d11`.*

**Verdict: changes needed, and close.** Must fixes 1 to 11 and 13 to 17, and the seven suggestions, do what was asked, except for the points below. Tried on a real Linux: the kiosk restarting on `USR1` with its lock kept, the restart question through `curl … | bash`, and the service lines with systemd, including a repair that reloads systemd during the start. In a browser, the notes of a version can be read. Of 40 breakages of the fixes, the tests noticed 38.

- [x] **Must fix 18: the release can't be built.** `tools/release_checks.py`. It now imports `onesheet.version`, but GitHub builds the archive with the system's Python, where OneSheet isn't installed: `ModuleNotFoundError: No module named 'onesheet'`. Reproduced. It stops both `release.yml` and the ARM runs (`build_command` in `tests/install/run.py`). Run both with `PYTHONPATH=src`: with it, the build gets past this point. Add a test that runs `python -S -m tools.build_release --help` with only `PYTHONPATH=src`, so the installed packages aren't found, and check that both places set it.

- [x] **Must fix 19: an unfinished repair erases the history at every start.** `update_engine.py`, `recover`. It puts the database back, then deletes the new version, then installs the old service files, and only then removes the unfinished record. If one of these later steps fails, the record stays, and each following start puts the old database back again. Reproduced: a film watched after the repair was gone at the next start. Use the same order as `rollback_update`: the link, the database and the service files; then remove the record, and only then the backup, the repair script and the new version. Once the database is back, a failure of the rest is a warning in the log. Share this code with `_put_back` and `_finish_rollback` instead of keeping two orders. Test it with a deletion that fails, then a second start.

- [x] **Must fix 20: the image of the ARM runs can't be enlarged.** `tests/install/image_mount.py`. `resize2fs` refuses a disk that was used since its last check: "Please run 'e2fsck -f' first". Reproduced on a made-up disk. Run `e2fsck -f -p` on the partition just before, and accept its exit codes 0 and 1.

- [x] **Must fix 21: the tests are too slow, and one fails.** The tests take almost 8 minutes on this PC. They took 14 seconds in epic 04. 25 tests of `test_installer.py` and `test_uninstall.py` take 320 seconds of it, because each made-up command starts a new Python.
  - `test_activate_requires_the_health_version_to_match` waits for the 60 real attempts: 59 seconds alone, with a limit of 60. It failed here on both versions of Python. Let `setup.sh` read the number of attempts from `ONESHEET_HEALTH_ATTEMPTS`, 60 by default, and use 2 in this test.
  - Use the real `cat`, `ln`, `mv`, `readlink`, `sha256sum` and others when they only touch the test's own folder. Write the simplest made-up commands (`uname`, `id`, `df`, `sleep`, `sync`, `dpkg`) in shell. Keep Python for those that need it.
  - The whole suite should take less than 2 minutes on this PC. Don't remove a test, and don't raise a limit to get there. Give the time in the Report.

- [x] **Must fix 22: two breakages that no test notices.**
  - `test_rollback_removes_the_new_database_wal_and_shm_files` opens the database before looking for the `-wal` and `-shm` files, and SQLite removes them by itself. Look for the files first.
  - On `USR1`, the kiosk can forget to close the old browser: two would run. Check that the first browser is stopped before the second starts.

- [x] **Must fix 23: support Python 3.13 only.** The owner decided it on 2026-12-20. The installer only accepts Raspberry Pi OS based on Debian 13, which comes with 3.13, so nobody can run OneSheet on 3.11.
  - `pyproject.toml`: `requires-python = ">=3.13"` and `target-version = "py313"`. Run `uv lock`, without upgrading any package, then apply what `ruff` asks.
  - `.github/workflows/check.yml`: remove the matrix, and use 3.13.
  - `runner.py` and `test_runner_start.py`: keep `asyncio.timeout` and the test, which are still right. Reword the two comments that give 3.11 as the reason.
  - Write the decision in `docs/adr/0014-install-layout.md` and the supported version in `docs/engineering.md`. Leave the reports of the earlier epics as they are.
  - From now on, the tests run once, as part of `tools.check`. No second run on another version.

**Still not verified:** no GitHub workflow has run, and nothing was tried on a Raspberry Pi. `shellcheck` was run by the coder, not here.

### Second check of the fixes

*Checked on 2026-12-20, at `73a684a`.*

**Verdict: accepted. The branch can be pushed.** Must fixes 18 to 23 do what was asked. Reproduced again: the release build starts without OneSheet installed, and a film watched after a failed repair is still in the history at the next start. Every check passes in 131 seconds, tests included, instead of about 8 minutes. 81 tests of the installer, the kiosk, the updater and the release also pass on Linux, in 6 seconds. Of 33 breakages, the tests noticed all but the one of suggestion 8 and one without consequence.

The epic is done once the ARM runs are green on GitHub and their pictures look right. Their failures are added below as findings. These suggestions can be done in the same round:

- [x] **Suggestion 8: test a damaged download.** `site/install.sh` compares the SHA-256, but no test notices when that comparison is removed. Give a wrong `sha256` in the made-up `release.json`, and expect "The download was damaged" with nothing installed.
- [x] **Suggestion 9: the tests must not use a real terminal.** Started from a terminal on Linux, the installer tests stop forever at "Restart now?", because `setup.sh` opens `/dev/tty`. GitHub has none, so it isn't affected. Start the scripts with `start_new_session=True`.
- [x] **Suggestion 10: remove the old made-up commands.** Only `flock` still uses Python, but `fake_pi_actions.py` and `fake_pi_kiosk.py` keep the Python version of the commands now written in shell. Remove those, and the constants that exist twice in `fake_pi_state.py` and `fake_pi_overrides.py`.

### First runs on GitHub

*Read on 2026-12-20, pull request 10, at `49d8c40`.* The guide's site builds. All the checks pass on Linux, `shellcheck` included, except the types. The image of Raspberry Pi OS is downloaded, checked and enlarged, but doesn't finish starting.

- [x] **Must fix 24: the type check fails on Linux.** `tests/test_kiosk.py`, line 23: `Module has no attribute "windll"`. Reproduced on the PC with `uv run mypy --platform linux`. Test `sys.platform == "win32"` instead of `os.name`: `mypy` understands it, and skips that part on Linux. Never use `type: ignore`. In `tools/check.py`, run the types a second time with `--platform linux`, so a PC finds these errors before GitHub does.

- [x] **Must fix 25: the Raspberry Pi system doesn't start in its container.** `tests/install/image_system.py`. The reviewer asked for `SYSTEMD_NSPAWN_API_VFS_WRITABLE=yes` in must fix 12: that was wrong. It also makes `/sys` writable, and systemd relies on a read-only `/sys` to ignore the partitions of `/etc/fstab` in a container. It then waits for the partitions of the card, which don't exist there, and stops. Read in the source of systemd, not proven: the run kept no log. Use `SYSTEMD_NSPAWN_API_VFS_WRITABLE=network`, which only opens `/proc/sys/net`, where the setting for port 80 is. Also comment out the lines of `/etc/fstab` in the test's copy of the image. Correct the test that looks for `yes`.

- [x] **Must fix 26: a failed run must say why.** `tests/install/`. "The container did not finish starting." was the only clue, and each try needs the owner to push. When anything fails, at any step:
  - Print the last 100 lines of `nspawn.log`, and the output and error of the last command tried in the container, including the one that waits for the start.
  - Copy into `artifacts/`: the whole `nspawn.log`, the container's journal (`journalctl --directory` on its `/var/log/journal`, so create that folder before the first start), OneSheet's `install.log`, `update.log` and `onesheet.log`, and the pictures already taken. Everything in them is made up, so nothing private is published.
  - Do it before the image is closed, and never let this hide the first error.
  - Print a line with the time at the start of each step, to see which one is slow.

Do suggestions 8 to 10 in the same round.

### Second runs on GitHub

*Read on 2026-12-20, pull request 10, at `20cfaaf`.* Must fixes 24 to 26 work. The checks and the site pass. The Raspberry Pi system now starts, the release archives are built, and the installer runs until "Port 80 is allowed for OneSheet". Then `install.log` ends with `Failed to connect to user scope bus via local transport: No such file or directory`, the first `systemctl --user` in `install_user_files`. The step times show the whole run took 2 minutes.

- [x] **Must fix 27: the install starts before `pi` is logged in.** `tests/install/image_system.py`, `Machine._wait_boot`, and `tests/install/run.py`. The test counts on LightDM's automatic login to start `pi`'s session and the headless `labwc` screen, but it only waits for `/bin/true` to work in the container. It never checks the session. On a real Raspberry Pi, the person is logged in to the desktop when they paste the command. After the container starts, wait up to 120 seconds for `/run/user/1000/bus` and `/run/user/1000/wayland-0` to exist, as the step "Wait for pi's desktop session". If they don't come, fail with "The desktop session of pi did not start", after printing `systemctl status lightdm`, `loginctl list-sessions` and `journalctl -b -u lightdm --no-pager`, all run inside the container. Never enable linger, or start `user@1000.service` by hand, to get around it: the installer's linger step would then go untested. If LightDM can't start in the container, say so in the Report with its journal lines, and stop there.

- [x] **Must fix 28: the journal saved after a failure is empty.** `tests/install/arm_report.py`, `_collect_journal`. The run saved `-- No entries --` and "No journal files were found", so the container's journal isn't in `/var/log/journal` of the image. Get it from inside the container while it still runs: `journalctl -b --no-pager` with `container_run`, written to `artifacts/journal.txt`, before the container stops. Keep reading the folder only if the container has already stopped. A test checks that the report asks the container first.

### Third runs on GitHub

*Read on 2026-12-20, pull request 10, at `5e11e82`.* Must fixes 27 and 28 work: the run waited 2 minutes for `pi`'s session, printed why it failed, and saved a full journal. The checks and the site pass. LightDM runs, but `loginctl list-sessions` says "No sessions", and LightDM writes nothing after it starts.

- [x] **Must fix 29: LightDM never starts a login in the container.** `tests/install/image_system.py`, where `50-onesheet-test.conf` is written. LightDM only starts a seat that logind marks as graphical ([its source](https://github.com/canonical/lightdm/blob/main/src/lightdm.c), `logind-check-graphical` in `update_login1_seat`). The container has no graphics device, so seat0 is never graphical and LightDM waits without a word. Add a `[LightDM]` section with `logind-check-graphical=false` to that file, above `[Seat:*]`. Change nothing for the real Raspberry Pi: this file exists only in the test's copy of the image. Also:
  - Add `loginctl show-seat seat0` to the desktop session diagnostics.
  - Save `/var/log/lightdm/` of the image in `artifacts/` after a failure: LightDM writes its details there, not in the journal.
  - If `pi`'s session still doesn't start, stop and write in the Report what those logs say. Don't try other ways to log in.

### Fourth runs on GitHub

*Read on 2026-12-20, pull request 10, at `73036e2`.* Must fix 29 worked as asked, and its logs show why no login is possible this way. Every cause below is proven by the run's logs, or by the source or manual named. None is a guess.

- **Raspberry Pi's user setup never runs.** `userconfig.service` turns `userconf.txt` into the user `pi`. It needs the text console `/dev/tty8` ([its unit](https://github.com/RPi-Distro/userconf-pi/blob/master/debian/userconf-pi.userconfig.service): `StandardInput=tty`, `TTYPath=/dev/tty8`). The journal shows it failing at each try with `Failed at step STDIN`. So the first-start assistant keeps its automatic login: LightDM logs in `rpi-first-boot-wizard`, not `pi`.
- **No login is possible through LightDM.** The container has no text consoles: `Error opening /dev/tty0`, and `loginctl show-seat seat0` gives `CanTTY=no`. systemd-nspawn only gives a container `/dev/console` ([its manual](https://github.com/systemd/systemd/blob/v257/man/systemd-nspawn.xml), `--console=`). LightDM still gives each session a console number, and logind refuses it: `Seat has no VTs but VT number not 0` ([logind-dbus.c](https://github.com/systemd/systemd/blob/v257/src/login/logind-dbus.c)). LightDM has no setting for a seat without consoles. MagicMirror² never uses LightDM in its tests either: it starts `labwc` headless itself ([its workflow](https://github.com/MagicMirrorOrg/MagicMirror/blob/master/.github/workflows/automated-tests.yaml)).

- [x] **Must fix 30: set `pi` up and log it in the way those programs would.** In `tests/install/`, and only in the test's copy of the image:
  - In the image, before the first start: mask `lightdm.service` and remove the `50-onesheet-test.conf` of must fix 29. Neither can work without consoles.
  - After the first start, run as root inside the container Raspberry Pi's own script, with the line of `userconf.txt`: `/usr/lib/userconf-pi/userconf pi '<password hash>'` ([source](https://github.com/RPi-Distro/userconf-pi/blob/master/userconf)). It sets the password, then runs `cancel-rename`, which turns `userconfig.service` off and schedules the removal of the assistant's user. Fail if `pi` isn't uid 1000 afterwards.
  - Start `pi`'s desktop the way a login does: `systemd-run --machine onesheet-test --uid pi --property=PAMName=login`, running `labwc` with `WLR_BACKENDS=headless`, `WLR_RENDERER=pixman` and `WLR_LIBINPUT_NO_DEVICES=1`. With `PAMName=`, systemd opens a real login session ([systemd.exec](https://github.com/systemd/systemd/blob/v257/man/systemd.exec.xml)), which starts `pi`'s user services and `/run/user/1000`, as LightDM's automatic login does on a Raspberry Pi. Never enable linger, or start `user@1000.service`, by hand.
  - Do this after each start of the container: the first one, after the install and after the power cut. Then keep the wait of must fix 27.
  - In the Report and in the comments of `run.py`, write that LightDM's automatic login and Raspberry Pi's first-start setup are not tested, because they need text consoles that a container doesn't have. They are part of Raspberry Pi OS, not of OneSheet.
  - Not proven yet: that this login session gets `/run/user/1000/bus` in the container. If it doesn't, stop and write in the Report what `loginctl list-sessions` and the journal say.

### Fifth runs on GitHub

*Read on 2026-12-20, pull request 10, at `20d748c`.* Must fix 30 works: `pi` is set up, its login session and `labwc` start, and the first install passes ("first install: ok"). After the restart, the after-boot phase fails with "the kiosk browser did not start". The journal shows Chromium, started by the kiosk, failing every 3 seconds with `No usable sandbox! ... If you are running on Ubuntu 23.10+ or another Linux distro that has disabled unprivileged user namespaces with AppArmor ...`.

- **The cause:** GitHub's computers run Ubuntu 24.04, which blocks unprivileged user namespaces through AppArmor ([runner-images issue 10443](https://github.com/actions/runner-images/issues/10443)). Chromium's sandbox needs them ([Chromium's documentation](https://chromium.googlesource.com/chromium/src/+/main/docs/security/apparmor-userns-restrictions.md)). The container shares the host's kernel, so the rule applies inside it too. systemd-nspawn's own filter doesn't block them ([nspawn-seccomp.c](https://github.com/systemd/systemd/blob/v257/src/nspawn/nspawn-seccomp.c)). Raspberry Pi OS has no such rule, so the friend's Raspberry Pi isn't affected.

- [x] **Must fix 31: let Chromium's sandbox work on GitHub's computer.** `.github/workflows/install.yml`. Before the suite runs, print `/proc/sys/kernel/apparmor_restrict_unprivileged_userns`, then set it to 0 with `sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0`. This is the first option of Chromium's documentation. It changes only GitHub's temporary computer, never the image or the Raspberry Pi. If the file doesn't exist, go on without changing anything. A test checks that the workflow does it before the suite. Never add `--no-sandbox` to `onesheet-kiosk` or to the test: it would turn off the browser's protection.

- [x] **Must fix 32: prove the change of must fix 31 inside the container.** `tests/install/`. Added to the review while must fix 31 was being done. Other projects make the same change on GitHub's computers for the same error, for example [this one](https://github.com/dougwithseismic/npm-definitely-not-a-robot/pull/11) and [this one](https://github.com/snjro/Digu/pull/272), but none of them ran Chromium inside a container. After `pi`'s session starts, run `unshare --user --map-root-user true` as `pi` inside the container. If it fails, stop with "User namespaces are blocked inside the container" and its error, before any phase. A test checks that the run does it.

### Sixth runs on GitHub

*Read on 2026-12-20, pull request 10, at `b056242`.* Must fixes 31 and 32 work: the runner had the restriction (`1`), the workflow set it to `0`, and Chromium starts. The first install, the restart and the setup from the phone pass. The two pictures are right: "Set up your display" with its code, then the screen turned to the right. The run fails at the power cut.

- [x] **Must fix 33: the power cut doesn't stop the container.** `tests/install/image_system.py`, `Machine.kill_hard`. It kills only the `systemd-nspawn` process. The system inside keeps running: the next start fails with `Failed to register machine: Machine 'onesheet-test' already exists` (saved `nspawn.log`), and the old system answers instead, still holding last boot's `onesheet-labwc.service`. systemd's manual says `machinectl terminate` "kills all processes of the virtual machine or container" without a clean shutdown ([machinectl](https://github.com/systemd/systemd/blob/v257/man/machinectl.xml)), which is a power cut. Use `machinectl terminate onesheet-test`, then wait up to 60 seconds until `machinectl show onesheet-test` fails and the `systemd-nspawn` process has ended. Do the same wait at the end of `stop`. In `start`, fail with a clear sentence if the machine is still registered, and fail if `systemd-nspawn` ends during the start, printing `nspawn.log`. Tests check each.

- [x] **Must fix 34: the turned poster picture shows no poster.** `tests/install/arm_scenarios.py`, before `02-poster-turned.png`. The made-up poster is purple with "PAPER FOXES" in gold (`fake_origin.py`), but the picture shows OneSheet's red curtain with the title, which it shows when there is no poster. `onesheet.log` shows the poster chosen (`url='/posters/poster.svg'`) but no request to `image.tmdb.org` before the picture. Find out why from the logs, and say it in the Report, with the evidence. Don't guess. If it's in the test, fix the test. If it's in OneSheet, stop and write it in the Report, since that would be a bug of the app. Then, before the picture, wait up to 30 seconds until `GET /posters/poster.svg` on the Raspberry Pi answers 200. If it doesn't, fail with "The poster was not downloaded" and the end of `onesheet.log`.

The same failure also saved an empty journal again ("No journal files were found"): the container was no longer running when the report was made. Must fix 33 should fix this too: check it in the next run.

### Seventh runs on GitHub

*Read on 2026-12-21, pull request 10, at `78a7266`.* Must fixes 33 and 34 work: the power cut now stops the container, and the poster arrives. The first install, the restart, the setup from the phone, the killed browser and the power cut pass. The three pictures are right: "Set up your display", the purple "PAPER FOXES" poster turned to the right, and the screen back after the power cut, turned and with no question from the browser. The after-power-cut phase then fails when it runs the same command again: the installer answers "Not enough space on the card. Free at least 1 GB, then try again." (`site/install.sh`, `MIN_FREE_KB`). The run doesn't log the free space, so what filled the card isn't known.

- [x] **Must fix 35: the test's card runs out of space.** `tests/install/`. The card gets 2 GB more (`IMAGE_EXTRA_BYTES`), and the image already uses 4.1 of its 4.9 GB. GitHub gives this computer [14 GB](https://docs.github.com/en/actions/reference/runners/github-hosted-runners), which also holds the image and its download, so don't make the card larger before measuring.
  - Print `df -h /` inside the container and `df -h` of the runner's work folder at each step, and `du -sh` of `/opt/onesheet-test`, `/home/pi/.cache` and `/home/pi/.local/share/onesheet` after the build and after each phase.
  - After the release archives are built, remove what a real Raspberry Pi never has: `/opt/onesheet-test/repos` and the build cache of `uv` and pip. Keep `/opt/onesheet-test/releases`.
  - If the card still has less than 1.5 GB free before a phase, stop with "The test card is too small" and the numbers above. Then write the numbers in the Report and stop: the card's size is decided with them.
  - Don't change the 1 GB limit of the installer or the updater.

### Eighth runs on GitHub

*Read on 2026-12-21, pull request 10, at `aa92add`.* Must fix 35's numbers settle the card question. The runner's disk has **100 GB free** (`/dev/root 145G`), not 14 GB: the reviewer's reading of GitHub's table was wrong. The test card has only **1.2 GB free before anything is installed** (`/dev/loop0p2 6.8G 5.2G 1.2G`), and the build only adds 30 MB, so the cleanup can't help. This run then failed earlier, for a new reason: the made-up GitHub couldn't start, with `OSError: [Errno 98] Address already in use` on port 443 (journal, `fake_origin.py` line 241). The container shares the runner's network, since it is started without `--private-network` ([systemd-nspawn](https://github.com/systemd/systemd/blob/v257/man/systemd-nspawn.xml)), so something on the runner held port 443. The run doesn't say what.

- [x] **Must fix 36: a bigger card, and a clear answer when port 443 is taken.** `tests/install/`.
  - Set `IMAGE_EXTRA_BYTES` to 8 GB. With must fix 35's check, the run stops early if it is ever too small again.
  - Before starting the made-up GitHub, print `ss -ltnp 'sport = :443'` inside the container. If the port is taken, stop with "Port 443 is already in use on the runner" and that output, instead of waiting 30 seconds for nothing. Don't kill or change what holds it: first we need to know what it is.
  - If `onesheet-origin.service` stops, print `journalctl -u onesheet-origin --no-pager` at once.

### Ninth runs on GitHub

*Read on 2026-12-21, pull request 10, at `3bbc6e0`.* Must fix 36 works: the card has 6.0 GB free (`/dev/loop0p2 13G 6.1G 6.0G`), port 443 was free this time (`ss` shows no listener), and the made-up GitHub started. Run 8's holder of port 443 can't be known now: if it comes back, the run will name it. The install phase then failed with `bash: /opt/onesheet-test/repos/current/site/install.sh: No such file or directory`. The reviewer's must fix 35 asked to delete `/opt/onesheet-test/repos` after the build, without checking that the phases still read `install.sh` from it (`arm_scenarios.py`, lines 141 and 268). Must fix 35's numbers also show the whole of `/opt/onesheet-test` is 30 MB, so deleting it saves nothing.

- [x] **Must fix 37: keep the folder the phases read.** `tests/install/disk_usage.py`. Remove `/opt/onesheet-test/repos` from `CLEANUP_PATHS`. Keep removing the caches of `uv` and pip. Add a test that no path in `CLEANUP_PATHS` appears in `arm_scenarios.py`, or in what `run.py` runs after the build.

### Tenth runs on GitHub

*Read on 2026-12-21, pull request 10, at `27ceb5d`.* Must fix 37 works. The first install, the restart, the setup from the phone, the killed browser and the power cut pass, and the three pictures are right again. The run then found a **bug in OneSheet**: run again, the installer must answer "Already up to date", but it answered "OneSheet is ready. Restart the Raspberry Pi to start the show."

- [x] **Must fix 38: the installer can't tell that linger is already on.** `packaging/setup.sh`, `enable_linger`. It runs `loginctl show-linger`, which doesn't exist: `loginctl`'s commands are listed in [its manual](https://github.com/systemd/systemd/blob/v257/man/loginctl.xml), and there is none of that name. The error is hidden by `2>/dev/null || true`, so the answer is always empty, and the installer turns linger on and reports a change on every run. Two consequences: "Already up to date" is never shown, and someone who had linger on before installing gets `linger-enabled` written, so the uninstall turns off a setting that wasn't ours. The ordinary tests missed it because the made-up `loginctl` (`tests/fake_pi_wrappers.py`) accepts `show-linger`.
  - Use `loginctl show-user "$USER_NAME" --property=Linger --value`, which prints `yes` or `no` ([manual](https://github.com/systemd/systemd/blob/v257/man/loginctl.xml): `show-user`, `--property=`, `--value`). Treat anything else as `no`.
  - Make the made-up `loginctl` behave like the real one: answer `show-user USER --property=Linger --value`, and fail with an error for any command the real one doesn't have, `show-linger` included.
  - Tests: a second install says "Already up to date" and runs no `enable-linger`; with linger already on before the first install, no `linger-enabled` is written, and the uninstall leaves linger on.
  - Search `packaging/` and `site/` for any other command that the made-up Raspberry Pi accepts but the real one doesn't, and say what you found in the Report.

### Eleventh runs on GitHub

*Read on 2026-12-21, pull request 10, at `c8e1121`.* Must fix 38 works, and **the whole ARM suite passed** (373 seconds): the first install, the restart, the setup from the phone, the killed browser, the power cut, the same command again ("Already up to date"), a good update to 1.1.0, a bad update to 1.2.0 that went back, and the uninstall. The five pictures are right. The job still failed, after the suite, in the clean-up of `setup-uv`: `Cache path /home/runner/work/_temp/setup-uv-cache does not exist on disk`. Its `enable-cache` is `auto` by default, which turns the cache on for GitHub-hosted runners ([setup-uv's README at v10.4.2](https://github.com/astral-sh/setup-uv/blob/36300bab3f61b84e19f32b6bd26b7897f3c7e951/README.md)), but this workflow never fills it.

- [x] **Must fix 39: the install workflow fails after a passing suite.** `.github/workflows/install.yml`, the `setup-uv` step. Add `enable-cache: false`. A test checks it. Leave `check.yml` as it is: it runs `uv sync`, which fills the cache.

  Fixed by the reviewer at the owner's request: `enable-cache: false` in `install.yml`, with `test_setup_uv_saves_no_cache_in_the_install_workflow`, which fails without it.

### Final result

*Checked on 2026-12-21, pull request 10, at `b92a550`.*

**Verdict: accepted. Epic 07 is done.** Every check, the site build and the ARM suite pass on GitHub. On the official Raspberry Pi OS image, the suite installs, restarts, sets up from the phone, survives a killed browser and a power cut, answers "Already up to date" the second time, updates to 1.1.0, goes back from a broken 1.2.0, and uninstalls. The five pictures were looked at and are right. The runs found one bug in OneSheet itself (must fix 38, linger), now fixed and tested.

**Not proven by these runs:** Raspberry Pi OS's automatic login and first-start setup (they need text consoles that a container doesn't have), the real graphics chip, the HDMI screen, the Wi-Fi and real players. The first install on a real Raspberry Pi shows those. Publishing a release and the guide on GitHub Pages happen after the merge.

### Security audit after version 1.0.0

Its findings, including the one about the Updates page of task 6, are answered in [epic 08](08-security.md).
