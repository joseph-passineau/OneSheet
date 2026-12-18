# 0008: simulate on a PC, use a container only for the installer

**Status:** Accepted, 2026-12-18

## Context

We develop without the friend's Pi, screen or players, and want to see the result. A container can run the same Linux family and processor type as a Pi, but not its graphics, screen rotation or performance.

## Decision

- **Look and behaviour:** a simulator runs the real service and display on a PC, in a browser at 1080×1920. A simulated title source replays scenarios: playing, paused, nearly finished, unknown title, idle. It can also replay sanitized probe recordings.
- **Installer:** tested in a 64-bit ARM Debian container.
- **Full-screen start, rotation, smoothness and player discovery:** tested on a real Pi.

## Consequences

- The simulator uses the same interface as every other title source, so there is no second version of the display.
- Scenarios also serve as automated tests.
- Passing in the container doesn't prove that the app works on a Pi.
