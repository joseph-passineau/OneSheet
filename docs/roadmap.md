# Roadmap

Each milestone ends with something the friend can run or see.

## Milestone 1: probe

[Epic 01](epics/01-probe.md)

A small tool that runs on the Pi, finds Cast players and records what they report. No display.

The friend plays something in each app they use, from the phone and with the remote, then sends the file by hand.

**Done when** [G1](gaps.md#g1-what-do-the-players-report) is answered for their players and apps, and sanitized recordings can be replayed as test data.

## Milestone 2: now playing

[Epic 02](epics/02-now-playing-engine.md), then [epic 03](epics/03-screens.md)

Title sources, TMDB matching and the display with the modern theme, developed against replayed recordings. Includes a basic companion with title search and manual pick, and the [simulator](adr/0008-simulation.md).

**Done when** a replayed recording and a manual pick both show the right poster, uncertain matches show none, and the display and companion match the [mockups](mockup/README.md).

## Milestone 3: idle posters

[Epic 04](epics/04-idle-posters.md): history, Coming Soon, Just Released, the question under them when the playing title is unknown, and the rating limit, with their settings pages.

[Epic 05](epics/05-burn-in-and-posters.md): burn-in protection, the other posters of a playing title, and posters kept for when the internet is down, with their settings pages.

**Done when** no idle poster exceeds the limit, history survives a reboot, and a removed title stays removed unless it is played again.

## Milestone 4: install

[Epic 06](epics/06-setup.md): first setup from the phone, screen rotation, start without a key or a network, players, PIN and diagnostics. Built and tested on a PC.

Epic 07, written after it: installer, start on boot, full screen, updates, turning the screen off when dark, and the user guide on GitHub Pages. The installer is tested in an ARM container first, then on the Pi.

**Done when** the friend goes from a fresh Raspberry Pi OS to a working display without help, through the setup screens in the [mockups](mockup/README.md).

## Later

- Classic marquee theme
- Sharing a title from another app to the companion, as a [PWA](adr/0009-web-stack.md#possible-later-step-pwa) or an Android app
- More title sources: Android TV over ADB, Plex, Jellyfin
