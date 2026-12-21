---
layout: default
title: If something is wrong
---

# If something is wrong

Find what you see below. Most things can be fixed from your phone.

## The screen is black

The screen goes dark to protect itself after a quiet spell or during the night hours. Open the companion and tap **Light up for 30 minutes**, or pick a title. You can change when the screen goes dark in **Settings**, **Burn-in protection**. If the screen is still black, check that the Pi has power and that the screen cable is in.

## "No network connection"

The Pi can't reach your Wi-Fi network. Check that your Wi-Fi network is working and that the Pi is in range. If the name or password is wrong, connect the Pi to your router with a cable. OneSheet tries again every few seconds and keeps showing saved posters when it can.

## The wrong poster is showing

Pick the right title by hand. Open the companion, tap **Pick another title**, search for the title and tap it. OneSheet only shows an exact match, so an uncertain match becomes unknown instead of a wrong poster.

## No title is found

Some apps don't tell the player what is playing. Netflix often gives only its own name. Pick the title by hand in the companion: tap **Pick a title**, type the name and tap it. This is a normal way to use OneSheet, not a mistake.

If the companion says **Is it one of these?**, tap the right one or tap **None of these, search**.

## A forgotten PIN

If you forgot the PIN, it can only be removed on the Raspberry Pi itself. Plug in a keyboard and open a terminal on the Pi. A terminal is a window where you type a command. Type this line and press Enter:

```sh
~/.local/share/onesheet/current/bin/python -m onesheet --remove-pin
```

It says **The PIN was removed.** The companion no longer asks for a PIN. You can set a new one in **Settings**, **Language, PIN and TMDB key**.

## The image is on its side

Open the companion, go to **Settings**, **Screen**, and choose the turn that makes the text upright. The display changes right away. You can also change it in the companion at any time.

## To see the desktop

The display fills the screen with OneSheet. To close it and see the desktop, plug in a keyboard and open a terminal on the Pi. Type this line and press Enter:

```sh
~/.local/share/onesheet/current/onesheet-kiosk --exit
```

The browser closes and the desktop shows. Restart the Raspberry Pi to start OneSheet full screen again.

## How to send a report

If nothing here helps, send a diagnostics report. Open the companion, go to **Settings**, **Diagnostics**, and tap **Download the file**.

The file contains the logs and the recent raw data from your players. It includes what was watched here and the names of your devices. It never contains your TMDB key. Nothing is sent automatically. Send the file privately, for example by email or chat, never through GitHub.
