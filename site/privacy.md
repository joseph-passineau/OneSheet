---
layout: default
title: Privacy
description: What OneSheet keeps on your Raspberry Pi, and what is sent to TMDB and GitHub.
prev: If something is wrong
prev_url: /if-something-is-wrong.html
---

# Privacy

<p class="lede">OneSheet runs on your own Raspberry Pi and keeps your data there. Nothing is sent to us.</p>

<aside class="callout callout--info">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"></circle><path d="M12 11v5"></path><path d="M12 7.5h.01"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">Your data stays home</p>
    <p>There is no OneSheet account and no OneSheet server. Settings, history and the TMDB key live in the <code>.onesheet</code> folder on your Raspberry Pi.</p>
  </div>
</aside>

## What is kept, and where

Everything is in the `.onesheet` folder in your home folder on the Raspberry Pi:

- **Settings and history**: your choices, your PIN (as a hash) and the list of titles that played.
- **Your TMDB key**: in `.onesheet/tmdb-token`. It is never shown in a page, a log or a report.
- **Posters**: copies of the posters for the display, in `.onesheet/posters`. Posters downloaded from TMDB are deleted after 150 days.
- **Logs**: what happened on the Pi, kept in `.onesheet/logs`. Logs may mention titles and player names.
- **Diagnostics**: only kept when you download a report from the companion. It is made on the Pi and saved by your phone's browser.

## On your home network

The companion isn't encrypted, so use it on your own Wi-Fi network. Set a PIN if guests share your Wi-Fi, so they can't change settings. Never open OneSheet to the internet from your router.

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

<aside class="callout callout--danger">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3 4 7v5c0 4.5 3.4 7.7 8 9 4.6-1.3 8-4.5 8-9V7l-8-4Z"></path><path d="M12 9v4"></path><path d="M12 16h.01"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">This deletes your settings and history</p>
    <p>It asks for confirmation before deleting <code>.onesheet</code>, and it can't be undone. Without <code>--remove-data</code>, uninstalling keeps your settings and history in <code>.onesheet</code>.</p>
  </div>
</aside>
