---
layout: default
title: First setup
---

# First setup

The first time OneSheet starts, the screen shows a code with a welcome message. Scan the code with your phone's camera. Your phone opens the companion, a web page for OneSheet. Answer five short steps there.

<div class="screen-frame">
  <img src="assets/images/setup-qr.svg" alt="Example of the setup code on the OneSheet display">
</div>

## 1. Turn the image

Look at the display. Choose the option that makes its text upright. The display changes right away. If your screen is already upright, choose **Don't turn**.

## 2. Add your TMDB key

TMDB is a free film database. To get your key:

1. On your phone, open **themoviedb.org** and create a free account.
2. Open your account settings, then **API**, and ask for access.
3. Copy the **API Read Access Token**. It is the longer of the two codes.
4. Paste it into the setup page and tap **Check the key and continue**.

The key stays on your Raspberry Pi. It is kept in a file on the Pi and never shown again. It crosses your home network without encryption once, when you save it, so use it on your own Wi-Fi network.

## 3. Choose the poster language

Choose the language for posters. When a poster doesn't exist in that language, TMDB's original one is used.

## 4. Set the rating limit

Choose the highest rating you want to see on posters while nothing is playing. The title that is playing always shows its poster. With a limit set, titles without a rating are hidden.

## 5. Choose the players to follow

The display can show what plays on Cast devices such as a Chromecast or a Google TV. Turn one on and wait a few seconds. Tick the players you want. You can add or change them later in settings.

Tap **Start the show**. The display is ready.
