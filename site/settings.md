---
layout: default
title: Settings
description: What each page in the OneSheet companion settings controls.
prev: Every day
prev_url: /every-day.html
next: Updates
next_url: /updates.html
---

# Settings

<p class="lede">Open <strong>Settings</strong> in the companion. Each page has one subject, and changes apply right away. If a PIN is set, enter it first.</p>

<figure class="guide-media">
  <div class="phone-frame phone-frame--inline">
    <div class="phone-frame__body">
      <span class="phone-frame__notch" aria-hidden="true"></span>
      <img src="assets/images/companion-settings.png" width="430" height="932" loading="lazy" alt="The Settings menu in the OneSheet companion, listing Theme, playing and idle behaviour, History, Burn-in protection, Screen, Players, access, Updates, Diagnostics and About.">
    </div>
  </div>
  <figcaption>Every setting lives in its own page in the companion, with the current choice shown at a glance.</figcaption>
</figure>

<aside class="callout callout--tip">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6"></path><path d="M10 21h4"></path><path d="M12 3a6 6 0 0 0-4 10.5c.7.7 1 1.4 1 2.5h6c0-1.1.3-1.8 1-2.5A6 6 0 0 0 12 3Z"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">Changes apply right away</p>
    <p>There is no save button. Tap an option or flip a switch and the display follows.</p>
  </div>
</aside>

<div class="card-grid">
  <section class="info-card">
    <h2 id="theme">Theme</h2>
    <p>Choose <strong>Modern lightbox</strong> or <strong>Classic marquee</strong>. Each card shows a live preview of the display. Modern is the better choice for an OLED screen; classic has large bright areas that raise the risk of burn-in.</p>
  </section>
  <section class="info-card">
    <h2 id="when-something-is-playing">When something is playing</h2>
    <p>Choose whether to show the title's other posters, up to five, best rated first. Choose how often the poster changes: 5, 10, 20 or 30 minutes. A title with one poster keeps it until it ends.</p>
  </section>
  <section class="info-card">
    <h2 id="when-nothing-is-playing">When nothing is playing</h2>
    <p>Choose the kinds of idle posters: Previously shown, Coming soon and Just released. Choose the rating limit. The limit applies to idle posters and hides titles without a rating. A playing title always shows its poster. Choose how long each idle poster stays.</p>
  </section>
  <section class="info-card">
    <h2 id="history">History</h2>
    <p>This lists every title that played for at least ten minutes. Remove one title with <strong>Remove</strong>, or put it back with <strong>Undo</strong>. <strong>Remove everything</strong> asks first and can't be undone. A removed title comes back if you play it again.</p>
  </section>
  <section class="info-card">
    <h2 id="burn-in-protection">Burn-in protection</h2>
    <p>Turn the slow image shift on or off. Choose when the lit parts around the poster dim: never, while a title is playing, or always. Choose when the screen goes dark after a quiet spell, and the night hours.</p>
  </section>
  <section class="info-card">
    <h2 id="screen">Screen</h2>
    <p>Choose how to turn the image: not turned, right, left or upside down. The display changes at once.</p>
  </section>
  <section class="info-card">
    <h2 id="players">Players</h2>
    <p>Tick the Cast devices the display should follow. Turn a player on and wait a few seconds if it is missing. If several play at once, the one that started last is shown.</p>
  </section>
  <section class="info-card">
    <h2 id="language-pin-and-tmdb-key">Language, PIN and TMDB key</h2>
    <p>Choose the poster language: English (Canada) or French (Canada). Turn the PIN on to protect settings with a 4 to 6 digit code. Picking a title never needs the PIN. If you forget it, it can only be removed on the Raspberry Pi; see <a href="if-something-is-wrong.html#a-forgotten-pin">If something is wrong</a>. Replace the API Read Access Token here if you ever need to; the page explains how to get one.</p>
  </section>
  <section class="info-card">
    <h2 id="updates">Updates</h2>
    <p>See the version and install a new one when you ask. With a PIN set, looking for a new version and installing one need the PIN too. See <a href="updates.html">Updates</a>.</p>
  </section>
  <section class="info-card">
    <h2 id="diagnostics">Diagnostics</h2>
    <p>See the raw data players sent and download a report to send by hand. See <a href="if-something-is-wrong.html#how-to-send-a-report">If something is wrong</a>.</p>
  </section>
  <section class="info-card info-card--wide">
    <h2 id="about">About</h2>
    <p>Shows the version and the TMDB notice.</p>
  </section>
</div>

<aside class="callout callout--warning">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4 3 20h18L12 4Z"></path><path d="M12 10v4"></path><path d="M12 17h.01"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">Forgot your PIN?</p>
    <p>A forgotten PIN can only be removed on the Raspberry Pi itself. <a href="if-something-is-wrong.html#a-forgotten-pin">Here's the one line to remove it</a>.</p>
  </div>
</aside>
