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
from onesheet.database import (
    DatabaseTooNewError,
    DatabaseUnavailableError,
    open_database,
)
from onesheet.engine import Engine
from onesheet.live_catalog import LiveCatalog
from onesheet.log_files import ONESHEET_FOLDER, configure_logging
from onesheet.output import write_line
from onesheet.player_source import PlayerSource, Recorder
from onesheet.runner import Clock, Runner
from onesheet.settings import SettingsStore
from onesheet.system_time import local_clock
from onesheet.tmdb import poster_url as tmdb_poster_url
from onesheet.token_store import TokenStore
from onesheet.version import package_version
from onesheet.web.address import AddressTracker, find_network_address
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions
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
PIN_REMOVED_MESSAGE = "The PIN was removed."

_LOGGER = logging.getLogger("onesheet.live")


def build_parser() -> argparse.ArgumentParser:
    """Build the command line parser."""
    parser = argparse.ArgumentParser(
        prog="python -m onesheet",
        description="Show the poster of what is playing on the home network.",
    )
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--host", **HOST_OPTIONS)
    parser.add_argument(
        "--remove-pin",
        action="store_true",
        help="remove the PIN and stop",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="print the version and stop",
    )
    return parser


def _record_for(runner: Runner) -> Callable[[Entry], None]:
    def record(entry: Entry) -> None:
        _LOGGER.debug("Raw entry: %r", entry)
        runner.record(entry)

    return record


def _create_live_app(
    args: argparse.Namespace,
    catalog: LiveCatalog,
    tracker: AddressTracker,
    home: Path,
    token_store: TokenStore,
) -> FastAPI:
    clock: Clock = local_clock
    return create_app(
        Engine(),
        catalog,
        clock,
        tmdb_poster_url,
        WebOptions(
            port=args.port,
            address_tracker=tracker,
            database_path=home / ONESHEET_FOLDER / "onesheet.db",
            token_store=token_store,
        ),
    )


def _serve_live(app: FastAPI, args: argparse.Namespace) -> int:
    runner: Runner = app.state.runner

    def make_recorder() -> Recorder:
        return PlayerRecorder(_record_for(runner), addresses=args.hosts)

    tracker: AddressTracker = app.state.address_tracker
    source = PlayerSource(tracker, make_recorder)
    server = create_server(app, LIVE_HOST, args.port)
    source.start()
    try:
        return serve_until_stopped(server)
    finally:
        source.stop()


def _print_addresses(
    tracker: AddressTracker,
    port: int,
    stream: TextIO,
) -> Callable[[], None]:
    printed: list[str | None] = [None]

    def show() -> None:
        companion = companion_address(tracker, port)
        if companion is None:
            printed[0] = None
            return
        if companion == printed[0]:
            return
        printed[0] = companion
        write_line(stream, f"Display: http://{companion}{DISPLAY_PATH}")
        write_line(stream, f"Companion: http://{companion}{COMPANION_PATH}")

    return show


def _run_live(
    args: argparse.Namespace,
    token_store: TokenStore,
    stream: TextIO,
    home: Path,
) -> int:
    tracker = AddressTracker(finder=find_network_address)
    show_addresses = _print_addresses(tracker, args.port, stream)
    ready = [False]

    def show_when_ready() -> None:
        if ready[0]:
            show_addresses()

    tracker.add_listener(show_when_ready)
    address = tracker.refresh()
    if not port_is_free(LIVE_HOST, args.port):
        write_line(stream, PORT_IN_USE_MESSAGE.format(port=args.port))
        return 1
    log_path = configure_logging(home, token_store.token)
    _LOGGER.info("Starting on %s port %s", address or "no network", args.port)
    catalog = LiveCatalog()
    app = None
    try:
        try:
            app = _create_live_app(args, catalog, tracker, home, token_store)
        except (DatabaseUnavailableError, DatabaseTooNewError) as error:
            write_line(stream, str(error))
            return 1
        ready[0] = True
        show_addresses()
        return _serve_live(app, args)
    finally:
        if app is not None:
            app.state.database.close()
        catalog.close()
        _LOGGER.info("Stopped; logs are in %s", log_path)


def _remove_pin(home: Path, stream: TextIO) -> int:
    path = home / ONESHEET_FOLDER / "onesheet.db"
    try:
        connection = open_database(path)
    except (DatabaseUnavailableError, DatabaseTooNewError) as error:
        write_line(stream, str(error))
        return 1
    try:
        SettingsStore(connection).remove_pin()
    finally:
        connection.close()
    write_line(stream, PIN_REMOVED_MESSAGE)
    return 0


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
    if args.version:
        write_line(stream, package_version())
        return 0
    if args.remove_pin:
        return _remove_pin(home_folder, stream)
    environment = os.environ if env is None else env
    token_store = TokenStore(home_folder / ONESHEET_FOLDER, environment)
    return _run_live(args, token_store, stream, home_folder)


if __name__ == "__main__":
    raise SystemExit(main())
