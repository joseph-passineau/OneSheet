"""Treat the simulator's made-up posters as stored on the device."""

from __future__ import annotations

import re
from pathlib import Path

from onesheet.poster_store import PosterStore

SIMULATOR_POSTERS = Path(__file__).parent / "posters"
SVG_NAME = re.compile(r"^[A-Za-z0-9_-]+\.svg$")


class SimulatorPosterStore(PosterStore):
    """A poster store where the simulator's own SVG files count as stored."""

    def has(self, path: str) -> bool:
        if path.lower().endswith(".svg"):
            name = path[1:] if path.startswith("/") else path
            return bool(SVG_NAME.fullmatch(name)) and (SIMULATOR_POSTERS / name).is_file()
        return super().has(path)
