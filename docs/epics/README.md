# Epics

An epic is a group of ordered tasks that deliver one roadmap milestone. A coding model implements the whole epic, then a reviewer checks it once.

| Epic | Milestone | Status |
|---|---|---|
| [01: probe](01-probe.md) | 1 | Done |
| [02: now playing engine](02-now-playing-engine.md) | 2 | Done |
| [03: screens](03-screens.md) (service, display, companion, simulator, live players) | 2 | Done |
| [04: idle posters](04-idle-posters.md) (history, rating limit, settings) | 3 | Done |
| [05: burn-in and posters](05-burn-in-and-posters.md) (dark screen, other posters, posters without internet) | 3 | Done |
| [06: setup from the phone](06-setup.md) (first setup, key, players, PIN, diagnostics) | 4 | Approved |
| [07: install and guide](07-install-and-guide.md) (one command, full screen, automatic updates, user guide) | 4 | Waiting for approval |

## How an epic runs

1. **Start.** The owner asks for the epic. The coder creates the branch `epic/<number>-<name>` from `main`.
2. **Build.** The coder does every task in order, without waiting for approval between them. Each finished task is one commit.
3. **Report.** The coder fills in the epic's Report section and stops. It doesn't push or merge.
4. **Review.** The reviewer checks the whole branch once and writes the findings in the epic's Review section.
5. **Fix.** The coder fixes the findings, one commit each, and the reviewer checks only those fixes.
6. **Finish.** The owner merges and pushes.

## Writing an epic

Each task states its goal, its files, what it depends on, the required behaviour and "done when". Decisions that span tasks, such as data formats, are settled at the top of the epic, so the coder never has to invent them.
