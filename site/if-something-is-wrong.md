---
layout: default
title: If something is wrong
description: Fix the most common OneSheet problems from your phone, or get a diagnostics report.
prev: Updates
prev_url: /updates.html
next: Privacy
next_url: /privacy.html
---

# If something is wrong

<p class="lede">Find what you see below. Most things can be fixed from your phone, and none of them takes long.</p>

## The screen is black

<aside class="callout callout--tip">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6"></path><path d="M10 21h4"></path><path d="M12 3a6 6 0 0 0-4 10.5c.7.7 1 1.4 1 2.5h6c0-1.1.3-1.8 1-2.5A6 6 0 0 0 12 3Z"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">Wake it from your phone</p>
    <p>The screen goes dark to protect itself after a quiet spell or during the night hours. Open the companion and tap <strong>Light up for 30 minutes</strong>, or pick a title.</p>
  </div>
</aside>

You can change when the screen goes dark in <a href="settings.html#burn-in-protection">Settings, Burn-in protection</a>. If the screen is still black, check that the Pi has power and that the screen cable is in.

## The phone refuses the number

If the companion says **Wrong number. Look at the display.**, look at the display again and type the number shown now. The number changes when the Raspberry Pi restarts, so the old one no longer works. If it says **Too many tries. Wait one minute.**, wait one minute and try again with the number on the display.

## The number isn't shown

The number only appears on the Raspberry Pi's own screen. On another device, the display says **The number to type is on the Raspberry Pi's own screen.** Go to the Raspberry Pi and read the number there.

## "No network connection"

The Pi can't reach your Wi-Fi network. Check that your Wi-Fi network is working and that the Pi is in range. If the name or password is wrong, connect the Pi to your router with a cable. OneSheet tries again every few seconds and keeps showing saved posters when it can.

## The wrong poster is showing

Pick the right title by hand. Open the companion, tap **Pick another title**, search for the title and tap it. OneSheet only shows an exact match, so an uncertain match becomes unknown instead of a wrong poster.

<aside class="callout callout--info">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"></circle><path d="M12 11v5"></path><path d="M12 7.5h.01"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">Why not guess?</p>
    <p>A wrong poster is worse than none. When a player's title doesn't match exactly, OneSheet asks you to choose under <a href="every-day.html">Every day</a> instead of guessing.</p>
  </div>
</aside>

## No title is found

Some apps don't tell the player what is playing. Netflix often gives only its own name. Pick the title by hand in the companion: tap **Pick a title**, type the name and tap it. This is a normal way to use OneSheet, not a mistake.

If the companion says **Is it one of these?**, tap the right one or tap **None of these, search**.

## A forgotten PIN

If you forgot the PIN, it can only be removed on the Raspberry Pi itself. Plug in a keyboard and open a terminal on the Pi. A terminal is a window where you type a command. Type this line and press Enter:

```sh
~/.local/share/onesheet/current/bin/python -m onesheet --remove-pin
```

It says **The PIN was removed.** The companion no longer asks for a PIN. You can set a new one in **Settings**, **Language, PIN and TMDB key**.

<aside class="callout callout--warning">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4 3 20h18L12 4Z"></path><path d="M12 10v4"></path><path d="M12 17h.01"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">Only on the Pi itself</p>
    <p>The PIN protects settings, so it can never be reset from the companion. Picking a title never needs the PIN.</p>
  </div>
</aside>

## The image is on its side

Open the companion, go to <a href="settings.html#screen">Settings, Screen</a>, and choose the turn that makes the text upright. The display changes right away. You can also change it in the companion at any time.

## To see the desktop

The display fills the screen with OneSheet. To close it and see the desktop, plug in a keyboard and open a terminal on the Pi. Type this line and press Enter:

```sh
~/.local/share/onesheet/current/onesheet-kiosk --exit
```

The browser closes and the desktop shows. Restart the Raspberry Pi to start OneSheet full screen again.

## How to send a report

If nothing here helps, send a diagnostics report. Open the companion, go to **Settings**, **Diagnostics**, and tap **Download the file**.

<aside class="callout callout--danger">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3 4 7v5c0 4.5 3.4 7.7 8 9 4.6-1.3 8-4.5 8-9V7l-8-4Z"></path><path d="M12 9v4"></path><path d="M12 16h.01"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">Send it privately</p>
    <p>The file contains the logs and the recent raw data from your players. It includes what was watched here and the names of your devices. It never contains your TMDB key. Nothing is sent automatically. Send the file privately, for example by email or chat, never through GitHub.</p>
  </div>
</aside>
