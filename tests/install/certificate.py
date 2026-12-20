"""Make the test certificate for the made-up GitHub and TMDB inside the ARM container."""

from __future__ import annotations

import subprocess
from pathlib import Path

HOSTS = (
    "github.com",
    "api.github.com",
    "api.themoviedb.org",
    "image.tmdb.org",
    "joseph-passineau.github.io",
)
CERT_NAMES = ",".join(f"DNS:{name}" for name in HOSTS)


def make_certificate(folder: Path) -> tuple[Path, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    key = folder / "origin.key"
    cert = folder / "origin.crt"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            str(key),
            "-out",
            str(cert),
            "-days",
            "2",
            "-subj",
            "/CN=github.com",
            "-addext",
            f"subjectAltName={CERT_NAMES}",
        ],
        check=True,
        capture_output=True,
    )
    return cert, key
