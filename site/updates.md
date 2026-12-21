---
layout: default
title: Updates
description: How OneSheet checks for and installs a new version from your phone.
prev: Settings
prev_url: /settings.html
next: If something is wrong
next_url: /if-something-is-wrong.html
---

# Updates

<p class="lede">OneSheet never updates by itself and never asks GitHub for anything until you press the button.</p>

<aside class="callout callout--info">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"></circle><path d="M12 11v5"></path><path d="M12 7.5h.01"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">You're in control</p>
    <p>Nothing is checked in the background. OneSheet only looks for a new version when you ask it to.</p>
  </div>
</aside>

<ol class="steps">
  <li class="step-card step-card--compact">
    <span class="step-card__num" aria-hidden="true">1</span>
    <div class="step-card__body">
      <p>Open <strong>Settings</strong>, then <strong>Updates</strong>.</p>
    </div>
  </li>
  <li class="step-card step-card--compact">
    <span class="step-card__num" aria-hidden="true">2</span>
    <div class="step-card__body">
      <p>Tap <strong>Look for a new version</strong>.</p>
    </div>
  </li>
  <li class="step-card step-card--compact">
    <span class="step-card__num" aria-hidden="true">3</span>
    <div class="step-card__body">
      <p>If there is a new version, its number and notes appear. Tap <strong>Install version 1.1.0</strong> (the button shows the real number).</p>
    </div>
  </li>
  <li class="step-card step-card--compact">
    <span class="step-card__num" aria-hidden="true">4</span>
    <div class="step-card__body">
      <p>The page says <strong>Installing… The display will restart.</strong> Wait. The display and the companion restart, and the page reloads by itself.</p>
    </div>
  </li>
  <li class="step-card step-card--compact">
    <span class="step-card__num" aria-hidden="true">5</span>
    <div class="step-card__body">
      <p>When it is done, the page says <strong>Updated to 1.1.0.</strong></p>
    </div>
  </li>
</ol>

<aside class="callout callout--tip">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6"></path><path d="M10 21h4"></path><path d="M12 3a6 6 0 0 0-4 10.5c.7.7 1 1.4 1 2.5h6c0-1.1.3-1.8 1-2.5A6 6 0 0 0 12 3Z"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">What is kept</p>
    <p>Your settings and history are kept. The old version is kept until the next update, in case the new one has a problem.</p>
  </div>
</aside>

## If the new version doesn't start

The new version has to prove it is working within two minutes, and then stay up for thirty seconds. If it doesn't, OneSheet puts the old version back with the same settings and history by itself. The page says:

```text
Version 1.1.0 didn't start, so 1.0.0 is back.
```

## Other messages

You might see one of these in the Updates page:

<div class="message-list">
  <div class="message-card"><strong>You have the latest version.</strong><span>Nothing to install.</span></div>
  <div class="message-card"><strong>Something is playing. Try again after.</strong><span>OneSheet never updates during a film.</span></div>
  <div class="message-card"><strong>The update server can't be reached. Try again.</strong><span>Check the Wi-Fi network and try again.</span></div>
  <div class="message-card"><strong>Not enough space on the card to update.</strong><span>Free some space on the card and try again.</span></div>
  <div class="message-card"><strong>Restarting…</strong><span>The display is restarting. Wait for the page to come back.</span></div>
</div>

If the power goes out during an update, the old version is put back the next time the Raspberry Pi starts.

## Trial releases

Trial versions, such as 1.0.0-rc1, are never offered on the Updates page. They are for testing before a full release.
