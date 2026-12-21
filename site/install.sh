#!/usr/bin/env bash
set -euo pipefail
GUIDE_URL="https://joseph-passineau.github.io/OneSheet/"
RELEASES_URL="https://github.com/joseph-passineau/OneSheet/releases"
MIN_FREE_KB=1048576
WORK=""
refuse() { printf '%s\n' "$1" >&2; exit 1; }
supported() {
  [ "$(uname -m)" = "aarch64" ] || return 1
  local release
  release="$(cat /etc/os-release 2>/dev/null || true)"
  grep -q '^ID=debian$' <<< "$release" || return 1
  grep -Eq '^(VERSION_ID="?13"?|VERSION_CODENAME="?trixie"?)$' <<< "$release"
}
main() {
  local requested="" base log name sha available status=0
  if [ "${1:-}" = "--version" ] && [ "$#" -eq 2 ]; then requested="$2"; shift 2; fi
  [ "$#" -eq 0 ] || refuse "Use: install.sh --version 1.0.0-rc1"
  if ! supported || ! command -v labwc >/dev/null 2>&1; then
    refuse "OneSheet needs Raspberry Pi OS (64-bit) with desktop. See the guide: $GUIDE_URL"
  fi
  if [ "$(id -u)" = "0" ]; then
    refuse "Run this command without sudo. It will ask for the password if needed."
  fi
  available="$(df -Pk "$HOME" | awk 'NR==2 {print $4}')"
  if [ "${available:-0}" -lt "$MIN_FREE_KB" ]; then
    refuse "Not enough space on the card. Free at least 1 GB, then try again."
  fi
  base="$RELEASES_URL/latest/download"
  [ -z "$requested" ] || base="$RELEASES_URL/download/v${requested#v}"
  WORK="$(mktemp -d)"
  trap 'rm -rf "$WORK"' EXIT
  curl -fsSL --max-time 30 "$base/release.json" -o "$WORK/release.json" || status=$?
  [ "$status" -ne 22 ] || refuse "This version can't be downloaded. Try again later."
  [ "$status" -eq 0 ] || refuse "The internet can't be reached. Check the Wi-Fi, then try again."
  if ! read -r name sha < <(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["name"], d["sha256"])' "$WORK/release.json"); then
    refuse "The release information is damaged. Try again."
  fi
  log="$HOME/.onesheet/logs/install.log"; mkdir -p "$(dirname "$log")"
  curl -fsSL --max-time 600 "$base/$name" -o "$WORK/$name" 2>>"$log" || status=$?
  [ "$status" -ne 22 ] || refuse "This version can't be downloaded. Try again later."
  if [ "$status" -ne 0 ]; then
    printf 'The download could not finish; try again, and the details are in %s.\n' "$log" >&2
    return 1
  fi
  if ! printf '%s  %s\n' "$sha" "$WORK/$name" | sha256sum -c - >>"$log" 2>&1; then
    printf 'The download was damaged; try again, and the details are in %s.\n' "$log" >&2
    return 1
  fi
  if ! tar -xzf "$WORK/$name" -C "$WORK" >>"$log" 2>&1; then
    printf 'The download could not be opened; try again, and the details are in %s.\n' "$log" >&2
    return 1
  fi
  bash "$WORK/setup.sh"
}
main "$@"
