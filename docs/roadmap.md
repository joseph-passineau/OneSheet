# Roadmap

Each milestone ends with something the friend can run or see.

| Milestone | Status on 2026-12-20 |
|---|---|
| [1: probe](#milestone-1-probe) | Built. Not yet tried with the friend's players, and nothing waits for it. |
| [2: now playing](#milestone-2-now-playing) | Done |
| [3: idle posters](#milestone-3-idle-posters) | Done |
| [4: install](#milestone-4-install) | Code done: installer, full screen, updates, ARM tests and user guide. Version 1.0.0 is ready to publish and try. |
| [5: security](#milestone-5-security) | Code done: pairing code before setup, updates behind the PIN, private folder and port 8080. Version 1.1.0 is ready to publish and try. |

## Milestone 1: probe

[Epic 01](epics/01-probe.md)

A small tool that runs on the Pi, finds Cast players and records what they report. No display.

The friend plays something in each app they use, from the phone and with the remote, then sends the file by hand.

**Done when** [G1](gaps.md#g1-what-do-the-players-report) is answered for their players and apps, and sanitized recordings can be replayed as test data.

Since 2026-12-19, nothing waits for this: a title that isn't detected can always be picked in the companion.

## Milestone 2: now playing

[Epic 02](epics/02-now-playing-engine.md), then [epic 03](epics/03-screens.md)

Title sources, TMDB matching and the display with the modern theme, developed against replayed recordings. Includes a basic companion with title search and manual pick, and the [simulator](adr/0008-simulation.md).

**Done when** a replayed recording and a manual pick both show the right poster, uncertain matches show none, and the display and companion match the [mockups](mockup/README.md).

## Milestone 3: idle posters

[Epic 04](epics/04-idle-posters.md): history, Coming Soon, Just Released, the question under them when the playing title is unknown, and the rating limit, with their settings pages.

[Epic 05](epics/05-burn-in-and-posters.md): burn-in protection, the other posters of a playing title, and posters kept for when the internet is down, with their settings pages.

**Done when** no idle poster exceeds the limit, history survives a reboot, and a removed title stays removed unless it is played again.

## Milestone 4: install

[Epic 06](epics/06-setup.md): first setup from the phone, screen rotation, start without a key or a network, players, PIN and diagnostics. Done.

[Epic 07](epics/07-install-and-guide.md): one command to install, start on boot, full screen, updates from the companion, and the user guide on GitHub Pages. Done: the ARM tests pass on GitHub, and the real Raspberry Pi try comes with the first install.

**Done when** someone follows the guide alone, from an empty card to a working display, and version 1.0.0 is published.

## Milestone 5: security

[Epic 08](epics/08-security.md): a number on the display before the first setup, updates behind the PIN, a private data folder, and port 8080, which needs no system setting.

**Done when** a phone that can't see the display can't set it up, and version 1.1.0 is ready to publish.

## Later

- Turning the screen itself off instead of showing black
- A ready-made SD card image
- Automatic updates
- Classic marquee theme
- Sharing a title from another app to the companion, as a [PWA](adr/0009-web-stack.md#possible-later-step-pwa) or an Android app
- More title sources: Android TV over ADB, Plex, Jellyfin
