"""The health route used by the installer, the updater and pages."""

from __future__ import annotations

from fastapi import FastAPI
from pydantic import BaseModel

from onesheet.runner import Runner


class HealthView(BaseModel):
    version: str
    playing: bool
    ready: bool


def register_health_route(app: FastAPI, version: str, runner: Runner) -> None:
    """Register GET /api/health without any title or player name."""

    @app.get("/api/health")
    async def api_health() -> HealthView:
        return HealthView(
            version=version,
            playing=runner.playing,
            ready=runner.published.is_set(),
        )
