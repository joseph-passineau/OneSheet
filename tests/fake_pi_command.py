"""Entry point for the made-up Raspberry Pi commands in the installer tests."""

from __future__ import annotations

import os
import sys
from typing import Any

from fake_pi_actions import (
    command_apt_get,
    command_cat,
    command_curl,
    command_df,
    command_dpkg,
    command_id,
    command_ln,
    command_loginctl,
    command_python3,
    command_raspi_config,
    command_readlink,
    command_reboot,
    command_rm,
    command_sha256sum,
    command_sync,
    command_systemctl,
    command_tee,
    command_uname,
    command_venv_python,
)
from fake_pi_kiosk import command_chromium, command_flock, command_sleep
from fake_pi_state import err, load_state, maybe_fail, save_state


def command_sysctl(_state: dict[str, Any], _args: list[str]) -> None:
    return


HANDLERS = {
    "uname": command_uname,
    "id": command_id,
    "cat": command_cat,
    "df": command_df,
    "curl": command_curl,
    "sha256sum": command_sha256sum,
    "dpkg": command_dpkg,
    "apt-get": command_apt_get,
    "tee": command_tee,
    "sysctl": command_sysctl,
    "loginctl": command_loginctl,
    "systemctl": command_systemctl,
    "raspi-config": command_raspi_config,
    "ln": command_ln,
    "readlink": command_readlink,
    "rm": command_rm,
    "reboot": command_reboot,
    "python3": command_python3,
    "venv_python": command_venv_python,
    "chromium": command_chromium,
    "flock": command_flock,
    "sleep": command_sleep,
    "sync": command_sync,
}


def main() -> None:
    if os.name == "nt":
        for stream in (sys.stdout, sys.stderr):
            reconfigure = getattr(stream, "reconfigure", None)
            if reconfigure is not None:
                reconfigure(newline="\n")
    name = sys.argv[1]
    args = sys.argv[2:]
    state = load_state()
    state.setdefault("calls", []).append([name, *args])
    save_state(state)
    maybe_fail(state, name, args)
    handler = HANDLERS.get(name)
    if handler is None:
        err(f"unexpected fake command {name}")
        raise SystemExit(127)
    handler(state, args)


if __name__ == "__main__":
    main()
