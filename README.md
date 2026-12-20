# OneSheet

A Raspberry Pi app that turns a vertical screen into a movie-theater poster case. It shows the poster of what is playing on the TV or Cast player, and rotates other posters when nothing is.

![The OneSheet display showing the made-up poster for Night Express](site/assets/images/night-express.svg)

<p>Made-up title shown for the guide.</p>

## What it does

- Shows the poster of what plays on Cast devices, or of a title you pick by hand on your phone.
- Shows idle posters from history, coming soon and just released when nothing is playing.
- Protects the screen with small shifts, dimming and a dark screen at night.
- Sets up from a phone and changes every setting there.
- Installs with one line, starts full screen at boot, and updates from the companion.

## Install it

Follow the [user guide](https://joseph-passineau.github.io/OneSheet/). On a Raspberry Pi 3 or newer running 64-bit Raspberry Pi OS with desktop, copy this line into a terminal:

```sh
curl -fsSL https://joseph-passineau.github.io/OneSheet/install.sh | bash
```

## For developers

Read [the engineering rules](docs/engineering.md), the [brief](docs/brief.md), the [roadmap](docs/roadmap.md), the [epics](docs/epics/README.md), the [gaps](docs/gaps.md), the [glossary](docs/glossary.md) and the [decisions](docs/adr/README.md). Try it on a PC with `uv run python -m onesheet.simulator`.

## License and attribution

[MIT](LICENSE). This application uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB.
