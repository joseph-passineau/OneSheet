# Changelog

What changed for people using OneSheet. It uses plain words, without technical terms.

## 1.1.0

From 1.0.0, don't use the Install button. Uninstall OneSheet, restart the Raspberry Pi, then install it again with the line of the guide. Your settings and history are kept.

### Safer setup and updates

- On the first start, the display shows a number of 6 digits. The companion asks for it before the five setup questions, so only someone who can see the display can set it up. The number changes when the Raspberry Pi restarts during setup.
- The number appears only on the Raspberry Pi's own screen. Another screen says where to look.
- With a PIN set, looking for a new version and installing it need the PIN.
- The address of the companion now ends with `:8080`, for example `192.0.2.10:8080`. Scan the code again on your phone.
- OneSheet's folder on the Raspberry Pi is private to your account.
- OneSheet no longer changes a network setting of the Raspberry Pi.

## 1.0.0

### Install from the phone

- One line on the Raspberry Pi installs OneSheet, starts it at boot and shows it full screen.
- After a restart, the display shows a code to scan with a phone.
- Setup on the phone turns the image the right way up, adds a free TMDB key, chooses the poster language, sets the rating limit and chooses the players to follow.

### Watch and pick

- The poster follows what plays on your TV, Chromecast or other Cast player.
- You can always pick a title by hand in the companion, search for it and show its poster.
- When a player doesn't say what is playing, the companion asks "What are you watching?" and offers near matches to tap.
- The display can show other posters of the same title in turn, and pauses for an intermission.

### Between films

- When nothing is playing, the display shows posters from your history, coming soon, or just released.
- The rating limit hides idle posters above your chosen rating, and hides unrated titles.
- Burn-in protection shifts the image, dims the lit parts around the poster, goes dark after a quiet spell and every night, and keeps posters on the device for offline times.

### On the phone

- Settings are one page per subject, with your PIN protecting changes when you want one.
- History can be removed one title at a time with undo, or all at once after a confirmation.
- Diagnostics can be downloaded as a report to send by hand. It never contains your TMDB key.

### Updates and help

- The Updates page checks for a new version when you ask, and installs it with one button. Your settings and history are kept, and the previous version comes back if the new one doesn't start.
- The user guide on the web has pictures and simple steps for installing, everyday use, settings and fixing problems.

## 1.0.0-rc1

A trial release for trying the installer, the full screen and updates before version 1.0.0.

- One line installs OneSheet on a 64-bit Raspberry Pi with desktop.
- The display starts by itself and the setup is done from a phone.
- Updates are started from the companion and undo themselves if the new version doesn't start.
