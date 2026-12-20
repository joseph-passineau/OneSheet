"""Entry point for the made-up Python command (flock) in the installer tests."""

from __future__ import annotations

import os
import sys

from fake_pi_kiosk import command_flock
from fake_pi_state import err, load_state, maybe_fail, record_call

HANDLERS = {"flock": command_flock}


def main() -> None:
    if os.name == "nt":
        for stream in (sys.stdout, sys.stderr):
            reconfigure = getattr(stream, "reconfigure", None)
            if reconfigure is not None:
                reconfigure(newline="\n")
    name = sys.argv[1]
    args = sys.argv[2:]
    record_call(name, args)
    state = load_state()
    maybe_fail(state, name, args)
    handler = HANDLERS.get(name)
    if handler is None:
        err(f"unexpected fake command {name}")
        raise SystemExit(127)
    handler(state, args)


if __name__ == "__main__":
    main()
