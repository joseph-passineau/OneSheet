# 0014: one command installs a ready-made release

**Status:** Accepted, 2026-12-19

## Context

[0007](0007-install.md) decided on one command. It didn't say what the command installs, nor where. The person who runs it isn't a developer, and nobody can help them on the spot.

## Decision

- **The command** is `curl -fsSL https://joseph-passineau.github.io/OneSheet/install.sh | bash`. The guide has it ready to copy, and the Raspberry Pi has a browser to open the guide.
- **It asks no question**, except the system password if the system wants it. It can be run again at any time: it repairs or updates, and keeps the settings and history.
- **Supported:** Raspberry Pi OS with desktop, 64-bit, based on Debian 13. Anything else is refused with one sentence, before any change.
- **Python 3.13 only:** OneSheet requires Python 3.13 or newer (owner's decision, 2026-12-20). The supported Raspberry Pi OS comes with Python 3.13, so there is no supported Python 3.11 install. Development and the checks run on Python 3.13.
- **A release is one archive**, made by GitHub Actions on an ARM computer. It contains the app and every Python package it needs. Nothing is compiled or fetched from elsewhere on the Raspberry Pi.
- **Where:**

| What | Place |
|---|---|
| Each version, with its own Python environment | `~/.local/share/onesheet/versions/1.0.0/` |
| The version in use | `~/.local/share/onesheet/current`, a link |
| Settings, history, key, posters, logs | `~/.onesheet/`, never touched by an install |

- **Three programs run as the normal user**, not as the administrator: the service, the updater, and the full-screen browser. The first two are systemd user services. The browser is started by the desktop.
- **The administrator's rights are used only by the installer**, to add missing system packages, let a normal program use port 80, let the services start without a login, and turn off the screen blanking.

## Alternatives

- **`uv` or PyPI on the Raspberry Pi:** smaller releases, but an install then depends on two more servers, and each package could change or disappear.
- **A Debian package:** the usual way, but updating it needs the administrator's rights and our own package server.
- **A container:** one more large program to install and keep up to date, and finding players on the network from a container is harder.
- **A ready-made SD card image:** the easiest for the user. It is heavy to build and test at each release. It can come later, with the same archive inside.

## Consequences

- An update never needs the administrator's rights, so a button in the companion is enough.
- An update can't add a system package. If a release needs one, its notes ask to run the command again.
- After a major upgrade of Raspberry Pi OS, the command must be run again.
- Running a downloaded script requires trusting the repository, as in 0007.
