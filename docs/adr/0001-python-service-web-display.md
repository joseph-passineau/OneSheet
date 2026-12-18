# 0001: Python service with a web display

**Status:** Accepted, 2026-12-18

## Context

The app must read Cast players, drive a full-screen display with rich visual effects, and serve a page to phones. The language was open, to be chosen for its packages.

## Decision

A Python service does the work and serves two web pages: the display, shown by Chromium in full screen on the Pi, and the companion. Cast is read with PyChromecast.

## Consequences

- PyChromecast is maintained under the Home Assistant libraries organization and needs Python 3.11 or later.
- HTML and CSS suit the lightbox look, and the display can be developed in any browser without a Pi.
- Chromium is heavy for a small Pi. Animations must be checked on the real one.
