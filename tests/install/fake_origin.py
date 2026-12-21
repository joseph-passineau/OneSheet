"""Fake GitHub, TMDB and images served over HTTPS inside the ARM test container."""

from __future__ import annotations

import argparse
import json
import logging
import ssl
import struct
import sys
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

_LOGGER = logging.getLogger("onesheet.fake-origin")
MOVIE_ID = 11
POSTER_WIDTH = 1000
POSTER_HEIGHT = 1500
POSTER_BACKGROUND = (0x53, 0x2B, 0x66)
POSTER_GOLD = (0xF5, 0xD3, 0x6A)
POSTER_SCALE = 20
POSTER_GAP = 20
POSTER_FONT = {
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
}
ResponseData = tuple[int, bytes, str]


def _paint(rows: list[bytearray], x: int, y: int, width: int, height: int) -> None:
    span = bytes(POSTER_GOLD) * width
    for row_index in range(y, y + height):
        rows[row_index][x * 3 : (x + width) * 3] = span


def _paint_text(rows: list[bytearray], text: str, top: int) -> None:
    char_width = 5 * POSTER_SCALE
    line_width = len(text) * char_width + (len(text) - 1) * POSTER_GAP
    x = (POSTER_WIDTH - line_width) // 2
    for char in text:
        for row_index, bits in enumerate(POSTER_FONT[char]):
            for column_index, bit in enumerate(bits):
                if bit == "1":
                    _paint(
                        rows,
                        x + column_index * POSTER_SCALE,
                        top + row_index * POSTER_SCALE,
                        POSTER_SCALE,
                        POSTER_SCALE,
                    )
        x += char_width + POSTER_GAP


def _png_chunk(kind: bytes, payload: bytes) -> bytes:
    return (
        struct.pack(">I", len(payload))
        + kind
        + payload
        + struct.pack(">I", zlib.crc32(kind + payload))
    )


def _make_poster_png() -> bytes:
    background = bytes(POSTER_BACKGROUND) * POSTER_WIDTH
    rows = [bytearray(background) for _ in range(POSTER_HEIGHT)]
    border = 12
    _paint(rows, 80, 80, 840, border)
    _paint(rows, 80, 1408, 840, border)
    _paint(rows, 80, 80, border, 1340)
    _paint(rows, 908, 80, border, 1340)
    _paint_text(rows, "PAPER", 580)
    _paint_text(rows, "FOXES", 760)
    raw = b"".join(b"\x00" + bytes(row) for row in rows)
    header = struct.pack(">IIBBBBB", POSTER_WIDTH, POSTER_HEIGHT, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(raw))
        + _png_chunk(b"IEND", b"")
    )


POSTER_PNG = _make_poster_png()


class Origin:
    def __init__(
        self,
        releases: Path,
        latest_file: Path,
        release_url: str,
        releases_api_url: str,
    ) -> None:
        self.releases = releases
        self.latest_file = latest_file
        release_path = urlparse(release_url).path
        prefix, separator, _tail = release_path.partition("/latest/download/")
        if not separator:
            raise ValueError("The release URL must contain /latest/download/.")
        self.releases_prefix = prefix
        self.releases_api_path = urlparse(releases_api_url).path

    def latest_version(self) -> str:
        return self.latest_file.read_text(encoding="utf-8").strip()

    def release_file(self, version: str, name: str) -> bytes | None:
        path = self.releases / version / name
        return path.read_bytes() if path.is_file() else None


def _movie_details() -> dict[str, Any]:
    return {
        "id": MOVIE_ID,
        "title": "Paper Foxes",
        "original_title": "Paper Foxes",
        "overview": "A made-up film for the installer test.",
        "release_date": "2025-05-01",
        "runtime": 95,
        "poster_path": "/poster.png",
        "images": {
            "posters": [
                {
                    "file_path": "/poster.png",
                    "iso_639_1": None,
                    "vote_average": 9.0,
                    "width": 1000,
                    "height": 1500,
                }
            ]
        },
        "release_dates": {
            "results": [
                {
                    "iso_3166_1": "CA",
                    "release_dates": [
                        {
                            "type": 3,
                            "certification": "PG",
                            "release_date": "2025-05-01T00:00:00.000Z",
                        }
                    ],
                }
            ]
        },
    }


def _json_response(body: object) -> ResponseData:
    return 200, json.dumps(body).encode("utf-8"), "application/json"


def _release_data(origin: Origin, version: str, name: str) -> ResponseData:
    data = origin.release_file(version, name)
    if data is None:
        return 404, b"not found", "text/plain"
    content = "application/json" if name.endswith(".json") else "application/gzip"
    return 200, data, content


def _github_response(origin: Origin, path: str) -> ResponseData | None:
    latest_prefix = f"{origin.releases_prefix}/latest/download/"
    if path.startswith(latest_prefix):
        name = path.rsplit("/", 1)[-1]
        return _release_data(origin, origin.latest_version(), name)
    download_prefix = f"{origin.releases_prefix}/download/v"
    if path.startswith(download_prefix):
        version, separator, name = path.removeprefix(download_prefix).partition("/")
        if separator:
            return _release_data(origin, version, name)
    if path == origin.releases_api_path:
        version = origin.latest_version()
        return _json_response(
            {
                "tag_name": f"v{version}",
                "body": "A made-up release note.\nPlain text only.",
                "prerelease": False,
            }
        )
    return None


def _tmdb_response(path: str) -> ResponseData | None:
    if path == "/3/authentication":
        return _json_response({"success": True})
    if path.startswith("/3/movie/"):
        return _json_response(_movie_details())
    if path.startswith(("/3/discover/", "/3/search/")):
        return _json_response({"results": []})
    if path.startswith("/t/p/"):
        return 200, POSTER_PNG, "image/png"
    return None


def response_for(origin: Origin, path: str) -> ResponseData:
    answer = _github_response(origin, path)
    if answer is None:
        answer = _tmdb_response(path)
    return answer if answer is not None else (404, b"not found", "text/plain")


def make_handler(origin: Origin) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            _LOGGER.info("%s - %s", self.address_string(), format % args)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            status, body, content_type = response_for(origin, path)
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cert", type=Path, required=True)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--releases", type=Path, required=True)
    parser.add_argument("--latest-file", type=Path, required=True)
    parser.add_argument("--release-url", required=True)
    parser.add_argument("--releases-api-url", required=True)
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        stream=sys.stderr,
    )
    origin = Origin(args.releases, args.latest_file, args.release_url, args.releases_api_url)
    server = ThreadingHTTPServer(("0.0.0.0", 443), make_handler(origin))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(str(args.cert), str(args.key))
    server.socket = context.wrap_socket(server.socket, server_side=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
