"""Write command line output to a given text stream."""

from __future__ import annotations

from typing import TextIO


def write_line(stream: TextIO, text: str) -> None:
    """Write one line to the given text stream."""
    stream.write(f"{text}\n")
    stream.flush()
