"""Run OneSheet live on the home network: `python -m onesheet`."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

from fastapi import FastAPI

from onesheet.cast.discovery import PlayerRecorder
from onesheet.cast.entries import Entry
from onesheet.database import DatabaseTooNewError, DatabaseUnavailableError
from onesheet.engine import Engine
from onesheet.log_files import ONESHEET_FOLDER, configure_logging
from onesheet.match_command import MISSING_TOKEN_MESSAGE
from onesheet.output import write_line
from onesheet.runner import Clock, Runner
from onesheet.system_time import local_clock
from onesheet.tmdb import POSTER_LANGUAGE, TmdbCatalog, create_client
from onesheet.tmdb import poster_url as tmdb_poster_url
from onesheet.token_store import TOKEN_ENV
from onesheet.web.address import AddressTracker, find_network_address
from onesheet.web.app import WebOptions, create_app
from onesheet.web.routes import companion_address
from onesheet.web.server import (
    DEFAULT_PORT,
    PORT_IN_USE_MESSAGE,
    create_server,
    port_is_free,
    serve_until_stopped,
)

LIVE_HOST = "0.0.0.0"
DISPLAY_PATH = "/display"
COMPANION_PATH = "/"
HOST_OPTIONS: dict[str, Any] = {
    "dest": "hosts",
    "action": "extend",
    "nargs": "+",
    "metavar": "ADDRESS",
    "help": "player address to try when network discovery is blocked",
}
NO_NETWORK_MESSAGE = "No home network was found. Check that the Wi-Fi is working, then try again."

_LOGGER = logging.getLogger("onesheet.live")


def build_parser() -> argparse.ArgumentParser:
    """Build the command line parser."""
    parser = argparse.ArgumentParser(
        prog="python -m onesheet",
        description="Show the poster of what is playing on the home network.",
    )
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--host", **HOST_OPTIONS)
    return parser


def _record_for(runner: Runner) -> Callable[[Entry], None]:
    def record(entry: Entry) -> None:
        _LOGGER.debug("Raw entry: %r", entry)
        runner.record(entry)

    return record


def _create_live_app(
    args: argparse.Namespace,
    token: str,
    client: Any,
    tracker: AddressTracker,
    home: Path,
) -> FastAPI:
    clock: Clock = local_clock
    return create_app(
        Engine(),
        TmdbCatalog(client, POSTER_LANGUAGE),
        clock,
        tmdb_poster_url,
        WebOptions(
            port=args.port,
            address_tracker=tracker,
            database_path=home / ONESHEET_FOLDER / "onesheet.db",
        ),
    )


def _serve_live(
    app: FastAPI,
    args: argparse.Namespace,
    stream: TextIO,
    companion: str,
    log_path: Path,
) -> int:
    runner: Runner = app.state.runner
    source = PlayerRecorder(_record_for(runner), addresses=args.hosts)
    server = create_server(app, LIVE_HOST, args.port)
    try:
        with source:
            write_line(stream, f"Display: http://{companion}{DISPLAY_PATH}")
            write_line(stream, f"Companion: http://{companion}{COMPANION_PATH}")
            code = serve_until_stopped(server)
    except OSError:
        write_line(stream, NO_NETWORK_MESSAGE)
        return 1
    _LOGGER.info("Stopped; logs are in %s", log_path)
    return code


def _run_live(
    args: argparse.Namespace,
    token: str,
    stream: TextIO,
    home: Path,
) -> int:
    tracker = AddressTracker(finder=find_network_address)
    address = tracker.refresh()
    companion = companion_address(tracker, args.port)
    if address is None or companion is None:
        write_line(stream, NO_NETWORK_MESSAGE)
        return 1
    if not port_is_free(LIVE_HOST, args.port):
        write_line(stream, PORT_IN_USE_MESSAGE.format(port=args.port))
        return 1
    log_path = configure_logging(home, token)
    _LOGGER.info("Starting on %s port %s", address, args.port)
    client = create_client(token)
    app = None
    try:
        try:
            app = _create_live_app(args, token, client, tracker, home)
        except (DatabaseUnavailableError, DatabaseTooNewError) as error:
            write_line(stream, str(error))
            return 1
        return _serve_live(app, args, stream, companion, log_path)
    finally:
        if app is not None:
            app.state.database.close()
        client.close()


def main(
    argv: Sequence[str] | None = None,
    env: Mapping[str, str] | None = None,
    stdout: TextIO | None = None,
    home: Path | None = None,
) -> int:
    """Run the live command and return its exit code."""
    stream = sys.stdout if stdout is None else stdout
    home_folder = Path.home() if home is None else home
    args = build_parser().parse_args(argv)
    environment = os.environ if env is None else env
    token = environment.get(TOKEN_ENV)
    if not token:
        write_line(stream, MISSING_TOKEN_MESSAGE)
        return 1
    return _run_live(args, token, stream, home_folder)


if __name__ == "__main__":
    raise SystemExit(main())
