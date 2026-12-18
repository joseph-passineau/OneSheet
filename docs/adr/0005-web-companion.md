# 0005: web companion before an Android app

**Status:** Accepted, 2026-12-18

## Context

People need to pick a title and change settings from a phone. An Android app could also receive shared titles and might read what the phone is playing, but it takes more work to build and install.

## Decision

Version 1 has a web page served by the Pi and opened with a QR code. An Android app may come later, using the same service.

## Consequences

- Works on any phone, with nothing to install.
- Works only on the home network.
- Titles must be picked by hand when Cast can't read them.
- Served over plain HTTP (see [G6](../gaps.md#g6-local-network-security)).
