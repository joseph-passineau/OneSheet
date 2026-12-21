# OneSheet

Raspberry Pi app that shows the poster of what is playing on a vertical screen. Version 1.0.0 exists: the service, the display, the companion, the simulator, idle posters, history, settings, burn-in protection, setup from the phone, player choices, the PIN and diagnostics, the one-line installer, full screen at boot, updates from the companion and the user guide.

## Read first

- `docs/engineering.md`: how to write code here. Required before any change.
- `docs/brief.md` for behaviour, `docs/glossary.md` for names, `docs/gaps.md` for what is not known.
- `docs/mockup/README.md`: how the display looks. Read it before any display work.
- `docs/epics/`: the work, in order. Each epic is built on its own branch and reviewed once.
- `docs/adr/`: decisions. Don't contradict an accepted one.

## Commands

- `uv sync` and `npm ci --ignore-scripts`: install everything. Node.js is only for the checks.
- `uv run python -m tools.check`: every check. Run it before saying work is done.
- `uv run ruff format` and `uv run ruff check --fix`: fix Python style
- `npx biome check --write`: fix JavaScript and CSS style

## Always

- Use the `implement-epic` skill for an epic, `implement-task` for a single change, and `review-change` to review.
- Search for existing code before adding any. No duplicated logic.
- If a task is unclear or conflicts with a document, ask. Inside an epic, follow the `implement-epic` rules instead of stopping.
- Report failed or skipped checks plainly.

## Never

- Commit a TMDB key, log, database, raw recording, device name, IP address or viewing history. This repository is public.
- Log the TMDB key, including inside request URLs or exceptions. All other player metadata is logged in full for now.
- Loosen, skip or bypass a check or a test.
- Push or merge. The owner does both.
- Add a runtime dependency without the owner's agreement.
- State how a player or app behaves without a probe result or a primary source.

## Product rules that are easy to break

- A wrong poster is worse than none: an uncertain match means an unknown title.
- The rating limit never hides Now Playing. It filters every idle poster, and hides unrated titles.
- Never crop a poster.
- History is our own data, kept until the owner removes it. Anything fetched from TMDB expires before 6 months.

## Documents

Update them in the same change as the code. When a gap is answered, record the evidence and move it to Answered.
