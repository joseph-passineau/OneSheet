#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$HOME/.local/share/onesheet"
VERSIONS="$ROOT/versions"
CURRENT="$ROOT/current"
SERVICES_DIR="$HOME/.config/systemd/user"
AUTOSTART_FILE="$HOME/.config/labwc/autostart"
SYSCTL_FILE="/etc/sysctl.d/90-onesheet.conf"
SYSCTL_LINE="net.ipv4.ip_unprivileged_port_start=80"
AUTOSTART_START="# OneSheet kiosk start"
AUTOSTART_END="# OneSheet kiosk end"
LOG_DIR="$HOME/.onesheet/logs"
LOG_FILE="$LOG_DIR/install.log"
USER_NAME="${USER:-$(id -un)}"
CHANGED=0
RESTART_NEEDED=0

exec 3>&1
mkdir -p "$LOG_DIR"
chmod 700 "$HOME/.onesheet"
exec >>"$LOG_FILE" 2>&1

say() {
  printf '%s\n' "$*" >&3
}

on_exit() {
  local status=$?
  if [ "$status" -ne 0 ]; then
    printf 'OneSheet could not finish; the details are in %s.\n' "$LOG_FILE" >&3
  fi
}
trap on_exit EXIT

VERSION="$(cat "$SCRIPT_DIR/VERSION")"
VERSION_DIR="$VERSIONS/$VERSION"

install_packages() {
  local missing=()
  local package
  for package in python3-venv chromium; do
    if ! dpkg -s "$package" >/dev/null 2>&1; then
      missing+=("$package")
    fi
  done
  if [ "${#missing[@]}" -gt 0 ]; then
    sudo apt-get update -qq
    sudo apt-get install -y "${missing[@]}"
    CHANGED=1
  fi
  say "System packages are ready"
}

install_version() {
  if [ ! -f "$VERSION_DIR/complete" ]; then
    rm -rf "$VERSION_DIR"
    mkdir -p "$VERSIONS"
    python3 -m venv "$VERSION_DIR"
    local python="$VERSION_DIR/bin/python"
    local wheels="$SCRIPT_DIR/wheels"
    "$python" -m pip install --no-index --require-hashes --only-binary :all: \
      --no-deps --find-links "$wheels" -r "$SCRIPT_DIR/requirements.txt"
    local app_wheels=("$wheels"/onesheet-*.whl)
    if [ ! -e "${app_wheels[0]}" ]; then
      printf 'The OneSheet wheel for %s is missing.\n' "$VERSION" >&2
      return 1
    fi
    local app_hash
    read -r app_hash _ < <(sha256sum "${app_wheels[0]}")
    local app_requirements="$VERSION_DIR/app-requirements.txt"
    printf '%s --hash=sha256:%s\n' "${app_wheels[0]}" "$app_hash" > "$app_requirements"
    "$python" -m pip install --no-index --require-hashes --only-binary :all: \
      --no-deps -r "$app_requirements"
    rm -f "$app_requirements"
    if [ -f "$SCRIPT_DIR/onesheet-kiosk" ]; then
      cp "$SCRIPT_DIR/onesheet-kiosk" "$VERSION_DIR/onesheet-kiosk"
      chmod +x "$VERSION_DIR/onesheet-kiosk"
    fi
    local unit
    for unit in "$SCRIPT_DIR"/*.service; do
      [ -e "$unit" ] || continue
      cp "$unit" "$VERSION_DIR/"
    done
    if [ -f "$SCRIPT_DIR/uninstall" ]; then
      cp "$SCRIPT_DIR/uninstall" "$VERSION_DIR/uninstall"
      chmod +x "$VERSION_DIR/uninstall"
    fi
    {
      printf '%s\n' "$AUTOSTART_START"
      printf '"%s/current/onesheet-kiosk" &\n' "$ROOT"
      printf '%s\n' "$AUTOSTART_END"
    } > "$VERSION_DIR/autostart"
    CHANGED=1
  fi
  say "OneSheet ${VERSION} is installed"
}

check_version() {
  if [ ! -f "$VERSION_DIR/complete" ]; then
    local python="$VERSION_DIR/bin/python"
    local output
    if ! output="$("$python" -m onesheet --version 2>&1)"; then
      printf '%s\n' "$output" >&2
      return 1
    fi
    if ! "$python" -m onesheet.version "$VERSION" "$output"; then
      printf 'The new version says %s instead of %s.\n' "$output" "$VERSION" >&2
      return 1
    fi
    sync
    : > "$VERSION_DIR/complete"
    CHANGED=1
  fi
  say "Version ${VERSION} works"
}

set_port() {
  local current=""
  current="$(sudo cat "$SYSCTL_FILE" 2>/dev/null || true)"
  if [ "$current" != "$SYSCTL_LINE" ]; then
    printf '%s\n' "$SYSCTL_LINE" | sudo tee "$SYSCTL_FILE" >/dev/null
    sudo sysctl -p "$SYSCTL_FILE" >/dev/null
    CHANGED=1
  fi
  say "Port 80 is allowed for OneSheet"
}

install_user_files() {
  mkdir -p "$SERVICES_DIR"
  local reload=0 unit name
  for unit in "$VERSION_DIR"/*.service; do
    [ -e "$unit" ] || continue
    name="$(basename "$unit")"
    if [ ! -f "$SERVICES_DIR/$name" ] || ! cmp -s "$unit" "$SERVICES_DIR/$name"; then
      cp "$unit" "$SERVICES_DIR/$name"
      reload=1
      CHANGED=1
    fi
  done
  if [ -f "$VERSION_DIR/uninstall" ]; then
    if [ ! -f "$ROOT/uninstall" ] || ! cmp -s "$VERSION_DIR/uninstall" "$ROOT/uninstall"; then
      mkdir -p "$ROOT"
      cp "$VERSION_DIR/uninstall" "$ROOT/uninstall"
      chmod +x "$ROOT/uninstall"
      CHANGED=1
    fi
  fi
  if [ "$reload" -eq 1 ]; then
    systemctl --user daemon-reload
  fi
  if ! systemctl --user is-enabled --quiet onesheet.service; then
    systemctl --user enable onesheet.service
    CHANGED=1
  fi
}

enable_linger() {
  local linger=""
  linger="$(loginctl show-user "$USER_NAME" --property=Linger --value 2>/dev/null || true)"
  if [ "$linger" != "yes" ]; then
    sudo loginctl enable-linger "$USER_NAME"
    : > "$ROOT/linger-enabled"
    CHANGED=1
  fi
}

install_services() {
  install_user_files
  enable_linger
  say "The OneSheet services are installed"
}

disable_blanking() {
  if [ ! -f "$ROOT/blanking-state" ]; then
    local before=""
    before="$(sudo raspi-config nonint get_blanking)"
    printf '%s\n' "$before" > "$ROOT/blanking-state.new"
    sudo raspi-config nonint do_blanking 1
    mv "$ROOT/blanking-state.new" "$ROOT/blanking-state"
    CHANGED=1
  fi
  say "Screen blanking is off"
}

activate() {
  local target
  target="$(readlink "$CURRENT" 2>/dev/null || true)"
  if [ "$target" != "$VERSION_DIR" ]; then
    rm -f "$ROOT/current.new"
    ln -s "$VERSION_DIR" "$ROOT/current.new"
    mv -Tf "$ROOT/current.new" "$CURRENT"
    CHANGED=1
    RESTART_NEEDED=1
  fi
  if ! systemctl --user is-active --quiet onesheet.service; then
    RESTART_NEEDED=1
  fi
  if [ "$RESTART_NEEDED" -eq 1 ]; then
    systemctl --user restart onesheet.service
  fi
  local attempts="${ONESHEET_HEALTH_ATTEMPTS:-60}"
  local attempt=0 health="" health_version="" ready=0
  while [ "$attempt" -lt "$attempts" ]; do
    health="$(curl -fsS --max-time 2 http://127.0.0.1/api/health 2>/dev/null || true)"
    case "$health" in
      *'"ready":true'*)
        health_version="$(printf '%s' "$health" | sed -n 's/.*"version":"\([^"]*\)".*/\1/p')"
        if [ -n "$health_version" ] && "$VERSION_DIR/bin/python" -m onesheet.version "$VERSION" "$health_version"; then
          ready=1
          break
        fi
        ;;
    esac
    attempt=$((attempt + 1))
    if [ "$attempt" -lt "$attempts" ]; then
      sleep 1
    fi
  done
  if [ "$ready" -ne 1 ]; then
    printf 'OneSheet did not answer at /api/health.\n' >&2
    return 1
  fi
  say "OneSheet is running"
}

setup_full_screen() {
  local desired
  desired="$(mktemp)"
  if [ -f "$AUTOSTART_FILE" ]; then
    awk -v start="$AUTOSTART_START" -v end="$AUTOSTART_END" '
      $0 == start { inside = 1; next }
      $0 == end { inside = 0; next }
      !inside { print }
    ' "$AUTOSTART_FILE" > "$desired"
  fi
  cat "$VERSION_DIR/autostart" >> "$desired"
  mkdir -p "$(dirname "$AUTOSTART_FILE")"
  if [ ! -f "$AUTOSTART_FILE" ] || ! cmp -s "$desired" "$AUTOSTART_FILE"; then
    cp "$desired" "$AUTOSTART_FILE"
    CHANGED=1
  fi
  rm -f "$desired"
  say "The full screen starts with the desktop"
}

finish() {
  if [ "$CHANGED" -eq 0 ]; then
    say "Already up to date"
    return 0
  fi
  say "OneSheet is ready. Restart the Raspberry Pi to start the show."
  if ! { exec 4<>/dev/tty; } 2>/dev/null; then
    return 0
  fi
  printf 'Restart now? [y/N] ' >&4
  local answer=""
  read -r answer <&4 || answer=""
  exec 4>&-
  case "$answer" in
    y | Y | yes | YES) sudo reboot ;;
  esac
}

run_update() {
  install_version
  check_version
}

main() {
  if [ "${1:-}" = "--update" ]; then
    run_update
    return 0
  fi
  install_packages
  install_version
  check_version
  set_port
  install_services
  disable_blanking
  activate
  setup_full_screen
  finish
}

main "$@"
