# 0004: the rating limit applies to idle posters only

**Status:** Accepted, 2026-12-18

## Context

The first draft applied the limit to current and past posters. But someone chose to play the current title, while idle posters appear on their own.

## Decision

Now Playing is always shown. The limit filters Previously Shown, Coming Soon and Just Released. Unrated titles are hidden when a limit is set. Filtering happens at display time, not when history is saved.

## Consequences

- An R-rated poster is visible while that film plays, even with a G limit.
- Changing the limit takes effect on past titles too.
- A strict limit may leave few upcoming titles (see [G4](../gaps.md#g4-rating-levels)).
