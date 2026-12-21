"""Shell wrapper bodies for the made-up Raspberry Pi commands in the tests."""

from __future__ import annotations

VERSION_COMPARE = r"""  a="$(printf '%s' "${3:-}" | "$REAL_TR" -d '-')"
  b="$(printf '%s' "${4:-}" | "$REAL_TR" -d '-')"
  [ "$a" = "$b" ] && exit 0
  exit 1
"""

WRAPPERS = {
    "uname": r"""start_command uname "$@"
printf '%s\n' "$(fake_value machine aarch64)"
""",
    "id": r"""start_command id "$@"
uid="$(fake_value uid 1000)"
user="$(fake_value user pi)"
case " $* " in
  *" -un "*) printf '%s\n' "$user" ;;
  *" -u "*) printf '%s\n' "$uid" ;;
  *) printf 'uid=%s(%s)\n' "$uid" "$user" ;;
esac
""",
    "df": r"""start_command df "$@"
printf 'Filesystem 1024-blocks Used Available Capacity Mounted on\n'
printf '/dev/root 30000000 1000000 %s 50%% /\n' "$(fake_value free_kb 2000000)"
""",
    "cat": r"""start_command cat "$@"
case "${1:-}" in
  *os-release) "$REAL_CAT" "$FAKE_PI_DATA/os_release" ;;
  *90-onesheet.conf)
    if [ -f "$FAKE_PI_DATA/sysctl" ]; then "$REAL_CAT" "$FAKE_PI_DATA/sysctl"; else exit 1; fi
    ;;
  *) "$REAL_CAT" "$@" ;;
esac
""",
    "sleep": r"""start_command sleep "$@"
delay="$(fake_value sleep_delay 0)"
case "$delay" in
  ""|0|0.0|0.00) ;;
  *) "$REAL_SLEEP" "$delay" ;;
esac
""",
    "sync": r"""start_command sync "$@"
""",
    "dpkg": r"""start_command dpkg "$@"
if [ "${1:-}" = "-s" ] && [ -f "$FAKE_PI_DATA/package_${2:-}" ]; then exit 0; fi
exit 1
""",
    "apt-get": r"""start_command apt-get "$@"
installing=0
for arg in "$@"; do
  if [ "$arg" = "install" ]; then installing=1; continue; fi
  if [ "$installing" -eq 1 ]; then
    case "$arg" in
      -*) ;;
      *) : > "$FAKE_PI_DATA/package_$arg" ;;
    esac
  fi
done
if [ "$installing" -eq 1 ]; then printf 'Setting up made-up packages\n'; fi
""",
    "tee": r"""start_command tee "$@"
last="${!#}"
case "$last" in
  *90-onesheet.conf) "$REAL_CAT" > "$FAKE_PI_DATA/sysctl" ;;
  *) "$REAL_TEE" "$@" ;;
esac
""",
    "sysctl": r"""start_command sysctl "$@"
""",
    "loginctl": r"""start_command loginctl "$@"
case "${1:-}" in
  show-user)
    shift
    user=""; property=""; value=0
    for arg in "$@"; do
      case "$arg" in
        --property=*) property="${arg#--property=}" ;;
        --value) value=1 ;;
        -*) printf 'loginctl: unknown option %s\n' "$arg" >&2; exit 1 ;;
        *) user="$arg" ;;
      esac
    done
    if [ "$user" != "$(fake_value user pi)" ] || [ "$property" != "Linger" ]; then
      printf 'loginctl: invalid show-user arguments\n' >&2
      exit 1
    fi
    if [ "$(fake_value linger 0)" = "1" ]; then answer=yes; else answer=no; fi
    if [ "$value" -eq 1 ]; then printf '%s\n' "$answer"; else printf 'Linger=%s\n' "$answer"; fi
    ;;
  enable-linger|disable-linger)
    if [ -n "${2:-}" ] && [ "${2:-}" != "$(fake_value user pi)" ]; then
      printf 'loginctl: no such user %s\n' "$2" >&2
      exit 1
    fi
    enabled=1; [ "${1:-}" = "enable-linger" ] || enabled=0
    printf '%s\n' "$enabled" > "$FAKE_PI_DATA/linger"
    ;;
  *)
    printf 'loginctl: unknown command "%s"\n' "${1:-}" >&2
    exit 1
    ;;
esac
""",
    "systemctl": r"""start_command systemctl "$@"
enabled="$(fake_value systemd_enabled 0)"
active="$(fake_value systemd_active 0)"
is_enabled=0; is_active=0; do_enable=0; do_disable=0; do_restart=0; do_stop=0; do_now=0
for arg in "$@"; do
  case "$arg" in
    daemon-reload) exit 0 ;;
    is-enabled) is_enabled=1 ;;
    is-active) is_active=1 ;;
    enable) do_enable=1 ;;
    disable) do_disable=1 ;;
    restart) do_restart=1 ;;
    stop|inactive) do_stop=1 ;;
    --now) do_now=1 ;;
  esac
done
if [ "$is_enabled" -eq 1 ]; then [ "$enabled" = "1" ] && exit 0 || exit 1; fi
if [ "$is_active" -eq 1 ]; then [ "$active" = "1" ] && exit 0 || exit 1; fi
if [ "$do_enable" -eq 1 ]; then printf '1\n' > "$FAKE_PI_DATA/systemd_enabled"; fi
if [ "$do_disable" -eq 1 ]; then printf '0\n' > "$FAKE_PI_DATA/systemd_enabled"; fi
if [ "$do_restart" -eq 1 ]; then printf '1\n' > "$FAKE_PI_DATA/systemd_active"; fi
if [ "$do_stop" -eq 1 ]; then printf '0\n' > "$FAKE_PI_DATA/systemd_active"; fi
if [ "$do_disable" -eq 1 ] && [ "$do_now" -eq 1 ]; then
  printf '0\n' > "$FAKE_PI_DATA/systemd_active"
fi
""",
    "raspi-config": r"""start_command raspi-config "$@"
if [ "${1:-}" = "nonint" ] && [ "${2:-}" = "get_blanking" ]; then
  if [ "$(fake_value blanking 0)" = "1" ]; then printf '0\n'; else printf '1\n'; fi
  exit 0
fi
if [ "${1:-}" = "nonint" ] && [ "${2:-}" = "do_blanking" ] && [ "$#" -gt 2 ]; then
  path="$HOME/.config/labwc/autostart"
  if [ "$3" = "0" ]; then
    printf '1\n' > "$FAKE_PI_DATA/blanking"
    mkdir -p "$(dirname "$path")"
    printf '%s\n' "$SWAYIDLE_LINE" >> "$path"
  else
    printf '0\n' > "$FAKE_PI_DATA/blanking"
    if [ -f "$path" ]; then
      tmp="$path.tmp"; : > "$tmp"
      while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in *swayidle*) ;; *) printf '%s\n' "$line" >> "$tmp" ;; esac
      done < "$path"
      "$REAL_MV" "$tmp" "$path"
    fi
  fi
  exit 0
fi
exit 1
""",
    "ln": r"""start_command ln "$@"
target=""; link=""
for arg in "$@"; do
  case "$arg" in -*) ;; *) if [ -z "$target" ]; then target="$arg"; else link="$arg"; fi ;; esac
done
printf '%s' "$target" > "$link"
""",
    "readlink": r"""start_command readlink "$@"
if [ -f "${1:-}" ]; then "$REAL_CAT" "$1"; else exit 1; fi
""",
    "rm": r"""start_command rm "$@"
recursive=0
for arg in "$@"; do case "$arg" in -*r*) recursive=1 ;; esac; done
for target in "$@"; do
  case "$target" in
    -*) continue ;;
    *90-onesheet.conf) "$REAL_RM" -f "$FAKE_PI_DATA/sysctl" ;;
    *) if [ "$recursive" -eq 1 ]; then "$REAL_RM" -rf "$target"; else "$REAL_RM" -f "$target"; fi ;;
  esac
done
""",
    "reboot": r"""start_command reboot "$@"
printf '1\n' > "$FAKE_PI_DATA/rebooted"
""",
    "curl": r"""start_command curl "$@"
if [ "$(fake_value offline 0)" = "1" ]; then
  printf 'curl: (6) Could not resolve host\n' >&2
  exit 6
fi
output=""; prev=""
for arg in "$@"; do
  if [ "$prev" = "-o" ]; then output="$arg"; fi
  prev="$arg"
done
url="${!#}"
name="$(fake_value release_name '')"
release_file=0
case "$url" in */release.json) release_file=1 ;; esac
missing_key="archive_missing"
if [ "$release_file" -eq 1 ]; then missing_key="release_missing"; fi
if [ "$(fake_value "$missing_key" 0)" = "1" ]; then
  printf 'curl: (22) The requested URL returned error: 404\n' >&2
  exit 22
fi
if [ "$release_file" -eq 1 ]; then
  curl_output "$FAKE_PI_DATA/release_json"
  exit 0
fi
case "$url" in
  *"/api/health"*)
    service="$HOME/.config/systemd/user/onesheet.service"
    service_port=80
    if [ -f "$service" ]; then
      service_port=8080
      while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in ExecStart=*"-m onesheet"*)
          case "$line" in *--recover*) ;; *)
            port="$(printf '%s' "$line" | "$REAL_SED" -n "$PORT_SED")"
            if [ -n "$port" ]; then service_port="$port"; fi
            break
          ;; esac
        ;; esac
      done < "$service"
    fi
    url_port=80
    case "$url" in
      http://*:*)
        hostpart="${url#http://}"
        hostpart="${hostpart%%/*}"
        url_port="${hostpart##*:}"
        ;;
    esac
    if [ "$url_port" != "$service_port" ]; then exit 7; fi
    remaining="$(fake_value health_fail_times 0)"
    if [ "$remaining" -gt 0 ]; then
      printf '%s\n' "$((remaining - 1))" > "$FAKE_PI_DATA/health_fail_times"
      exit 7
    fi
    ready=false
    active="$(fake_value systemd_active 0)"
    healthy="$(fake_value health_ready 1)"
    if [ "$active" = "1" ] && [ "$healthy" = "1" ]; then ready=true; fi
    health_version="$(fake_value health_version '')"
    printf '{"version":"%s","playing":false,"ready":' "$health_version"
    printf '%s}\n' "$ready"
    exit 0
    ;;
esac
if [ "${url%/"$name"}" != "$url" ]; then
  curl_output "$(fake_value archive_source '')"
  exit 0
fi
printf 'curl: unexpected url %s\n' "$url" >&2
exit 22
""",
    "chromium": r"""start_command chromium "$@"
if [ "$(fake_value chromium_alive 0)" = "1" ]; then
  printf '1\n' > "$FAKE_PI_DATA/chromium_overlap"
fi
line=""
for arg in "$@"; do
  if [ -n "$line" ]; then line="$line"$'\t'"$arg"; else line="$arg"; fi
done
printf '%s\n' "$line" >> "$FAKE_PI_DATA/chromium_calls"
count=$(( $(fake_value chromium_count 0) + 1 ))
printf '%s\n' "$count" > "$FAKE_PI_DATA/chromium_count"
printf '%s\n' "$$" > "$FAKE_PI_DATA/chromium_pid"
exit_after="$(fake_value chromium_exit_after 0)"
blocked="$(fake_value chromium_block 0)"
if [ "$count" -le "$exit_after" ] || [ "$blocked" != "1" ]; then
  printf '0\n' > "$FAKE_PI_DATA/chromium_alive"
  exit 0
fi
printf '1\n' > "$FAKE_PI_DATA/chromium_alive"
child=""
stop_chromium() {
  printf '0\n' > "$FAKE_PI_DATA/chromium_alive"
  if [ -n "$child" ]; then kill "$child" 2>/dev/null || true; fi
  exit 0
}
trap stop_chromium TERM INT
"$REAL_SLEEP" 60 &
child=$!
wait "$child" || true
stop_chromium
""",
    "python3": r"""start_command python3 "$@"
if [ "${1:-}" = "-m" ] && [ "${2:-}" = "venv" ]; then
  dest="$3"; mkdir -p "$dest/bin"
  cp "$FAKE_PI_VENV_TEMPLATE" "$dest/bin/python"
  chmod +x "$dest/bin/python"
  exit 0
fi
if [ "${1:-}" = "-c" ]; then
  printf '%s %s\n' "$(fake_value release_name '')" "$(fake_value release_sha256 '')"
  exit 0
fi
"$REAL_PYTHON" "$@" | "$REAL_TR" -d '\r'
exit "${PIPESTATUS[0]}"
""",
}

PYTHON_COMMANDS = ("flock",)
