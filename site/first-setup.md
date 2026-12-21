---
layout: default
title: First setup
description: The five short questions OneSheet asks on your phone the first time it starts.
prev: Install
prev_url: /install.html
next: Every day
next_url: /every-day.html
---

# First setup

<p class="lede">The first time OneSheet starts, the screen shows a code with a welcome message. Scan the code with your phone's camera, type the number shown on the display, then answer five short steps.</p>

<div class="showcase">
  <figure class="showcase__item">
    <div class="tv-frame">
      <img src="assets/images/display-setup.png" width="540" height="960" loading="lazy" alt="The OneSheet display on first start, with a Welcome marquee, a QR code and the number 482 915 to type on the phone under Set up your display.">
    </div>
    <figcaption>The first start: open your phone's camera and scan the code on the display.</figcaption>
  </figure>
  <figure class="showcase__item">
    <div class="phone-frame">
      <div class="phone-frame__body">
        <span class="phone-frame__notch" aria-hidden="true"></span>
        <img src="assets/images/companion-setup.png" width="430" height="932" loading="lazy" alt="Step 2 of setup in the OneSheet companion, Connect to TMDB, with instructions and a field for the API Read Access Token.">
      </div>
    </div>
    <figcaption>The companion opens in your phone's browser. No app to install.</figcaption>
  </figure>
</div>

<aside class="callout callout--info">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"></circle><path d="M12 11v5"></path><path d="M12 7.5h.01"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">The companion</p>
    <p>The companion is a web page served by your Raspberry Pi. You'll use it to choose titles and change every setting, today and whenever you like.</p>
  </div>
</aside>

<h2 id="type-the-number">Type the number</h2>

<p>Before the five steps, the companion asks for the number shown on the display. The page says <strong>Type the number</strong> and: <strong>Look at the display. It shows a number of 6 digits.</strong> It proves that you're in front of the display. You type it only for the first setup.</p>
<p>Type the number shown on the Raspberry Pi's own screen, then tap <strong>Start the setup</strong>. The space in the number is fine, for example <code>482 915</code>.</p>
<p>If the Raspberry Pi restarts during setup, the display shows a new number. Type the new one. If you open the companion by typing the display's address on your phone, it looks like <code>192.0.2.10:8080</code>.</p>
<p>The number only appears on the Raspberry Pi's own screen. On another device, the display says: <strong>The number to type is on the Raspberry Pi's own screen.</strong></p>

<ol class="steps">
  <li class="step-card">
    <span class="step-card__num" aria-hidden="true">1</span>
    <div class="step-card__body">
      <h2 id="1-turn-the-image">Turn the image</h2>
      <p>Look at the display. Choose the option that makes its text upright. The display changes right away. If your screen is already upright, choose <strong>Don't turn</strong>.</p>
    </div>
  </li>
  <li class="step-card">
    <span class="step-card__num" aria-hidden="true">2</span>
    <div class="step-card__body">
      <h2 id="2-add-your-tmdb-key">Add your TMDB key</h2>
      <p>TMDB is a free film database. To get your key:</p>
      <ol>
        <li>On your phone, open <strong>themoviedb.org</strong> and create a free account.</li>
        <li>Open your account settings, then <strong>API</strong>, and ask for access.</li>
        <li>Copy the <strong>API Read Access Token</strong>. It is the longer of the two codes.</li>
        <li>Paste it into the setup page and tap <strong>Check the key and continue</strong>.</li>
      </ol>
      <aside class="callout callout--warning">
        <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4 3 20h18L12 4Z"></path><path d="M12 10v4"></path><path d="M12 17h.01"></path></svg></span>
        <div class="callout__body">
          <p class="callout__title">Your key stays on the Pi</p>
          <p>It is kept in a file on the Raspberry Pi and never shown again. It crosses your home network without encryption once, when you save it, so use it on your own Wi-Fi network.</p>
        </div>
      </aside>
    </div>
  </li>
  <li class="step-card">
    <span class="step-card__num" aria-hidden="true">3</span>
    <div class="step-card__body">
      <h2 id="3-choose-the-poster-language">Choose the poster language</h2>
      <p>Choose the language for posters. When a poster doesn't exist in that language, TMDB's original one is used.</p>
    </div>
  </li>
  <li class="step-card">
    <span class="step-card__num" aria-hidden="true">4</span>
    <div class="step-card__body">
      <h2 id="4-set-the-rating-limit">Set the rating limit</h2>
      <p>Choose the highest rating you want to see on posters while nothing is playing. The title that is playing always shows its poster. With a limit set, titles without a rating are hidden.</p>
    </div>
  </li>
  <li class="step-card">
    <span class="step-card__num" aria-hidden="true">5</span>
    <div class="step-card__body">
      <h2 id="5-choose-the-players-to-follow">Choose the players to follow</h2>
      <p>The display can show what plays on Cast devices such as a Chromecast or a Google TV. Turn one on and wait a few seconds. Tick the players you want. You can add or change them later in settings.</p>
      <p>Tap <strong>Start the show</strong>. The display is ready.</p>
    </div>
  </li>
</ol>

<aside class="callout callout--tip">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6"></path><path d="M10 21h4"></path><path d="M12 3a6 6 0 0 0-4 10.5c.7.7 1 1.4 1 2.5h6c0-1.1.3-1.8 1-2.5A6 6 0 0 0 12 3Z"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">Nothing is permanent</p>
    <p>Every answer can be changed later under <strong>Settings</strong> in the companion. See <a href="settings.html">Settings</a> for the full tour.</p>
  </div>
</aside>
