# 0007: one-command install, setup from a phone

**Status:** Accepted, 2026-12-18

## Context

The friend installs the app alone, and a wall-mounted Pi usually has no keyboard or mouse.

## Decision

1. Raspberry Pi Imager writes Raspberry Pi OS with desktop, with Wi-Fi and SSH already set.
2. One command, run on the Pi, downloads the installer from a GitHub release and installs the app.
3. After a reboot, the display shows a welcome screen with a QR code.
4. The phone opens the companion, which asks which way to turn the image, then for the TMDB key, language, rating limit and players to follow.

Running the same command again updates the app and keeps settings and history.

## Alternatives

- **Setup screens on the Pi:** would need a keyboard and mouse, and a second interface to build.
- **Ready-made SD card image:** the simplest for the user, but heavy to build and keep updated. Could come later.

## Consequences

- The Pi's screen shows status and the QR code, never forms.
- Piping a download into a shell requires trusting the repository, so the script stays short and readable.
- If the Pi has no network, the welcome screen must say so, since the phone can't reach it.
