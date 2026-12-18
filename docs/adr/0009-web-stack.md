# 0009: FastAPI, HTML templates and plain JavaScript

**Status:** Accepted, 2026-12-18

## Context

[0001](0001-python-service-web-display.md) chose a Python service that serves the display and the companion, but not the tools. The companion is mostly lists and forms. The display shows one thing at a time and must change when the service says so. Both are already drawn in plain HTML and CSS in the [mockups](../mockup/README.md).

## Decision

| Part | Choice |
|---|---|
| Server | FastAPI, run by Uvicorn |
| Pages | HTML templates with Jinja |
| Style | Plain CSS, taken from the mockups |
| Interaction | Plain JavaScript modules, with no build step |
| Live updates | Server-Sent Events, from the service to the display and phones |
| Storage | SQLite, through Python's standard library |

FastAPI, Uvicorn and Jinja are approved as runtime dependencies. They are added by the epic that first needs them.

The companion is a plain web page over HTTP in version 1, not an installable app (PWA).

## Alternatives

- **React, Vue or similar:** adds a build step and many dependencies, for little benefit on pages this simple.
- **WebSockets:** allow messages both ways, but phones can send their changes as ordinary requests.
- **PWA now:** browsers require a secure page. `localhost` is exempt, but a phone opening the Pi's address is not.

## Consequences

- The mockups' HTML and CSS can be reused almost as they are.
- Nothing has to be built on the Pi, and Node.js isn't needed there.
- Phones can have a home screen shortcut, but not full installation.
- PyChromecast works with threads and FastAPI with async code. Passing events between them needs one clear, tested place.

## Possible later step: PWA

Its main benefit would be Android's Share menu: sharing a title from another app to OneSheet, without a native Android app. It is worth revisiting if the probe shows that important apps give no title ([G1](../gaps.md#g1-what-do-the-players-report)), and if what those apps share includes the title.

It needs HTTPS that phones trust, by one of these:

- a domain name with a certificate that the Pi renews
- Tailscale on the Pi and on each phone
- our own certificate authority, installed by hand on each phone
