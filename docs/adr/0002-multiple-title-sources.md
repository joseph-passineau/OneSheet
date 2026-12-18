# 0002: several title sources behind one interface

**Status:** Accepted, 2026-12-18

## Context

Some apps may not report a title over Cast, and no code on the Pi can recover it (see [G1](../gaps.md#g1-what-do-the-players-report)).

## Decision

Anything that reports what is playing is a title source with the same interface. Version 1 has two: Cast and manual pick. A manual pick has priority, under the rules in the [brief](../brief.md#now-playing).

## Consequences

- The display works even if Cast reports nothing useful.
- Android TV, Plex or Jellyfin can be added without changing the display.
- A recording can act as a source, so the app can be tested without a player.
