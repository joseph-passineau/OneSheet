---
layout: default
title: Privacy
---

# Privacy

OneSheet runs on your own Raspberry Pi and keeps your data there. Nothing is sent to us.

## What is kept, and where

Everything is in the `.onesheet` folder in your home folder on the Raspberry Pi:

- **Settings and history**: your choices, your PIN (as a hash) and the list of titles that played.
- **Your TMDB key**: in `.onesheet/tmdb-token`. It is never shown in a page, a log or a report.
- **Posters**: copies of the posters for the display, in `.onesheet/posters`. Posters downloaded from TMDB are deleted after 150 days.
- **Logs**: what happened on the Pi, kept in `.onesheet/logs`. Logs may mention titles and player names.
- **Diagnostics**: only kept when you download a report from the companion. It is made on the Pi and saved by your phone's browser.

## What is sent to TMDB

Your Raspberry Pi sends requests to TMDB using your own key: searches, title details, lists and poster images. TMDB sees your home's network address, as any website does. TMDB's own privacy policy applies to those requests.

## What is sent to GitHub

- When you install or update OneSheet, the Raspberry Pi downloads the release from GitHub. GitHub sees your home's network address and that you downloaded OneSheet.
- When you press **Look for a new version** on the Updates page, OneSheet reads the latest release information from GitHub.
- Nothing is sent to GitHub at any other time, and no update is checked by itself.

## How to delete everything

- Remove one title from history or remove all titles in **Settings**, **History**.
- To remove OneSheet and all its data from the Raspberry Pi, run the uninstaller in a terminal with the extra option:

```sh
~/.local/share/onesheet/uninstall --remove-data
```

It asks for confirmation before deleting `.onesheet`. Without `--remove-data`, uninstalling keeps your settings and history in `.onesheet`.
