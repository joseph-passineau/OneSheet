---
layout: default
title: Updates
---

# Updates

OneSheet never updates by itself and never asks GitHub for anything until you press the button.

1. Open **Settings**, then **Updates**.
2. Tap **Look for a new version**.
3. If there is a new version, its number and notes appear. Tap **Install version 1.1.0** (the button shows the real number).
4. The page says **Installing… The display will restart.** Wait. The display and the companion restart, and the page reloads by itself.
5. When it is done, the page says **Updated to 1.1.0.**

## What is kept

Your settings and history are kept. The old version is kept until the next update, in case the new one has a problem.

## If the new version doesn't start

The new version has to prove it is working within two minutes, and then stay up for thirty seconds. If it doesn't, OneSheet puts the old version back with the same settings and history by itself. The page says:

```text
Version 1.1.0 didn't start, so 1.0.0 is back.
```

## Other messages

You might see one of these:

- **You have the latest version.** Nothing to install.
- **Something is playing. Try again after.** OneSheet never updates during a film.
- **The update server can't be reached. Try again.** Check the Wi-Fi network and try again.
- **Not enough space on the card to update.** Free some space on the card and try again.
- **Restarting…** The display is restarting. Wait for the page to come back.

If the power goes out during an update, the old version is put back the next time the Raspberry Pi starts.

## Trial releases

Trial versions, such as 1.0.0-rc1, are never offered on the Updates page. They are for testing before a full release.
