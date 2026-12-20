"""The simulator page and its start button route."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from onesheet.simulator.scenarios import SCENARIO_BY_ID, SCENARIOS

SIMULATOR_FOLDER = Path(__file__).parent
SIMULATOR_TEMPLATES = SIMULATOR_FOLDER / "templates"
SIMULATOR_STATIC = SIMULATOR_FOLDER / "static"
SIMULATOR_POSTERS = SIMULATOR_FOLDER / "posters"
NO_CONTENT = 204
NOT_FOUND = 404


class StartRequest(BaseModel):
    scenario: str


class NetworkRequest(BaseModel):
    online: bool


class ScenarioPlayer(Protocol):
    def play_scenario(self, scenario_id: str) -> None: ...


class NetworkControl(Protocol):
    def set_online(self, online: bool) -> None: ...


def add_simulator_routes(
    app: FastAPI,
    source: ScenarioPlayer,
    fast: bool = False,
    network: NetworkControl | None = None,
) -> None:
    """Add the simulator page, its start route, and its static files."""
    app.mount("/simulator/static", StaticFiles(directory=str(SIMULATOR_STATIC)))
    app.mount("/simulator/posters", StaticFiles(directory=str(SIMULATOR_POSTERS)))
    templates = Jinja2Templates(directory=str(SIMULATOR_TEMPLATES))

    @app.get("/simulator", response_class=HTMLResponse)
    def simulator_page(request: Request) -> Response:
        scenarios = [{"id": item.id, "label": item.label} for item in SCENARIOS]
        return templates.TemplateResponse(
            request, "simulator.html", {"scenarios": scenarios, "fast": fast}
        )

    @app.post("/simulator/start", status_code=NO_CONTENT)
    def simulator_start(body: StartRequest) -> Response:
        if body.scenario not in SCENARIO_BY_ID:
            raise HTTPException(status_code=NOT_FOUND, detail="Unknown scenario.")
        source.play_scenario(body.scenario)
        return Response(status_code=NO_CONTENT)

    @app.post("/simulator/network", status_code=NO_CONTENT)
    def simulator_network(body: NetworkRequest) -> Response:
        if network is None:
            raise HTTPException(status_code=NOT_FOUND, detail="Network control is not available.")
        network.set_online(body.online)
        runner = getattr(app.state, "runner", None)
        if runner is not None:
            runner.notify_change()
        return Response(status_code=NO_CONTENT)
