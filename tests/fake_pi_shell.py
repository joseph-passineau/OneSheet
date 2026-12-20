"""Fast shell commands for the made-up Raspberry Pi used by the installer tests."""

from __future__ import annotations

import shutil
from pathlib import Path

from fake_pi_wrappers import PYTHON_COMMANDS, VERSION_COMPARE, WRAPPERS

VENV_TEMPLATE = (
    r"""#!/bin/bash
. "$FAKE_PI_LIB"
start_command venv_python "$@"
if [ "${1:-}" = "-m" ] && [ "${2:-}" = "pip" ]; then
  line=""
  for arg in "$@"; do
    if [ -n "$line" ]; then line="$line"$'\t'"$arg"; else line="$arg"; fi
  done
  printf '%s\n' "$line" >> "$FAKE_PI_DATA/pip_calls"
  exit 0
fi
if [ "${1:-}" = "-m" ] && [ "${2:-}" = "onesheet.version" ]; then
"""
    + VERSION_COMPARE
    + r"""fi
if [ "${1:-}" = "-m" ] && [ "${2:-}" = "onesheet" ]; then
  for arg in "$@"; do
    if [ "$arg" = "--version" ]; then
      if [ "$(fake_value version_fail 0)" = "1" ]; then
        printf 'made-up failure starting the new version\n' >&2
        exit 1
      fi
      printf '%s\n' "$(fake_value version_output '')"
      exit 0
    fi
  done
fi
printf 'venv python: unexpected %s\n' "$*" >&2
exit 1
"""
)

LIBRARY = r"""start_command() {
  local name="$1"; shift
  local line="$name" arg
  for arg in "$@"; do line="$line"$'\t'"$arg"; done
  printf '%s\n' "$line" >> "$FAKE_PI_CALLS"
  maybe_fail "$name" "$@"
}
maybe_fail() {
  local name="$1"; shift
  local file="$FAKE_PI_DATA/fail_next"
  [ -f "$file" ] || return 0
  local joined=" $* " line cmd rest contains code n=0
  while IFS= read -r line; do
    n=$((n + 1))
    cmd="${line%%|*}"
    rest="${line#*|}"
    contains="${rest%%|*}"
    code="${rest#*|}"
    [ "$cmd" = "$name" ] || continue
    local ok=1 part
    local IFS=';'
    for part in $contains; do
      [ -n "$part" ] || continue
      case "$joined" in
        *"$part"*) ;;
        *) ok=0 ;;
      esac
    done
    if [ "$ok" -eq 1 ]; then
      "$REAL_SED" -i "${n}d" "$file"
      printf 'made-up failure in %s\n' "$name" >&2
      exit "${code:-1}"
    fi
  done < "$file"
  return 0
}
fake_value() {
  local value=""
  if [ -f "$FAKE_PI_DATA/$1" ]; then
    IFS= read -r value < "$FAKE_PI_DATA/$1" || true
  else
    value="$2"
  fi
  printf '%s' "$value"
}
curl_output() {
  if [ -n "$output" ]; then
    "$REAL_CAT" "$1" > "$output"
  else
    "$REAL_CAT" "$1"
  fi
}
SWAYIDLE_LINE="swayidle -w timeout 600 "
SWAYIDLE_LINE="$SWAYIDLE_LINE'wlopm --off \\*' resume 'wlopm --on \\*' &"
PORT_SED='s/.*--port[[:space:]]*\([0-9][0-9]*\).*/\1/p'
"""


def real_tools(bash_exe: str) -> dict[str, str]:
    base = Path(bash_exe).parent
    tools: dict[str, str] = {}
    for name in ("cat", "sleep", "tr", "tee", "sed", "rm", "mv"):
        found = next((path for path in (base / name, base / f"{name}.exe") if path.exists()), None)
        if found is None:
            which = shutil.which(name)
            found = Path(which) if which else Path(name)
        tools[f"REAL_{name.upper()}"] = found.as_posix()
    return tools


def write_commands(fake_bin: Path, executable: str, script: str) -> None:
    library = fake_bin / "fake_pi_lib.sh"
    library.write_text(LIBRARY, encoding="utf-8", newline="\n")
    template = fake_bin / "fake_pi_venv_python.sh"
    template.write_text(VENV_TEMPLATE, encoding="utf-8", newline="\n")
    template.chmod(0o755)
    for name, body in WRAPPERS.items():
        path = fake_bin / name
        path.write_text(
            '#!/bin/bash\n. "$FAKE_PI_LIB"\n' + body,
            encoding="utf-8",
            newline="\n",
        )
        path.chmod(0o755)
    for name in PYTHON_COMMANDS:
        path = fake_bin / name
        path.write_text(
            f'#!/bin/sh\nexec "{executable}" "{script}" "{name}" "$@"\n',
            encoding="utf-8",
            newline="\n",
        )
        path.chmod(0o755)
