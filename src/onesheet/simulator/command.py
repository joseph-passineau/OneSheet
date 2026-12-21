"""Command line interface for the simulator."""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from datetime import timedelta
from pathlib import Path
from typing import TextIO

import httpx

from onesheet.cast.entries import Entry
from onesheet.display_content import Timing
from onesheet.engine import Engine
from onesheet.match_command import MISSING_TOKEN_MESSAGE
from onesheet.output import write_line
from onesheet.probe.recording import RecordingReadError, read_recording
from onesheet.runner import Clock
from onesheet.simulator.catalog import SimulatorCatalog
from onesheet.simulator.key import SimulatorTokenStore, check_simulator_key
from onesheet.simulator.network import SimulatedNetwork
from onesheet.simulator.offline import (
    offline_transport,
    simulator_display_poster_url,
    simulator_poster_url,
    simulator_real_poster_url,
)
from onesheet.simulator.posters import SimulatorPosterStore
from onesheet.simulator.routes import add_simulator_routes
from onesheet.simulator.seed import seed_simulator, seed_simulator_players
from onesheet.simulator.source import SimulatedSource
from onesheet.system_time import local_clock
from onesheet.tmdb import POSTER_LANGUAGE, TmdbCatalog, create_client, create_image_client
from onesheet.token_store import TOKEN_ENV
from onesheet.web.address import find_network_address
from onesheet.web.app import ServiceCatalog, create_app
from onesheet.web.app_options import WebOptions
from onesheet.web.server import (
    DEFAULT_PORT,
    PORT_IN_USE_MESSAGE,
    create_server,
    port_is_free,
    serve_until_stopped,
)
from onesheet.web.view_parts import PosterUrl

DEFAULT_HOST = "127.0.0.1"
LAN_HOST = "0.0.0.0"
LOCAL_ADDRESS = "127.0.0.1"
RECORDING_READ_ERROR = "Could not read the recording: {path}"


def simulator_timing(fast: bool) -> Timing:
    """Return normal timings, or the shortened ones for --fast."""
    if not fast:
        return Timing()
    return Timing(
        first_minute=timedelta(seconds=5),
        play_minimum=timedelta(seconds=10),
        absence_limit=timedelta(seconds=30),
        minute=timedelta(seconds=1),
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the command line parser."""
    parser = argparse.ArgumentParser(
        prog="python -m onesheet.simulator",
        description="Run OneSheet on this PC with simulated players.",
    )
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument(
        "--lan",
        action="store_true",
        help="listen on the home network so a phone can try the companion",
    )
    parser.add_argument(
        "--real-titles",
        action="store_true",
        help="use TMDB for search and posters",
    )
    parser.add_argument(
        "--recording",
        type=Path,
        metavar="FILE",
        help="replay a probe recording instead of scenarios",
    )
    parser.add_argument(
        "--empty",
        action="store_true",
        help="start with no history or lists",
    )
    parser.add_argument(
        "--setup",
        action="store_true",
        help="start as a first start, with no key, no player choice and made-up players",
    )
    parser.add_argument(
        "--fast",
        action="store_true",
        help="shorten the first minute, history and protection minutes",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="make every TMDB and poster image request fail",
    )
    return parser


def _load_recording(path: Path) -> list[Entry] | None:
    try:
        return read_recording(path)
    except (OSError, RecordingReadError):
        return None


def _choose_catalog(
    args: argparse.Namespace,
    environment: Mapping[str, str],
    stream: TextIO,
    stack: ExitStack,
) -> tuple[ServiceCatalog, PosterUrl, httpx.Client | None] | None:
    if not args.real_titles:
        image_client = create_image_client(transport=offline_transport()) if args.offline else None
        return SimulatorCatalog(), simulator_poster_url, image_client
    token = environment.get(TOKEN_ENV)
    if not token:
        write_line(stream, MISSING_TOKEN_MESSAGE)
        return None
    transport = offline_transport() if args.offline else None
    client = stack.enter_context(create_client(token, transport=transport))
    image_client = create_image_client(transport=offline_transport()) if args.offline else None
    return TmdbCatalog(client, POSTER_LANGUAGE), simulator_real_poster_url, image_client


def _run(args: argparse.Namespace, environment: Mapping[str, str], stream: TextIO) -> int:
    clock: Clock = local_clock
    with ExitStack() as stack:
        chosen = _choose_catalog(args, environment, stream, stack)
        if chosen is None:
            return 1
        catalog, poster_url, image_client = chosen
        poster_folder = Path(
            stack.enter_context(
                tempfile.TemporaryDirectory(
                    prefix="onesheet-simulator-", ignore_cleanup_errors=True
                )
            )
        )
        recording_entries = None
        if args.recording is not None:
            recording_entries = _load_recording(args.recording)
            if recording_entries is None:
                write_line(stream, RECORDING_READ_ERROR.format(path=args.recording))
                return 1
        host = LAN_HOST if args.lan else DEFAULT_HOST
        if not port_is_free(host, args.port):
            write_line(stream, PORT_IN_USE_MESSAGE.format(port=args.port))
            return 1
        network = SimulatedNetwork(find_network_address if args.lan else (lambda: LOCAL_ADDRESS))
        token_store = SimulatorTokenStore(
            environment if args.real_titles and not args.setup else {}
        )
        timing = simulator_timing(args.fast)
        app = create_app(
            Engine(timing=timing),
            catalog,
            clock,
            poster_url,
            WebOptions(
                port=args.port,
                address_tracker=network.tracker,
                timing=timing,
                poster_folder=poster_folder,
                poster_store=SimulatorPosterStore(poster_folder),
                image_client=image_client,
                display_poster_url=simulator_display_poster_url,
                token_store=token_store,
                check_key=check_simulator_key,
            ),
        )
        if args.offline:
            app.state.owns_image_client = True
        seed_simulator(
            app.state.database,
            clock(),
            real_titles=args.real_titles,
            empty=args.empty,
            setup=args.setup,
        )
        if args.setup:
            seed_simulator_players(app.state.engine, clock())
        source = SimulatedSource(app.state.runner.record, clock, app.state.runner.ready)
        add_simulator_routes(app, source, fast=args.fast, network=network)
        server = create_server(app, host, args.port)
        with source:
            if recording_entries is not None:
                source.play_recording(recording_entries)
            write_line(stream, f"Simulator: http://127.0.0.1:{args.port}/simulator")
            return serve_until_stopped(server)


def main(
    argv: Sequence[str] | None = None,
    env: Mapping[str, str] | None = None,
    stdout: TextIO | None = None,
) -> int:
    """Run the simulator command and return its exit code."""
    args = build_parser().parse_args(argv)
    stream = sys.stdout if stdout is None else stdout
    environment = os.environ if env is None else env
    return _run(args, environment, stream)


if __name__ == "__main__":
    raise SystemExit(main())
