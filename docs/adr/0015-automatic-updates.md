# 0015: automatic updates that undo themselves

**Status:** Accepted, 2026-12-19

## Context

The display hangs on a wall, without a keyboard. Nobody will update it by hand. But a bad update would leave it broken with nobody able to repair it.

## Decision

- **Every night** at a random time between 4 and 5 AM, or after the next start if it was off, the updater looks for the latest release on GitHub. It is on by default, and can be turned off in the companion, which also has "Update now".
- **Never during a film.** If something is playing, it waits for the next night.
- **The new version is installed beside the old one.** The old one is untouched, and is kept until the next update.
- **The new version must prove itself.** If it doesn't answer correctly within 2 minutes, the updater goes back to the old version and to the copy of the database made just before. That release is never tried again on this device.
- **The open pages reload by themselves** when the version changes, on the display and on phones.
- The owner publishes a release by pushing a tag, such as `v1.2.0`. Merging into `main` never changes a display.
- A release marked as a trial on GitHub is never installed automatically.

## Alternatives

- **Following `main`:** every merge would reach the friend's wall within a day, before anybody tried it.
- **Asking before each update:** safer in theory, but the question would stay unanswered.

## Consequences

- Whoever can publish a release on this repository can run a program on every display. The GitHub account needs two-step verification, and only tags publish.
- The archive's fingerprint comes from the same place as the archive. It detects a damaged download, not a stolen account.
- The time between the copy of the database and going back is lost from the history: 2 minutes at most, while nothing plays.
- Nothing about the user is sent. GitHub sees the address of the home and that it downloads OneSheet.
