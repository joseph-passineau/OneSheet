# Brief

## Goal

A hobby project for a friend: a Raspberry Pi and a spare LCD screen, mounted vertically, that look like a real theater poster case. It shows what is playing at home under NOW PLAYING.

## Requirements (version 1)

1. One command to install on a Raspberry Pi. Starts on boot, full screen. Updated with a button in the companion.
2. Portrait display. Posters are never cropped.
3. Finds the playing title from Cast devices on the local network, or from a manual pick on a phone.
4. Fetches the matching poster from TMDB.
5. Rotates idle posters when nothing is playing.
6. Rating limit for idle posters.
7. Burn-in mitigation.
8. Local diagnostics that the owner can download and send by hand.
9. A user guide on the web, written for people who aren't developers.

Out of scope for version 1: an Android app, sources other than Cast and manual pick, remote access from outside the home.

## Now Playing

- Always shown, whatever its rating.
- TV shows use the series poster, not the season or episode.
- When TMDB has several posters for the title, the display takes turns between them: up to 5, best rated first, every 10 minutes. They are in the chosen language or have no text. This can be turned off. A title with one poster keeps it until it ends.
- If several devices play, the most recently started wins.
- YouTube is ignored, because video titles collide with film names.
- A manual pick beats Cast until its estimated end, until it is cleared, until Cast reports a recognized title different from the one it reported when the pick was made, or until a player that was playing an unknown title at that moment stops.
- If something is playing but the title is unknown, the idle posters continue, and the footer asks "What are you watching?" with a QR code to pick the title from a phone. With no idle poster to show, the question fills the screen. The companion asks too. When the player gave a title that matches nothing exactly, the companion offers near matches to tap. Search is always available too.
- A title enters history after 10 minutes of play.

## Idle posters

The owner chooses which of these kinds to show. The display alternates between them. With none chosen, the screen stays dark until something plays.

| Marquee | Content |
|---|---|
| PREVIOUSLY SHOWN | Titles from history, which survives reboots |
| COMING SOON | Upcoming titles |
| JUST RELEASED | Recent releases |

On the first start, Previously Shown and Coming Soon are on, so the screen isn't empty while history is. Each poster stays for a chosen time. That time applies only to idle posters: a playing title has its own setting.

The rating limit (G, PG, PG-13, R, any) applies to all three. With a limit set, unrated titles are hidden. History stores every title and is filtered when displayed, so changing the limit also applies to past titles. Certifications come from Canada first, then the US.

## Look

Modern cinema lightbox by default. A classic marquee with bulbs and black letters is a setting; modern is built first.

The [mockup](mockup/README.md) is the visual reference. On a 1080×1920 screen the poster is 1000×1500 in modern and 960×1440 in classic. The marquee and footer use the rest of the height.

- **Marquee:** NOW PLAYING or one of the idle labels. INTERMISSION when paused.
- **Poster:** in a lightbox frame, with a soft glow and a brief flicker when it turns on.
- **Footer:** whatever is known of start time, "Ends at", time remaining, rating and runtime. For TV, season and episode. Missing values are left out, never guessed.
- **Near the end:** a short closing message or a teaser for another title.

With Cast, times come from the device when it reports position and duration. With a manual pick, the title is assumed to start when it is picked, and the end is estimated from TMDB's runtime. Pausing moves the end time back.

## Burn-in protection

These lower the risk but don't remove it. All can be changed in settings.

| Option | Default |
|---|---|
| Shift the whole image by a few pixels, too slowly to notice | On |
| Dim the lit parts around the poster: never, while a title is playing, or always | While a title is playing |
| Go dark when nothing has played for a while | After 2 hours |
| Go dark at set hours every night | 11 PM to 7 AM |

The screen always lights up when a title starts, and stays lit until it ends. While it is dark, the companion can light it up for 30 minutes.

Classic has large bright areas that stay in place, so its card in the theme picker says that modern is the better choice for an OLED screen.

## Companion

A web page served by the Pi. The display shows its QR code during setup, for the first minute after each start unless something is playing, and when a playing title is unknown. The [mockup](mockup/README.md#companion) is the visual reference.

On the first start, the display shows a pairing code: a number of 6 digits, sent only to a browser on the Pi itself and made anew at each start. The companion asks for it before the five setup questions. On the first start, it then asks for five things: which way to turn the image, the TMDB key, the poster language, the rating limit and the players to follow. Afterwards, it lets people:

- search for a title and tap it to set it as playing, then pause or end it
- change settings, each on its own page (see below)
- see the history and remove titles from it
- see the raw data reported by Cast devices, and download diagnostics

| Settings page | What it controls |
|---|---|
| Theme | The look, chosen from live previews. More themes will come. |
| When something is playing | Whether to show the title's other posters, and how often to change |
| When nothing is playing | Kinds of idle posters, rating limit, time per poster |
| History | The list of played titles. Remove one, with undo, or all of them after a confirmation. |
| Burn-in protection | Image shift, dimming, dark screen |
| Screen | Turn the image: not turned, right, left or upside down |
| Players | Which players to follow |
| Language, PIN and TMDB key | Poster language (en-CA or fr-CA), PIN, key |
| Updates | Version, look for a new one, install it |

A removed title comes back if it is played again. Logs may still mention it until they are deleted.

An optional PIN, off by default, protects settings. Picking a title never needs it.

## Install and updates (version 1.0.0)

- One line in a terminal downloads the latest release, checks its fingerprint and installs it in `~/.local/share/onesheet`, keeping settings and history in `~/.onesheet`. It needs 64-bit Raspberry Pi OS with desktop, and refuses anything else with one sentence before changing anything.
- The service and the kiosk browser start at boot without a login. The kiosk shows `http://127.0.0.1:8080/display` full screen and restarts if the browser stops.
- The Updates page on the companion checks for a newer release only when asked and never offers a trial release. With a PIN set, looking for and installing an update need the PIN. An update installs beside the old version, never runs during a film, keeps a copy of the database, waits for the new version to answer ready and stay up for 30 seconds, and puts the old version and database back if it doesn't. A power cut during the switch is repaired before OneSheet starts.
- The user guide is at `https://joseph-passineau.github.io/OneSheet/`. The app keeps its data on the Pi; only TMDB and, when installing or asked for a version, GitHub receive requests.
- Not in version 1: turning the screen itself off, a ready-made SD card image, automatic updates, and the classic theme.
