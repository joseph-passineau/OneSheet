# Running the probe

The probe is a small test tool that listens to Cast players on your home network. It records what **Google Cast devices report** while you play things: the messages they send, the names and models of the players, and the notes you type. It does not control your players and **nothing is sent automatically**. You send the recording file to the owner yourself, and only when you are ready.

## 1. Choose a computer

Use the Raspberry Pi, or any computer that is on the **same Wi-Fi or network** as the players. You do not need to plug anything into the TV. The computer must stay awake and connected while you record.

## 2. Install the tools

Install **uv** by following its official instructions for your computer:

<https://docs.astral.sh/uv/getting-started/installation/>

You also need **git**. If `git --version` does not work in a terminal, install git from <https://git-scm.com/downloads>.

Open a terminal (on the Raspberry Pi, open Terminal from the menu).

## 3. Start the probe

Copy and paste this command, then press Enter:

```sh
uv run --no-project --with git+https://github.com/joseph-passineau/OneSheet python -m onesheet.probe
```

The first run takes a minute while uv downloads what it needs. When it is ready, it asks you to type what you are about to do.

## 4. What to play

Before each test, type a short note such as `Netflix from phone` and press Enter, so the recording says what you were doing.

For **each app you use** (for example Netflix, Disney+, or Prime Video), try these steps:

1. From your phone, start a movie or an episode. Wait about one minute.
2. Pause it, then play it again.
3. Switch to another title **without leaving the app** (for example, pick something else from the app's menu).
4. Wait about a minute, then stop it.

Then do the same things **using the TV remote** instead of the phone: start a title, wait a minute, pause, resume, and switch to another title without leaving the app.

You can leave the probe running while you do all of this. Only the players on your network are recorded.

## 5. Stop the probe

When you are finished, type `q` and press Enter. You can also press **Ctrl+C**, or close the input. The probe shows a short summary and then the full path of the recording file.

## 6. Find the file and send it privately

The file is in the `onesheet-probe` folder inside your home folder. Its name starts with `onesheet-probe-` and ends with `.jsonl`. The probe prints the full path when it stops.

**The file contains what you watched and the names of your devices.** Send it directly and privately to the owner (for example, by private message or file transfer). Never post it on GitHub, in an issue, or anywhere public.

## 7. If no player is found

If the probe finds no player after 15 seconds, it prints a hint about `--host`. Stop the probe with `q`, then run it again and add the address of each player after `--host`:

```sh
uv run --no-project --with git+https://github.com/joseph-passineau/OneSheet python -m onesheet.probe --host 192.0.2.10
```

You can give more than one address:

```sh
uv run --no-project --with git+https://github.com/joseph-passineau/OneSheet python -m onesheet.probe --host 192.0.2.10 192.0.2.11
```

The address is the player's IP address on your home network. You can usually find it in your router's device list, or in the Google Home app under the player's device information. The address above is only an example; use your own player's address.
