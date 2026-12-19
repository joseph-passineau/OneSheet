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

- [ ] Epic 06 is reviewed and merged.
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

Run every check, then the tests with Python 3.11 and 3.13. Fill in the Report, commit it and stop. Don't push or merge.

Then, the owner:

1. Once, on GitHub: Settings, Pages, Source, "GitHub Actions". Two-step verification is already on.
2. Pushes the branch. The ARM runs of task 7 must be green, and their pictures must look right.
3. Merges. The guide is online.
4. Publishes `v1.0.0`.
5. Sends the address of the guide to the friend, who installs it as anyone would. No trial evening is needed. It is the first install on a real Raspberry Pi, so ask for a photo and for anything unclear in the guide. A problem is fixed in 1.0.1, installed with the button.

## Report

*Filled in by the coder.*

- **Tasks done:**
- **Differences from the plan, and why:**
- **Not tested, or not certain:**
- **Questions for the owner:**

## Review

*Filled in by the reviewer.*
