"""Prepare and boot the Raspberry Pi OS container and talk to its systemd."""

from __future__ import annotations

import contextlib
import os
import secrets
import shlex
import shutil
import signal
import subprocess
import time
from pathlib import Path
from typing import Any

from arm_log import record_command
from certificate import make_certificate
from desktop_session import wait_for_desktop_session
from image_mount import Rootfs

INSTALL_FOLDER = Path(__file__).resolve().parent
MACHINE = "onesheet-test"
MACHINE_ID = "onesheet-test"
BOOT_TIMEOUT = 120.0
SSL_CERTIFICATE_BUNDLE = "/etc/ssl/certs/ca-certificates.crt"
HOSTS = (
    "github.com",
    "api.github.com",
    "api.themoviedb.org",
    "image.tmdb.org",
    "joseph-passineau.github.io",
)


def _write_private(path: Path, text: str, mode: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)


def disable_fstab(root: Path) -> None:
    path = root / "etc" / "fstab"
    if not path.exists():
        return
    lines = path.read_text(encoding="utf-8").splitlines()
    commented = [
        line if not line.strip() or line.lstrip().startswith("#") else f"#{line}" for line in lines
    ]
    path.write_text("\n".join(commented) + "\n", encoding="utf-8")


def _copy_test_files(
    root: Path, test_folder: Path, test_target: Path, uv_binary: Path | None
) -> None:
    test_target.mkdir(parents=True, exist_ok=True)
    for name in ("fake_origin.py", "arm_scenarios.py", "scenario_client.py"):
        shutil.copy2(INSTALL_FOLDER / name, test_target / name)
    shutil.copy2(test_folder / "info.json", test_target / "info.json")
    pictures = test_target / "pictures"
    pictures.mkdir(exist_ok=True)
    pictures.chmod(0o777)
    test_target.chmod(0o777)
    latest = test_target / "latest"
    latest.write_text("", encoding="utf-8")
    latest.chmod(0o666)
    chosen_uv = uv_binary if uv_binary is not None else shutil.which("uv")
    if chosen_uv:
        target_uv = root / "usr" / "local" / "bin" / "uv"
        target_uv.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(chosen_uv, target_uv)
        target_uv.chmod(0o755)


def _configure_system(root: Path, rootfs: Rootfs, cert: Path) -> None:
    disable_fstab(root)
    ca_folder = root / "usr" / "local" / "share" / "ca-certificates"
    ca_folder.mkdir(parents=True, exist_ok=True)
    shutil.copy2(cert, ca_folder / "onesheet-test.crt")
    hosts = root / "etc" / "hosts"
    lines = hosts.read_text(encoding="utf-8").splitlines()
    lines.append("127.0.0.1 " + " ".join(HOSTS))
    hosts.write_text("\n".join(lines) + "\n", encoding="utf-8")
    password = subprocess.check_output(
        ["openssl", "passwd", "-6", "onesheet-test"], text=True
    ).strip()
    for folder in (rootfs.boot, root / "boot" / "firmware"):
        if folder.is_dir():
            (folder / "userconf.txt").write_text(f"pi:{password}\n", encoding="utf-8")
    _write_private(
        root / "etc" / "sudoers.d" / "010_onesheet-test",
        "pi ALL=(ALL) NOPASSWD: ALL\n",
        0o440,
    )
    lightdm = root / "etc" / "lightdm" / "lightdm.conf.d" / "50-onesheet-test.conf"
    _write_private(
        lightdm,
        "[LightDM]\nlogind-check-graphical=false\n\n"
        "[Seat:*]\nautologin-user=pi\nautologin-user-timeout=0\nautologin-session=labwc\n",
        0o644,
    )
    environment = root / "etc" / "environment"
    text = environment.read_text(encoding="utf-8") if environment.exists() else ""
    text += "\nWLR_BACKENDS=headless\nWLR_RENDERER=pixman\nWLR_LIBINPUT_NO_DEVICES=1\n"
    environment.write_text(text, encoding="utf-8")
    user_conf = root / "etc" / "systemd" / "user.conf"
    conf_text = user_conf.read_text(encoding="utf-8") if user_conf.exists() else "[Manager]\n"
    conf_text = conf_text.replace(
        "[Manager]",
        f"[Manager]\nDefaultEnvironment=SSL_CERT_FILE={SSL_CERTIFICATE_BUNDLE}",
        1,
    )
    user_conf.parent.mkdir(parents=True, exist_ok=True)
    user_conf.write_text(conf_text, encoding="utf-8")
    (root / "var" / "log" / "journal").mkdir(parents=True, exist_ok=True)
    (root / "etc" / "machine-id").write_text(secrets.token_hex(16) + "\n", encoding="utf-8")
    home = root / "home" / "pi"
    home.mkdir(parents=True, exist_ok=True)
    os_any: Any = os
    os_any.chown(home, 1000, 1000)


def prepare_rootfs(rootfs: Rootfs, test_folder: Path, uv_binary: Path | None) -> None:
    root = rootfs.root
    test_target = root / "opt" / "onesheet-test"
    _copy_test_files(root, test_folder, test_target, uv_binary)
    cert_dir = test_target / "certs"
    cert_dir.mkdir(exist_ok=True)
    cert, _key = make_certificate(cert_dir)
    _configure_system(root, rootfs, cert)


def _output(value: str | bytes | None) -> str:
    if value is None:
        return ""
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else value


def container_run(
    machine: str,
    argv: list[str],
    *,
    user: str | None = None,
    timeout: float = 300.0,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    command = [
        "systemd-run",
        "--machine",
        machine,
        "--wait",
        "--pipe",
        "--quiet",
        "--collect",
    ]
    if user is not None:
        command += [
            "--uid",
            user,
            "--property=WorkingDirectory=/home/pi",
            "--setenv=HOME=/home/pi",
            "--setenv=XDG_RUNTIME_DIR=/run/user/1000",
            "--setenv=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus",
            "--setenv=WAYLAND_DISPLAY=wayland-0",
        ]
    command += [
        "--setenv=PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "--",
        *argv,
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        record_command(
            command,
            returncode=None,
            stdout=_output(error.stdout),
            stderr=_output(error.stderr),
            exception=str(error),
        )
        raise
    record_command(
        command,
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
    )
    if check and result.returncode != 0:
        raise RuntimeError(
            f"Container command failed ({result.returncode}): {argv}\n"
            f"{result.stdout}\n{result.stderr}"
        )
    return result


class Machine:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.process: subprocess.Popen[str] | None = None
        self.log_path = root.parent / "nspawn.log"

    def start(self) -> None:
        if self.process is not None:
            return
        log = self.log_path.open("w", encoding="utf-8")
        environment = dict(os.environ)
        environment["SYSTEMD_NSPAWN_API_VFS_WRITABLE"] = "network"
        self.process = subprocess.Popen(
            [
                "systemd-nspawn",
                "--boot",
                "--machine",
                MACHINE,
                "--directory",
                str(self.root),
                "--console=pipe",
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
            env=environment,
        )
        self._wait_boot()

    def _wait_boot(self) -> None:
        deadline = time.monotonic() + BOOT_TIMEOUT
        while time.monotonic() < deadline:
            if self.process is not None and self.process.poll() is not None:
                raise RuntimeError("systemd-nspawn stopped.")
            probe = container_run(MACHINE, ["/bin/true"], timeout=10.0, check=False)
            if probe.returncode == 0:
                return
            time.sleep(1.0)
        raise RuntimeError("The container did not finish starting.")

    def wait_for_desktop_session(self) -> None:
        wait_for_desktop_session(MACHINE, self.process, container_run)

    def stop(self) -> None:
        if self.process is None:
            return
        subprocess.run(["machinectl", "poweroff", MACHINE], check=False)
        try:
            self.process.wait(timeout=60.0)
        except subprocess.TimeoutExpired:
            self.kill_hard()
        self.process = None
        time.sleep(2.0)

    def kill_hard(self) -> None:
        if self.process is None:
            return
        os_any: Any = os
        signal_any: Any = signal
        with contextlib.suppress(ProcessLookupError):
            os_any.killpg(os_any.getpgid(self.process.pid), signal_any.SIGKILL)
        with contextlib.suppress(subprocess.TimeoutExpired):
            self.process.wait(timeout=30.0)
        self.process = None
        time.sleep(2.0)

    def run(self, argv: list[str], *, user: str | None = None, timeout: float = 300.0) -> str:
        result = container_run(MACHINE, argv, user=user, timeout=timeout)
        return result.stdout


def start_origin(machine: Machine, release_url: str, releases_api_url: str) -> None:
    origin = (
        "systemd-run --machine "
        f"{MACHINE} --unit=onesheet-origin --collect --quiet -- "
        "/usr/bin/python3 -u /opt/onesheet-test/fake_origin.py "
        "--cert /opt/onesheet-test/certs/origin.crt "
        "--key /opt/onesheet-test/certs/origin.key "
        "--releases /opt/onesheet-test/releases "
        "--latest-file /opt/onesheet-test/latest "
        f"--release-url {shlex.quote(release_url)} "
        f"--releases-api-url {shlex.quote(releases_api_url)}"
    )
    result = subprocess.run(origin, shell=True, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"Could not start the fake origin: {result.stderr}")
    wait_origin(machine, release_url)


def wait_origin(machine: Machine, release_url: str) -> None:
    script = (
        "for i in $(seq 1 30); do "
        "curl -fsS --max-time 2 "
        f"{shlex.quote(release_url)} "
        ">/dev/null && exit 0; sleep 1; done; exit 1"
    )
    machine.run(["/bin/bash", "-c", script], timeout=60.0)
