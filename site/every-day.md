---
layout: default
title: Every day
description: How to pick a title, pause it, and what OneSheet shows between films.
prev: First setup
prev_url: /first-setup.html
next: Settings
next_url: /settings.html
---

# Every day

<p class="lede">You can use OneSheet in two ways: pick a title by hand on your phone, or let it follow your players by itself. Picking by hand is a normal way to use OneSheet, not a workaround.</p>

Some apps, such as Netflix, may not tell the player the title, so picking it yourself is the easy answer. Other apps and casting from your phone often report the title, and then the poster changes without you doing anything.

## Pick a title by hand

1. Open the companion on your phone. If you closed it, scan the code or open the address from the display. On the Pi's own screen, open `http://127.0.0.1` or the address shown at the bottom of the display.
2. On the **Display** tab, tap **Pick a title**.
3. Type the name of a film or TV show, then tap it in the list.

The poster changes at once.

<aside class="callout callout--warning">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4 3 20h18L12 4Z"></path><path d="M12 10v4"></path><path d="M12 17h.01"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">Display only</p>
    <p><strong>This changes the display only. It doesn't control your TV.</strong> Your remote still controls what actually plays.</p>
  </div>
</aside>

<figure class="guide-media">
  <div class="phone-frame phone-frame--inline">
    <div class="phone-frame__body">
      <span class="phone-frame__notch" aria-hidden="true"></span>
      <img src="assets/images/companion.png" width="430" height="932" loading="lazy" alt="The OneSheet companion showing Night Express picked by hand, with Pause, It's over and Pick another title buttons.">
    </div>
  </div>
  <figcaption>A title picked by hand shows Pause, It's over and Pick another title in the companion.</figcaption>
</figure>

## Pausing and ending

A title you picked by hand can be paused. Tap **Pause** and the display shows **Intermission** with the poster darkened. Tap **Resume** to carry on. When the film is over, tap **It's over**. The display goes back to idle posters.

A title detected from a player can be replaced by picking another one. OneSheet doesn't control your player, so pausing is done with your remote.

## When several players play

If more than one followed player plays at once, the one that started last is shown.

<aside class="callout callout--info">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"></circle><path d="M12 11v5"></path><path d="M12 7.5h.01"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">Only followed players count</p>
    <p>OneSheet only watches the players you ticked in setup or in <a href="settings.html#players">Settings</a>, and it ignores YouTube.</p>
  </div>
</aside>

## Between films

When nothing is playing, the display can show:

- **Previously shown**: posters of titles from your history.
- **Coming soon**: films about to reach theaters.
- **Just released**: films that came out recently.

Between films, the display can show a poster from your history or a new film.

<div class="showcase showcase--single">
  <figure class="showcase__item">
    <div class="tv-frame">
      <img src="assets/images/display-idle.png" width="540" height="960" loading="lazy" alt="The OneSheet display showing Previously shown with the made-up poster for Paper Foxes and its last played date, runtime and rating.">
    </div>
    <figcaption>Previously shown: a made-up poster from history, with the facts that are known.</figcaption>
  </figure>
</div>

<aside class="callout callout--info">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"></circle><path d="M12 11v5"></path><path d="M12 7.5h.01"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">The rating limit is for idle posters only</p>
    <p>Whatever is playing always shows its poster. The rating limit filters Previously shown, Coming soon and Just released, and hides titles without a rating.</p>
  </div>
</aside>

You choose which kinds to show and how long each poster stays in <a href="settings.html#when-nothing-is-playing">Settings</a>. If you choose none, the screen stays dark until something plays.

## The dark screen

To protect the screen, OneSheet can go dark after a quiet spell and every night at set hours. The screen always lights up when a title starts playing. While it is dark, the companion can **Light up for 30 minutes** or you can pick a title.

<aside class="callout callout--tip">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6"></path><path d="M10 21h4"></path><path d="M12 3a6 6 0 0 0-4 10.5c.7.7 1 1.4 1 2.5h6c0-1.1.3-1.8 1-2.5A6 6 0 0 0 12 3Z"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">"Light up for 30 minutes"</p>
    <p>Open the companion and tap <strong>Light up for 30 minutes</strong> when you want the screen back without starting a film. You can change the quiet spell and nightly hours under Burn-in protection in Settings.</p>
  </div>
</aside>
