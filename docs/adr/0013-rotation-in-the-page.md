# 0013: turn the image in the page, not in the system

**Status:** Accepted, 2026-12-19

## Context

The screen is mounted vertically, but it sends a horizontal image. Which way to turn it depends on how it is mounted. The system can turn the image, but how to do it depends on the version of Raspberry Pi OS, and we can't try it without the friend's device ([G5](../gaps.md#g5-kiosk-setup-on-current-raspberry-pi-os)).

## Decision

The display page turns itself, with CSS. The direction is a setting like the others: not turned, right, left or upside down. The page also hides the mouse cursor.

## Alternatives

- **The system's rotation:** also turns the desktop and the start messages. It needs a command and an output name that can change between versions, and a program with access to the desktop.

## Consequences

- The choice applies at once, from the phone, and works the same on a PC, so it can be tested without a Raspberry Pi.
- Nothing has to be restarted, and an update of the system can't break it.
- The start messages and the desktop, if they show, stay horizontal.
- The graphics chip does a little more work. How smooth it is has to be checked on a real Raspberry Pi.
- With "not turned" on a horizontal screen, the poster is small but upright, so the first QR code can always be scanned.
