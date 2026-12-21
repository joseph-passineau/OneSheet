"""Run one OneSheet update, or repair an interrupted one before start."""

from __future__ import annotations

import argparse
import logging
import sqlite3
import sys
from collections.abc import Sequence
from pathlib import Path

import httpx

from onesheet.output import write_line
from onesheet.update_engine import Updater
from onesheet.updates import result_sentence

__all__ = ["Updater", "build_parser", "main"]

_LOGGER = logging.getLogger("onesheet.updater")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m onesheet.updater",
        description="Install the latest OneSheet update, or repair an interrupted one.",
    )
    parser.add_argument("--recover", action="store_true", help="repair a power-cut update")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    home = Path.home()
    with httpx.Client(
        timeout=httpx.Timeout(30.0, connect=10.0),
        follow_redirects=True,
    ) as client:
        updater = Updater(home=home, client=client)
        try:
            result = updater.recover() if args.recover else updater.run()
        except (OSError, sqlite3.Error, ValueError, httpx.HTTPError) as error:
            _LOGGER.exception("The updater failed")
            write_line(
                sys.stdout,
                f"OneSheet could not update; the details are in {updater.log_path}.",
            )
            _LOGGER.debug("Updater error: %s", error)
            return 1
    if args.recover:
        return 0
    if result is None:
        write_line(
            sys.stdout,
            f"An update is already running; the details are in {updater.log_path}.",
        )
        return 1
    write_line(
        sys.stdout,
        f"{result_sentence(result).rstrip('.')}; the details are in {updater.log_path}.",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
