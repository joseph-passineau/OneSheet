# Engineering rules

Code here is written by one model and reviewed by another, then read by a person. Optimize for that reader.

## Workflow

1. Work comes as an [epic](epics/README.md): ordered tasks, each with a goal and "done when".
2. Do one task at a time, in order. Write the test with the code.
3. Run `uv run python -m tools.check`. It must pass before each commit, with one commit per task.
4. A reviewer checks the whole epic once, against this page. The author never approves their own work.

### Shell scripts

The shell scripts in `site/` and `packaging/` are checked by `shellcheck`, as part of `tools.check`. It runs when `shellcheck` is installed on the computer, and always on GitHub, where `check.yml` installs it. When it is missing, `tools.check` says so clearly and skips that one check. Never silence a rule.

### Releases and the ARM tests

- The version is written once, in `pyproject.toml`. Trial versions are written `1.0.0-rc1` in tags and `CHANGELOG.md`; Python metadata and wheel names normalize it to `1.0.0rc1`, and every comparison uses `onesheet.version.normalize_version`. The release workflow checks the tag, runs every check and the ARM tests, and builds the archive on a Debian 13 ARM container. `python -m tools.build_release --tag v1.0.0` builds it by hand on a Debian 13 ARM machine: a `tar.gz` with wheels, `requirements.txt`, packaging files and `VERSION`, plus `release.json`.
- `python -m tools.release_notes --tag v1.0.0 --changelog CHANGELOG.md --notes-file notes.txt` checks the tag and reads its section from `CHANGELOG.md`.
- The ARM suite in `tests/install/` boots the official Raspberry Pi OS image in `systemd-nspawn` on GitHub's 64-bit ARM runner, with a virtual `labwc` screen (`WLR_BACKENDS=headless`) and `grim` pictures, a made-up GitHub and TMDB served over HTTPS, and runs every install, update and uninstall case. The image version and SHA-256 live only in `tests/install/image.env`.
- The owner's steps are in [releasing](releasing.md).

### The user guide

The guide is Markdown in `site/`, made by GitHub's `jekyll-build-pages` action and published on GitHub Pages at `https://joseph-passineau.github.io/OneSheet/`. `site/install.sh` is served from the same site. Pictures come from the mockup and simulator, with made-up titles only; the live demo is `docs/mockup/` copied into the site when it is built. `tools/check_pages.py` checks the guide's links, page titles, picture descriptions, pictures and the install command. A pull request builds the site without publishing it; a push to `main` publishes it.

## Python

OneSheet supports Python 3.13 only, as recorded in [ADR 0014](adr/0014-install-layout.md). `pyproject.toml` requires Python 3.13 or newer, and the checks run on Python 3.13. The tests run once, as part of `uv run python -m tools.check`; there is no second test run on another version. The supported Raspberry Pi OS is based on Debian 13 and comes with Python 3.13.

## Trying TMDB matching

Set `ONESHEET_TMDB_TOKEN` to your TMDB API Read Access Token for one terminal session only. Never put the token in a file of the project.

In PowerShell:

```powershell
$env:ONESHEET_TMDB_TOKEN = "..."
```

In macOS, Linux or Git Bash:

```sh
export ONESHEET_TMDB_TOKEN="..."
```

Then run:

```sh
uv run python -m onesheet.match_command "Title" [--kind movie|tv] [--year YEAR] [--minutes MINUTES]
```

Close the terminal, or clear the variable, when you are done.

## Running the simulator

From the project folder:

```sh
uv run python -m onesheet.simulator
```

Open `http://127.0.0.1:8080/simulator` for the scenario buttons, then the
display or the companion. It starts with made-up history and lists, and its
database is in memory, so it never touches the real one. Without `--setup`,
setup is already done. With `--setup` it starts as a first start: no key, no
player choice, and three made-up players, one of them a speaker. Any key made
of `made-up` followed by a word is accepted, so nobody types a real one. The
simulator keeps keys in memory and never reads or writes
`.onesheet/tmdb-token`. With `--lan` it also listens on the home network so a
phone can open the companion. `--empty` starts with no history or lists.
`--fast` shortens the first minute to 5 seconds, the history timings to 10 and
30 seconds, and makes the minutes for poster turns, dark screen and light up
seconds instead; the scenario page says so. The scenario page also has "Network
lost" and "Network back" buttons that make the service lose and regain its
network address. With `--real-titles` it uses TMDB, and needs
`ONESHEET_TMDB_TOKEN` set for that terminal; the lists come from TMDB, still
with the database in memory, and the downloaded posters use a temporary folder
deleted at the end. With `--offline` every request to TMDB and its poster
images fails; without `--real-titles` the made-up posters still show. Made-up
posters come from the simulator's own files and count as stored. With
`--recording FILE` it replays a probe recording instead, moved to today with
pauses of at most 5 seconds.

The live command opens `.onesheet/onesheet.db` in the user's home folder, keeps
history and settings there, keeps the display's posters in `.onesheet/posters`,
and logs each saved play, each fetched list and each change of settings in
`.onesheet/logs/`. On first start the companion asks for the TMDB key and
stores it in `.onesheet/tmdb-token`; `ONESHEET_TMDB_TOKEN` still wins when it is
set for development.

## Code

| Do | Don't |
|---|---|
| Use the [glossary](glossary.md) words for names | Invent a second word for the same thing |
| Give each function one job, with a name that says it | Write a comment to explain a confusing name; rename it |
| Comment on why, when the code can't show it | Comment on what the next line does |
| Search for an existing function before writing one | Copy code and adjust it |
| Extract shared code when the same rule appears twice | Merge code that only looks alike but changes for different reasons |
| Pass dependencies in as arguments | Use global mutable state |
| Catch specific exceptions, then log or handle them | Catch everything, or hide a failure |
| Put fixed values in named constants | Repeat a number or label in several places |
| Build only what the task asks for | Add options or layers for later |

## Structure

- `src/onesheet/`: the application
- `tests/`: tests, with sanitized data in `tests/fixtures/`
- `tools/`: development checks, never imported by the application
- `package.json`, `biome.json`: checks for the JavaScript and CSS. The application never needs Node.js.
- `docs/mockup/`: the visual reference, never imported by the application

Keep decisions (matching, rating limit, what to show) in plain functions with no network, disk or clock access. Code that talks to players, TMDB, the database or the browser stays at the edges and calls them. That makes the rules testable without hardware.

## Tests

- Test behaviour, not how it is implemented.
- Every bug fix starts with a test that fails.
- Tests never use the real network or a real player.
- Never weaken, skip or delete a test to make it pass.

## Privacy

The repository is public.

- The installed app writes its settings, history, cache and logs outside the source folder.
- Never commit logs, databases, keys or raw recordings.
- Sanitize a recording before it becomes a fixture: replace device names, identifiers, addresses, account details and the titles watched. Use addresses from `192.0.2.0/24` and identifiers starting with `00000000-`.
- `tools/check_private.py` catches known file types and patterns. It can't recognize a device name or a viewing habit, so the reviewer reads every fixture.

## Needs the owner's agreement

- A new runtime dependency
- A change to an accepted decision, or to behaviour in the [brief](brief.md)
- Turning off or loosening a check, including `noqa`, `type: ignore`, `biome-ignore` and the limits in `pyproject.toml` and `biome.json`
- Anything that sends data out of the home, other than requests to TMDB
