# OneSheet

A Raspberry Pi app that turns a vertical screen into a movie-theater poster case. It shows the poster of the movie or TV show that is playing, and rotates other posters when nothing is.

"One sheet" is the film industry's name for a standard theater poster.

**Status: early development.** The probe, the now playing engine, the display, the companion, the simulator, idle posters, history, settings, burn-in protection, first setup, screen turning, players, the PIN and diagnostics are built, and posters are kept on the device. The installer comes next.

## Try it on a PC

```sh
uv run python -m onesheet.simulator
```

Open `http://127.0.0.1:8080/simulator`, press a scenario, then open the display at `http://127.0.0.1:8080/display` and the companion at `http://127.0.0.1:8080/`. It starts with made-up history and lists. Add `--setup` to start as a first start, with no key, no player choice and three made-up players; any key made of `made-up` followed by a word is accepted. Add `--lan` to try the companion on a phone, `--empty` to start with no history or lists, `--fast` to shorten the first minute, history timings and the minutes for posters, dark screen and light up to seconds, `--real-titles` with `ONESHEET_TMDB_TOKEN` set to fetch the lists from TMDB, `--offline` to make every TMDB and poster image request fail, or `--recording FILE` to replay a probe recording. The scenario page also has "Network lost" and "Network back" buttons. See [engineering](docs/engineering.md#running-the-simulator).

## Run it live

```sh
uv run python -m onesheet
```

Open the companion address on a phone and follow the setup. Type your TMDB key there; it stays on the Raspberry Pi in `.onesheet/tmdb-token`. The live command follows Cast players on the home network, prints the display and companion addresses, keeps history and settings in `.onesheet/onesheet.db` and posters in `.onesheet/posters` in your home folder, and writes logs in `.onesheet/logs/`. Use `--host ADDRESS` to try a player when discovery is blocked, as with the probe.

## Documents

- [Brief](docs/brief.md): what it does and how it behaves
- [Probe instructions](docs/probe.md): how to run the first device test
- [Roadmap](docs/roadmap.md): what gets built, in order
- [Epics](docs/epics/README.md): the detailed tasks, and how they are built and reviewed
- [Gaps](docs/gaps.md): open questions, risks and unverified claims
- [Glossary](docs/glossary.md): the words used in the docs and code
- [Decisions](docs/adr/README.md): architecture decision records (ADRs)
- [Engineering rules](docs/engineering.md): how code is written, checked and reviewed

## License

[MIT](LICENSE)

## Attribution

This application uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB.
