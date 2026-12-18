# OneSheet

A Raspberry Pi app that turns a vertical screen into a movie-theater poster case. It shows the poster of the movie or TV show that is playing, and rotates other posters when nothing is.

"One sheet" is the film industry's name for a standard theater poster.

**Status: early development.** The probe, the now playing engine, the display, the companion and the simulator are built. Setup, idle posters and history come next.

## Try it on a PC

```sh
uv run python -m onesheet.simulator
```

Open `http://127.0.0.1:8080/simulator`, press a scenario, then open the display at `http://127.0.0.1:8080/display` and the companion at `http://127.0.0.1:8080/`. Add `--lan` to try the companion on a phone, `--real-titles` with `ONESHEET_TMDB_TOKEN` set to use TMDB, or `--recording FILE` to replay a probe recording. See [engineering](docs/engineering.md#running-the-simulator).

## Run it live

Set `ONESHEET_TMDB_TOKEN` for that terminal only, as explained in [engineering](docs/engineering.md#trying-tmdb-matching), then run:

```sh
uv run python -m onesheet
```

It follows Cast players on the home network, prints the display and companion addresses, and writes logs in `.onesheet/logs/` inside your home folder. Use `--host ADDRESS` to try a player when discovery is blocked, as with the probe.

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
