"""Run the web service with a clean, quick stop."""

from __future__ import annotations

import asyncio
import contextlib
import socket
import sys
from collections.abc import Callable

import uvicorn
from fastapi import FastAPI

DEFAULT_PORT = 8080
GRACEFUL_SHUTDOWN_SECONDS = 2
EXIT_CODE_OK = 0
EXIT_CODE_FAILURE = 1
PORT_IN_USE_MESSAGE = "Port {port} is already in use. Choose another port with --port."


def port_is_free(host: str, port: int) -> bool:
    """Check whether a port can be bound, reusing Linux ports but not Windows ones."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform != "win32":
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind((host, port))
    except OSError:
        return False
    finally:
        sock.close()
    return True


def close_feeds(app: FastAPI) -> None:
    """End open live streams before waiting for the server to stop."""
    runner = getattr(app.state, "runner", None)
    if runner is not None:
        runner.close_feeds()


class Server(uvicorn.Server):
    """An Uvicorn server that closes live feeds before shutting down."""

    def __init__(self, config: uvicorn.Config, close: Callable[[], None]) -> None:
        super().__init__(config)
        self._close = close
        self.exit_code = EXIT_CODE_OK
        self.started_event = asyncio.Event()

    def fail(self, _error: BaseException) -> None:
        """Make the process stop with a failure exit code."""
        self.exit_code = EXIT_CODE_FAILURE
        self.should_exit = True

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        self.started_event.set()

    async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
        self._close()
        await super().shutdown(sockets)


def serve_until_stopped(server: Server) -> int:
    """Run the server, treating Ctrl+C as a normal stop."""
    with contextlib.suppress(KeyboardInterrupt):
        server.run()
    return server.exit_code


def create_server(app: FastAPI, host: str, port: int) -> Server:
    """Build the server for one application."""
    config = uvicorn.Config(
        app,
        host=host,
        port=port,
        access_log=False,
        proxy_headers=False,
        timeout_graceful_shutdown=GRACEFUL_SHUTDOWN_SECONDS,
        log_config=None,
    )
    server = Server(config, lambda: close_feeds(app))
    app.state.on_runner_failure = server.fail
    return server
