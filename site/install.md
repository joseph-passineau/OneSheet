---
layout: default
title: Install
description: Install OneSheet on a Raspberry Pi in about fifteen minutes with one line.
prev: What you need
prev_url: /what-you-need.html
next: First setup
next_url: /first-setup.html
---

# Install

<p class="lede">This takes about fifteen minutes, plus a few minutes for the Pi to install OneSheet. You don't need to know about computers.</p>

<aside class="callout callout--info">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"></circle><path d="M12 11v5"></path><path d="M12 7.5h.01"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">What's a terminal?</p>
    <p>A <strong>terminal</strong> is a window where you type a command. On the Raspberry Pi desktop, click the terminal icon in the top bar, or look for <strong>Terminal</strong> in the menu. Copy one line, paste it into the terminal and press Enter.</p>
  </div>
</aside>

<ol class="steps">
  <li class="step-card">
    <span class="step-card__num" aria-hidden="true">1</span>
    <div class="step-card__body">
      <h2 id="1-write-the-card">Write the card</h2>
      <ol>
        <li>On your computer, open <strong>Raspberry Pi Imager</strong>.</li>
        <li>Choose <strong>Raspberry Pi OS (64-bit)</strong> with desktop as the operating system.</li>
        <li>Choose your microSD card.</li>
        <li>Open the settings and give the Pi a username and password, and put in your <strong>Wi-Fi network</strong> name and password. A Wi-Fi network is the wireless internet in your home.</li>
        <li>Click <strong>Write</strong>, then wait for it to finish.</li>
      </ol>
    </div>
  </li>
  <li class="step-card">
    <span class="step-card__num" aria-hidden="true">2</span>
    <div class="step-card__body">
      <h2 id="2-start-the-pi">Start the Pi</h2>
      <p>Put the card in the Raspberry Pi, connect the screen and the power supply, and turn it on. The desktop appears after a minute or two.</p>
    </div>
  </li>
  <li class="step-card">
    <span class="step-card__num" aria-hidden="true">3</span>
    <div class="step-card__body">
      <h2 id="3-run-the-one-line">Run the one line</h2>
      <p>Open a terminal on the Pi, then copy and paste this line and press Enter:</p>
      <pre><code>curl -fsSL https://joseph-passineau.github.io/OneSheet/install.sh | bash</code></pre>
      <p>It asks for your password when it needs it. You can watch it install the app, the browser and the services. <strong>Do not close the terminal until it finishes.</strong></p>
      <p>When it finishes, it says:</p>
      <pre><code>OneSheet is ready. Restart the Raspberry Pi to start the show.</code></pre>
    </div>
  </li>
  <li class="step-card">
    <span class="step-card__num" aria-hidden="true">4</span>
    <div class="step-card__body">
      <h2 id="4-restart">Restart</h2>
      <p>Then it asks:</p>
      <pre><code>Restart now? [y/N]</code></pre>
      <p>Type <code>y</code> and press Enter, and the Raspberry Pi restarts by itself.</p>
      <p>If you answered <code>n</code>, or it didn't ask, type <code>sudo reboot</code> in the terminal and press Enter, or choose <strong>Restart</strong> from the desktop menu.</p>
      <p>After it starts again, the screen shows a code. Keep it there and go to <a href="first-setup.html">First setup</a>.</p>
    </div>
  </li>
</ol>

<aside class="callout callout--tip">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6"></path><path d="M10 21h4"></path><path d="M12 3a6 6 0 0 0-4 10.5c.7.7 1 1.4 1 2.5h6c0-1.1.3-1.8 1-2.5A6 6 0 0 0 12 3Z"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">Need to start again?</p>
    <p>Run the same line again at any time. It repairs or updates OneSheet and keeps your settings and history. When everything is already up to date, it says <strong>Already up to date</strong>.</p>
  </div>
</aside>

<aside class="callout callout--warning">
  <span class="callout__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4 3 20h18L12 4Z"></path><path d="M12 10v4"></path><path d="M12 17h.01"></path></svg></span>
  <div class="callout__body">
    <p class="callout__title">Keep the terminal open</p>
    <p>Closing the terminal while OneSheet installs stops the install. If that happens, open a terminal again and run the same line.</p>
  </div>
</aside>

<div class="showcase showcase--single">
  <figure class="showcase__item">
    <div class="tv-frame">
      <img src="assets/images/display-modern.png" width="540" height="960" loading="lazy" alt="The finished OneSheet display on a television screen, showing Now playing for the made-up film The Last Lighthouse.">
    </div>
    <figcaption>After setup, your screen looks like this. Made-up title shown for the guide.</figcaption>
  </figure>
</div>
