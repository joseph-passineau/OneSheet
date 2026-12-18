# 0006: diagnostics stay local

**Status:** Accepted, 2026-12-18

## Context

The app runs in a friend's home, where we can't debug it. Logs are needed, but they reveal what people watch.

## Decision

Until the app is proven in the friend's home, logging is verbose by default. It records every raw message and all metadata from players, each match attempt with its candidates and the reason for the result, and each state change.

Logs are kept on the Pi, outside the source folder, and the oldest are deleted at a size limit. The owner downloads one file from the companion and sends it by hand. Nothing is sent automatically.

## Consequences

- The TMDB key never appears in the logs, even in verbose mode.
- The file contains viewing history and device names, and the companion says so before the download.
- Verbose logging is reconsidered before anyone else installs the app.
- Raw files are never committed to this public repository. Test data made from them is sanitized.
