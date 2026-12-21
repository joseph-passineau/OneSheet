---
layout: default
title: Install
---

# Install

This takes about fifteen minutes, plus a few minutes for the Pi to install OneSheet. You don't need to know about computers.

A **terminal** is a window where you type a command. On the Raspberry Pi desktop, click the terminal icon in the top bar, or look for **Terminal** in the menu. Copy one line, paste it into the terminal and press Enter.

## 1. Write the card

1. On your computer, open **Raspberry Pi Imager**.
2. Choose **Raspberry Pi OS (64-bit)** with desktop as the operating system.
3. Choose your microSD card.
4. Open the settings and give the Pi a username and password, and put in your **Wi-Fi network** name and password. A Wi-Fi network is the wireless internet in your home.
5. Click **Write**, then wait for it to finish.

## 2. Start the Pi

Put the card in the Raspberry Pi, connect the screen and the power supply, and turn it on. The desktop appears after a minute or two.

## 3. Run the one line

Open a terminal on the Pi, then copy and paste this line and press Enter:

```sh
curl -fsSL https://joseph-passineau.github.io/OneSheet/install.sh | bash
```

It asks for your password when it needs it. You can watch it install the app, the browser and the services. Do not close the terminal until it finishes.

When it finishes, it says:

```text
OneSheet is ready. Restart the Raspberry Pi to start the show.
```

## 4. Restart

Type `sudo reboot` in the terminal and press Enter, or choose **Restart** from the desktop menu.

After it starts again, the screen shows a code. Keep it there and go to [first setup](first-setup.html).

## If you need to start again

Run the same line again at any time. It repairs or updates OneSheet and keeps your settings and history. When everything is already up to date, it says **Already up to date**.
