# 0015: updates started by hand that undo themselves

**Status:** Accepted, 2026-12-19

## Context

The display hangs on a wall, without a keyboard. Updating must not need a terminal. A bad update would leave it broken with nobody able to repair it.

## Decision

- **Nothing updates by itself.** The companion has a page "Updates". One button looks for a new version, and another installs it. Nothing is asked of GitHub before the first button is pressed.
- **Never during a film.**
- **The new version is installed beside the old one.** The old one is untouched, and is kept until the next update.
- **The new version must prove itself.** If it doesn't answer correctly within 2 minutes, the updater goes back to the old version and to the copy of the database made just before.
- **The open pages reload by themselves** when the version changes, on the display and on phones.
- The owner publishes a release by pushing a tag, such as `v1.2.0`. Merging into `main` never offers a new version.
- A release marked as a trial on GitHub is never offered.

## Alternatives

- **Automatic updates at night:** nothing to do, but a person would find their display changed without asking. The owner decided against them for now, on 2026-12-19. They could be added later: a timer that starts the same updater.
- **Only the install command, run again:** nothing to build, but it needs a keyboard or a second computer. It still works, to repair.

## Consequences

- A display can stay on an old version for a long time. A new version must be able to open the database of any older one.
- Whoever can publish a release on this repository can offer a program to every display. The GitHub account needs two-step verification, and only tags publish.
- The archive's fingerprint comes from the same place as the archive. It detects a damaged download, not a stolen account.
- The time between the copy of the database and going back is lost from the history: 2 minutes at most, while nothing plays.
- Nothing about the user is sent. GitHub sees the address of the home and that it downloads OneSheet.
