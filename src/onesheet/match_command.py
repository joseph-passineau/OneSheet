"""Try matching one reported title against TMDB from the command line."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import timedelta
from typing import TextIO

from onesheet.matching import MatchResult, find_match
from onesheet.output import write_line
from onesheet.playback import ReportedTitle
from onesheet.titles import TitleKind
from onesheet.tmdb import POSTER_LANGUAGE, Catalog, TmdbCatalog, create_client
from onesheet.token_store import TOKEN_ENV

MISSING_TOKEN_MESSAGE = (
    f"Set the {TOKEN_ENV} environment variable to your TMDB API Read Access Token "
    "for one terminal session, then try again. See docs/engineering.md."
)


def build_parser() -> argparse.ArgumentParser:
    """Build the command line parser."""
    parser = argparse.ArgumentParser(
        prog="python -m onesheet.match_command",
        description="Try matching a reported title against TMDB.",
    )
    parser.add_argument("title", help="the title a player reported")
    parser.add_argument(
        "--kind",
        choices=tuple(kind.value for kind in TitleKind),
        help="movie or tv, when known",
    )
    parser.add_argument("--year", type=int, help="the year reported by the player")
    parser.add_argument("--minutes", type=int, help="the reported duration in minutes")
    return parser


def _candidate_line(name: str, kind: str, tmdb_id: int, year: int | None) -> str:
    year_text = f" ({year})" if year is not None else ""
    return f"  {name}{year_text} [{kind} {tmdb_id}]"


def _print_result(result: MatchResult, stdout: TextIO) -> None:
    if result.title is not None:
        title = result.title
        count = len(title.other_poster_paths) + (1 if title.poster_path else 0)
        write_line(stdout, f"Matched: {title.name} ({title.kind.value} {title.tmdb_id})")
        write_line(stdout, f"Posters: {count}")
    else:
        write_line(stdout, f"No match: {result.reason.value}")
        if result.error is not None:
            write_line(stdout, f"Error: {result.error}")
    write_line(stdout, "Candidates:")
    if result.candidates:
        for candidate in result.candidates:
            write_line(
                stdout,
                _candidate_line(
                    candidate.name, candidate.kind.value, candidate.tmdb_id, candidate.year
                ),
            )
    else:
        write_line(stdout, "  none")
    if result.suggestions:
        write_line(stdout, "Near matches:")
        for suggestion in result.suggestions:
            write_line(
                stdout,
                _candidate_line(
                    suggestion.name,
                    suggestion.kind.value,
                    suggestion.tmdb_id,
                    suggestion.year,
                ),
            )


def _run(
    args: argparse.Namespace,
    catalog: Catalog,
    stdout: TextIO,
) -> int:
    kind = TitleKind(args.kind) if args.kind is not None else None
    reported = ReportedTitle(name=args.title, kind=kind, year=args.year)
    duration = timedelta(minutes=args.minutes) if args.minutes is not None else None
    _print_result(find_match(reported, duration, catalog), stdout)
    return 0


def main(
    argv: Sequence[str] | None = None,
    stdout: TextIO | None = None,
    env: Mapping[str, str] | None = None,
) -> int:
    """Run the match command and return its exit code."""
    args = build_parser().parse_args(argv)
    stream = sys.stdout if stdout is None else stdout
    environment = os.environ if env is None else env
    token = environment.get(TOKEN_ENV)
    if not token:
        write_line(stream, MISSING_TOKEN_MESSAGE)
        return 1
    with create_client(token) as client:
        catalog = TmdbCatalog(client, POSTER_LANGUAGE)
        return _run(args, catalog, stream)


if __name__ == "__main__":
    raise SystemExit(main())
