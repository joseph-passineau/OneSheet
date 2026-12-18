# Epic 01: probe

**Branch:** `epic/01-probe`

## Goal

A command that records everything Cast players report, so we learn which apps give a title ([G1](../gaps.md#g1-what-do-the-players-report)) and whether titles go stale ([G2](../gaps.md#g2-stale-titles)). The friend runs it, plays things, and sends back one file.

**Not in this epic:** the display, TMDB, title matching, the companion, start on boot, or anything that controls a player. The probe only listens.

## Order

Do the tasks in this order. Each builds on the ones before it.

| # | Task | Needs |
|---|---|---|
| 1 | [Recording format](#task-1-recording-format) | nothing |
| 2 | [Summary](#task-2-summary) | 1 |
| 3 | [Sanitizer](#task-3-sanitizer) | 1 |
| 4 | [Player listener](#task-4-player-listener) | 1 |
| 5 | [Player discovery](#task-5-player-discovery) | 4 |
| 6 | [Command](#task-6-command) | 2, 3, 5 |
| 7 | [Instructions for the friend](#task-7-instructions-for-the-friend) | 6 |

## Decisions for every task

**Files.** Code goes in `src/onesheet/probe/`, tests in `tests/probe/`. Put an `__init__.py` with a one-line docstring in both folders.

**Dependencies.** `PyChromecast` and `zeroconf` are already in `pyproject.toml`. Add no others.

**Recording file.** One JSON object per line (JSON Lines), UTF-8. Every entry has the same four fields:

```json
{"time": "2026-12-20T20:15:03.120000+00:00", "kind": "message", "player": "00000000-0000-0000-0000-000000000001", "data": {}}
```

- `time`: when it was recorded, in UTC, ISO 8601.
- `player`: the player's identifier, or `null` when the entry isn't about one player.
- `kind` and `data`:

| `kind` | `data` |
|---|---|
| `start` | `{"version": "...", "python": "...", "system": "..."}` |
| `player` | `{"name": "...", "model": "...", "manufacturer": "...", "cast_type": "..."}` |
| `connection` | `{"status": "..."}` |
| `message` | `{"namespace": "...", "payload": {...}}`, with the payload exactly as received |
| `note` | `{"text": "..."}`, typed by the person |
| `error` | `{"text": "..."}` |

**Message payloads.** These shapes come from Google's Cast protocol. Any field can be missing, so never assume one is there.

- Receiver status, namespace `urn:x-cast:com.google.cast.receiver`: `payload["type"]` is `RECEIVER_STATUS`. The running app is in `payload["status"]["applications"]`, a list that is absent or empty when nothing runs. Useful fields: `displayName`, `appId`, `isIdleScreen`.
- Media status, namespace `urn:x-cast:com.google.cast.media`: `payload["type"]` is `MEDIA_STATUS`. `payload["status"]` is a list, possibly empty. Useful fields of an item: `playerState`, `currentTime`, and `media`, which holds `duration` and `metadata` (`title`, `subtitle`, `seriesTitle`, `season`, `episode`). `media` is often left out when it hasn't changed. While a title loads, it can be in `extendedStatus` instead: use `item["extendedStatus"]["media"]` when the item has no `media` of its own.

**Test data.** Invent it. Use made-up titles from `docs/mockup/scenarios.js`, addresses from `192.0.2.0/24` and identifiers starting with `00000000-`. Tests never open a network connection.

## Task 1: recording format

**Goal:** write and read recordings.

**File:** `src/onesheet/probe/recording.py`

- `Entry`: a frozen dataclass with `time` (an aware `datetime`), `kind`, `player` and `data`. `kind` is a `StrEnum` with the six values above.
- `RecordingWriter`: opens a file and appends entries. It writes each entry to disk immediately, so a crash or power cut loses at most the last line. Player messages arrive on several threads, so writing is protected by a lock.
- `read_recording(path)`: returns the entries in order. It skips a damaged last line, which is what a power cut leaves behind. A damaged line anywhere else raises an error that gives the line number.

**Done when** tests cover: writing then reading gives equal entries, including accents and `null` players; entries are on disk before the writer is closed; many threads writing at once produce only whole lines; both damaged-line cases.

## Task 2: summary

**Goal:** show at a glance which apps gave a title.

**File:** `src/onesheet/probe/summary.py`. Plain functions, no input or output.

`summarize(entries)` returns one row for each combination of note, player and app, in order of first appearance. A row belongs to the latest note before it, or to "(no note)".

| Column | Content |
|---|---|
| Note | the note's text |
| Player | the name from the `player` entry, or the identifier if unknown |
| App | `displayName` of the running app |
| Title | last `title` reported, or "none" |
| Series | last `seriesTitle`, with season and episode when given |
| Duration | "yes" or "no": was one ever reported |
| Titles seen | how many different titles were reported |

- The app comes from the latest receiver status of that player. Skip apps where `isIdleScreen` is true.
- An app that ran without ever sending a media status still gets a row, with "none". That is the result we most need to see.
- A media status without `media` changes nothing.

`format_summary(rows)` returns a plain text table with aligned columns.

**Done when** tests cover: an app with a title, an app without one, a series, two players at once, an app that changes title, a media status without `media`, a title found in `extendedStatus`, and an empty recording.

## Task 3: sanitizer

**Goal:** turn a real recording into test data that is safe to publish.

**File:** `src/onesheet/probe/sanitizer.py`. Plain functions, no input or output.

`sanitize(entries)` returns new entries. It works from a list of what is **allowed**, so an unexpected field is hidden by default.

- **Allowed inside a message payload, kept as they are:** values whose key is one of `type`, `requestId`, `playerState`, `idleReason`, `currentTime`, `duration`, `playbackRate`, `streamType`, `contentType`, `metadataType`, `season`, `episode`, `mediaSessionId`, `supportedMediaCommands`, `appId`, `displayName`, `isIdleScreen`, `isActiveInput`, `isStandBy`. This applies to simple values only: an allowed key never protects what is nested under it.
- **Removed completely:** every `customData` field, because even its keys can be private.
- **Everything else:** text becomes `text-1`, `text-2` and so on, numbers become `0`, and true, false and null are kept. The same text always gets the same replacement, so a title that goes stale is still visible.
- **Namespace** of a message: kept if it starts with `urn:x-cast:com.google.cast.`, otherwise replaced like other text.
- **Players:** identifiers become `00000000-0000-0000-0000-000000000001`, then `…002`, and so on. The name is replaced like other text; model, manufacturer and cast type are kept.
- **Notes and errors:** the text is replaced like other text.
- **Times:** shifted so the first entry is at 2000-01-01 00:00 UTC. The gaps between entries don't change.

**Done when** tests cover each rule, plus one complete recording in which every private value is a known string, and none of those strings appears anywhere in the sanitized output.

## Task 4: player listener

**Goal:** record the raw messages of one player.

**File:** `src/onesheet/probe/listener.py`

PyChromecast passes each message to every handler registered for its namespace, as the original JSON. Register our own handlers next to the library's, and record what they get. Don't read `media_controller.status`: it keeps the previous title when new media has no metadata, and after playback ends (see [G2](../gaps.md#g2-stale-titles)).

- `RawMessageHandler`: a subclass of `pychromecast.controllers.BaseController` for one namespace. Its `receive_message(self, message, data)` records an entry of kind `message` and returns `False`, so the library carries on as usual.
- `listen_to_player(chromecast, record)`: records the `player` entry, registers one handler for each of the two namespaces above, and registers a connection listener that records `connection` entries. `record` is a function that takes an `Entry`.
- The library swallows exceptions raised in a handler, so a recording failure could go unnoticed. Catch `OSError` around `record` and report it through `logging`.

**Done when** tests with fake objects show that: a message is recorded unchanged, the handler returns `False`, both namespaces are registered, a connection change is recorded, and a failed write is logged.

## Task 5: player discovery

**Goal:** find players and listen to each one, including those that appear later.

**File:** `src/onesheet/probe/discovery.py`

- Use `pychromecast.discovery.CastBrowser` with a subclass of `AbstractCastListener` and a `zeroconf.Zeroconf` instance. Connect with `pychromecast.get_chromecast_from_cast_info`.
- `PlayerRecorder` starts and stops everything, as a context manager. It accepts optional addresses, passed to `CastBrowser` as `known_hosts`, for networks where discovery is blocked.
- Listen to each player once, even if it is announced again. Discovery callbacks must return quickly: start the connection without waiting for it.
- A player that fails to connect produces an `error` entry and doesn't affect the others.
- Every 30 seconds, ask each player for a fresh media status with `media_controller.update_status()`, but only when `media_controller.is_active`. Some apps may not announce changes on their own. Put the interval in a named constant.
- Leaving the context manager stops discovery, the repeated requests and every connection, even after an error.

**Done when** tests with fakes cover: a new player, the same player announced twice, a player that fails, an idle player that isn't asked for its status, and a clean stop.

## Task 6: command

**Goal:** `python -m onesheet.probe` ties it together.

**Files:** `src/onesheet/probe/__main__.py`, kept very short, and `src/onesheet/probe/command.py`

`python -m onesheet.probe [--host ADDRESS ...]`

1. Creates `onesheet-probe-<date>-<time>.jsonl` in the folder `onesheet-probe` of the user's home, and writes the `start` entry.
2. Starts listening and prints each player as it is found. If none is found after 15 seconds, it suggests `--host` and keeps looking.
3. Asks the person to type what they are about to do, such as "Netflix from phone". Each line becomes a `note` entry. An empty line is ignored.
4. Stops on `q`, Ctrl+C or end of input. Prints the summary and the full path of the file to send, with a reminder that it contains what they watched and the names of their devices.

`python -m onesheet.probe sanitize INPUT OUTPUT`

Writes a sanitized copy. It refuses to overwrite an existing file.

Print through one small function that writes to a given text stream, rather than calling `print`, which the checks forbid in the application.

**Done when** tests cover a full session with fake players and typed input, each way of stopping, the 15-second message without really waiting, and the sanitize command. Also run `uv run python -m onesheet.probe --help` yourself.

## Task 7: instructions for the friend

**Goal:** someone who has never used Python can run the probe without help.

**File:** `docs/probe.md`, linked from the root `README.md`. Plain language, one step at a time:

1. What it does, what it records, and that nothing is sent automatically.
2. Which computer to use: the Raspberry Pi, or any computer on the same network as the players.
3. Install `uv`, with a link to [its official instructions](https://docs.astral.sh/uv/getting-started/installation/), and `git`.
4. Run the probe:

   ```sh
   uv run --no-project --with git+https://github.com/joseph-passineau/OneSheet python -m onesheet.probe
   ```

5. What to play. For each app they use: start a movie or episode from the phone, wait a minute, pause, resume, then switch to another title without leaving the app. Then do the same with the TV remote. Type a note before each one.
6. Where the file is, and to send it privately, never through GitHub.
7. What to do if no player is found.

**Done when** every command in the page matches what task 6 built.

## Finishing

1. Run every check.
2. Fill in the Report below and commit it.
3. Stop. Don't push or merge.

The epic is complete after review. Milestone 1 is complete later, once real recordings answer G1.

## Report

*Filled in by the coder.*

- **Tasks done:** All 7 tasks, one commit each.
- **Differences from the plan, and why:**
  - Small choices the epic left open: summary series are written `Series S2 E4`; `format_summary([])` returns just the header; notes apply to all players; a row is created when a non-idle app appears in receiver status; player names and manufacturer missing from PyChromecast become empty strings.
  - The sanitizer keeps only the fields named in the plan. Connection `status`, start fields, and player `name` become `text-N`; connection status was not exempted by the plan.
  - Recording filenames use UTC as `onesheet-probe-YYYY-MM-DD-HH-MM-SS.jsonl` in `~/onesheet-probe/`. A connection timeout of 10 seconds (`CONNECT_TIMEOUT_SECONDS`) was chosen; the plan only fixed the 30-second status poll (`UPDATE_INTERVAL_SECONDS`).
  - A failed connection records an `error` entry with the player identifier, and that player is disconnected. `record_safely` in `listener.py` is shared with `discovery.py` so both log recording `OSError`s the same way.
  - `--host` accepts one or more addresses after one option or repeated options. The README status line was updated because it still said there was no code.
- **Not tested, or not certain:**
  - Not tested on a real Pi, real network, real Cast player, or real PyChromecast/Zeroconf instance. All player, browser, and zeroconf tests use fakes; no test opens a network connection.
  - Real PyChromecast message dispatch was not exercised end to end; the handler tests call `receive_message` directly. The installed PyChromecast 14.1.1 source was read to confirm the handler, connection listener, `CastBrowser`, and `get_chromecast_from_cast_info` APIs.
  - Real Ctrl+C in a terminal was not tested; keyboard interruption is covered with a fake input iterator. The 15-second hint was tested by shortening the constant, and `python -m onesheet.probe --help` was run by hand.
  - No real recording has been sanitized yet.
- **Questions for the owner:** None.

## Review

**Changes needed** (2026-12-18). The structure, names and tests are good, no check was weakened, and nothing private is in the code. Run against the real PyChromecast and a fake player, the probe connects, records messages unchanged, asks for status repeatedly and stops cleanly. The problems are in cases the tests don't cover.

Fix every **must fix**, one commit each, starting with a test that fails.

- [x] **Must fix 1: a slow player is lost for the whole session.** `discovery.py`, `_connect`. If a player doesn't answer within 10 seconds, the probe disconnects it, and `_seen` stops it from ever being tried again. PyChromecast keeps retrying by itself if it is left alone: without the disconnect, the same player was recorded as soon as it was ready. When `wait` times out, record the `error` entry but keep the player in `_players` and connected. Give `disconnect` a timeout of 5 seconds in a named constant, because it otherwise waits with no limit.
- [x] **Must fix 2: some characters make a recording unreadable.** `recording.py`, `read_recording`. `splitlines()` also splits on characters such as U+2028 and U+0085, which JSON allows inside text. One title containing one makes the whole file fail. Split on `"\n"` only. Test both characters.
- [x] **Must fix 3: a power cut inside an accented letter makes the whole recording unreadable.** `recording.py`, `read_recording`. The file is decoded all at once, so half a character at the end raises `UnicodeDecodeError`. Read bytes and decode each line inside the existing `try`, so only the damaged last line is lost. Test a file cut in the middle of "é".
- [x] **Must fix 4: entries may not survive a power cut.** `recording.py`, `write`. `flush()` only hands the data to the operating system. Call `os.fsync` after it, as the task promises to lose at most the last line.
- [x] **Must fix 5: a blank title counts as a title.** `summary.py`, `_update_row`. An app that sends `""` shows an empty cell and "1" title seen, instead of "none" and "0". That hides the result this epic exists to find. Treat blank text as missing, for `title` and `seriesTitle`.
- [x] **Must fix 6: an entry that arrives while stopping raises an error.** `recording.py`. `write` after `close` raises `ValueError`, which `record_safely` doesn't catch, so the friend could see a traceback. Make `write` do nothing once closed, with `close` using the same lock. In `_connect`, check `_stopping` before calling `listen_to_player`.
- [x] **Must fix 7: starting without a network shows a traceback.** `command.py`. `Zeroconf()` can raise `OSError`. Print one clear sentence, such as "Could not use the network. Check that this computer is connected, then try again.", and return 1.
- [x] **Must fix 8: the two namespaces are defined twice,** in `listener.py` and `summary.py`. Define them once, in `recording.py`, and import them.
- [x] **Suggestion 1:** in `command.py`, print the file's path before building the summary, so the friend still knows which file to send if the summary fails.
- [x] **Suggestion 2:** `sanitize` shows a traceback when the input file doesn't exist. Print one sentence and return 1.
- [x] **Suggestion 3:** in `summary.py`, `_media_for_item` ignores `extendedStatus` when `media` is present but empty. Treat an empty `media` as missing, as PyChromecast does.

**Not verified:** discovery on a real network, a real Cast player, a Raspberry Pi, and Ctrl+C in a real terminal, especially on Windows.

### Second look

**Changes needed** (2026-12-18). All eleven findings above are fixed, and every case that failed before now passes against the real PyChromecast. Two problems remain.

- [x] **Must fix 9: stopping while a player is being connected raises an error.** `discovery.py`. PyChromecast's `disconnect` raises `RuntimeError: cannot join thread before it is started` when the player was never started. This happens in two places: `_start_listening` disconnects a player it has not started, and `__exit__` can disconnect one that is in `_players` but not started yet. The second ends the probe without a summary and leaves the other players connected. In `_start_listening`, do the `_stopping` check, the addition to `_players` and `player.start()` together under `self._lock` (`start()` only starts a thread, so it doesn't wait). A player that was never started needs no `disconnect`: just return. The same applies when `listen_to_player` fails. Make `FakePlayer.disconnect` raise this `RuntimeError` when `start` was not called, then test stopping before the player is created and stopping just before it starts.
- [x] **Must fix 10: any file error is reported as a network problem.** `command.py`, `_run_probe_session`. `except OSError` covers the whole session, so a full disk while saving a note prints "Could not use the network" and hides the path of the recording. Only a failure to start `PlayerRecorder` may give the network message. If a note can't be saved, print "Could not save the note. Check that the disk is not full." and continue, so the summary and the path still appear. Test a note that raises `OSError`.

### Verdict

**Accept** (2026-12-18). Findings 9 and 10 are fixed. All checks pass, and every case that failed during the review now passes against the real PyChromecast with a fake player.

**Not verified:** discovery on a real network, a real Cast player, a Raspberry Pi, and Ctrl+C in a real terminal. Try the probe at home before sending it to the friend.
