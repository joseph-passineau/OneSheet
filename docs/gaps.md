# Gaps

What we don't know yet, and what could go wrong. When one is answered, record the evidence and move it to Answered.

## Open

### G1: what do the players report?

We don't know which players and apps the friend uses, or whether those apps report a title.

- Home Assistant users report that [Netflix gives only its own name](https://community.home-assistant.io/t/chromecast-with-google-tv-netflix-state-unknown/243718), while [Disney+ and HBO Max give the title](https://community.home-assistant.io/t/is-there-a-media-player-that-reports-the-currently-playing-media-title-and-app/169342). These are old user reports, not tests.
- Netflix has reportedly [stopped phone casting to many Google TV devices](https://androidauthority.com/netflix-casting-chromecast-google-tv-streamer-3620784/). Seen in search results only; the article could not be opened.
- Apps opened with the remote may report less than apps cast from a phone.

**No longer blocking.** The owner decided on 2026-12-19 that picking a title in the companion is enough when a player gives none. What players report still decides how much is detected alone, and which other sources come next.

### G2: stale titles

[PyChromecast issue 1018](https://github.com/home-assistant-libs/pychromecast/issues/1018), still open on 2026-12-18, says metadata fields are never cleared, so an old title can persist. Confirmed in version 14.1.1 with made-up messages: its status keeps the previous title when new media arrives without a `metadata` field, when a new session arrives without `media`, and when the status list is empty. Still unknown: how often real apps do this. The probe must record raw messages, not only the library's parsed status.

### G3: wrong matches

Remakes, dubbed titles and localized names can match the wrong film. The first rule is in [epic 02](epics/02-now-playing-engine.md#task-3-matching): exact names only, with the year and duration to settle remakes. It still has to be tested on real reported titles. It may reject too many, such as TV shows that share a name.

### G4: rating levels

- TMDB has [one list for Canada](https://developer.themoviedb.org/reference/certification-movie-list), without Quebec's ratings (read 2026-12-18). We don't know whether Quebec's appear on some titles anyway. If they do, those titles are hidden when a limit is set.
- The mapping to our levels is in [0010](adr/0010-rating-levels.md).
- Upcoming titles often have no certification yet. Since unrated titles are hidden, a strict limit could leave Coming Soon nearly empty.
- **Epic 04:** the simulator's `--real-titles` fills Coming Soon and Just Released from TMDB. The owner tried the rating limits with it on 2026-12-18 and it seemed to work well. The films weren't counted, so how many remain under each limit is still unknown.

### G5: kiosk setup on current Raspberry Pi OS

Full-screen start and turning the screen off are not confirmed on the current release. The friend's Pi model, OS version and screen resolution are also unknown.

Read on 2026-12-19:

- The current release is based on [Debian 13, 64-bit, for a Raspberry Pi 3 or later](https://www.raspberrypi.com/software/operating-systems/). Its [Python is 3.13](https://packages.debian.org/trixie/python3).
- The [official tutorial](https://www.raspberrypi.com/tutorials/how-to-use-a-raspberry-pi-in-kiosk-mode/) starts `chromium --kiosk` from `~/.config/labwc/autostart`. It asks for 1 GB of memory, and says nothing about the cursor or the screen blanking.
- [`raspi-config`](https://github.com/RPi-Distro/raspi-config) turns the screen blanking off with `nonint do_blanking 1`, by removing a line from the same `autostart` file.
- [`wlr-randr`](https://manpages.debian.org/trixie/wlr-randr/wlr-randr.1.en.html) can turn an output on and off. Whether a given screen then sleeps or shows "No signal" has to be tried.

Rotation and the cursor no longer depend on the system ([0013](adr/0013-rotation-in-the-page.md)).

### G6: local network security

The companion uses plain HTTP, so the TMDB key crosses the home network unencrypted during setup. With the PIN off, anyone on the network can change the rating limit. During setup, only someone who sees the display can configure it: the companion asks for the pairing code shown only on the Raspberry Pi's own screen. The rest stays open.

### G7: changing address

The QR code contains the Pi's network address, which the router may change. A bookmark on a phone would then stop working until the code is scanned again. A fixed name such as `onesheet.local` may not work on every phone.

## Answered

| Question | Answer | Evidence |
|---|---|---|
| May TMDB data be kept forever? | No, 6 months at most | [TMDB API terms](https://www.themoviedb.org/api-terms-of-use), read 2026-12-18 |
| Does TMDB require attribution? | Yes: its logo and a set notice, both in the application | Same |
| Is PyChromecast maintained? | Version 14.1.1 is current and needs Python 3.11 or later | [PyPI](https://pypi.org/project/PyChromecast/), read 2026-12-18 |
| Which license? | MIT | Owner's decision, 2026-12-18 |
