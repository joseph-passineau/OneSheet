"""Made-up release archives and version files for the updater tests."""

from __future__ import annotations

import io
import tarfile

OLD = "1.0.0"
NEW = "1.1.0"
OLD_KIOSK = b"old kiosk\n"
NEW_KIOSK = b"new kiosk\n"
OLD_SERVICE = b"old service\n"
NEW_SERVICE = b"new service\n"
OLD_UNINSTALL = b"#!/bin/sh\n# old uninstall\n"
NEW_UNINSTALL = b"#!/bin/sh\n# new uninstall\n"
OLD_AUTOSTART = b"# OneSheet kiosk start\nold autostart\n# OneSheet kiosk end\n"
NEW_AUTOSTART = b"# OneSheet kiosk start\nnew autostart\n# OneSheet kiosk end\n"

SETUP_SCRIPT = """#!/usr/bin/env bash
set -euo pipefail
if [ "${1:-}" != "--update" ]; then
  echo "the updater must pass --update" >&2
  exit 9
fi
folder="$(cd "$(dirname "$0")" && pwd)"
version="$(cat "$folder/VERSION")"
dest="$HOME/.local/share/onesheet/versions/$version"
mkdir -p "$dest"
cp "$folder/onesheet-kiosk" "$folder/onesheet.service" "$folder/onesheet-update.service" \
  "$folder/uninstall" "$folder/autostart" "$dest/"
printf '%s' "$version" > "$HOME/.setup-called"
: > "$dest/complete"
"""


def make_archive(
    version: str = NEW,
    kiosk: bytes = NEW_KIOSK,
    service: bytes = NEW_SERVICE,
    uninstall: bytes = NEW_UNINSTALL,
    autostart: bytes = NEW_AUTOSTART,
) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, data in [
            ("VERSION", f"{version}\n".encode()),
            ("setup.sh", SETUP_SCRIPT.encode()),
            ("onesheet-kiosk", kiosk),
            ("onesheet.service", service),
            ("onesheet-update.service", service),
            ("uninstall", uninstall),
            ("autostart", autostart),
        ]:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o755
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()
