"""Run the install and update suite inside the Raspberry Pi OS ARM image."""

from __future__ import annotations

import argparse
import ast
import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from arm_report import copy_pictures, report_failure_safely
from desktop_session import check_user_namespaces, set_up_user, start_desktop
from disk_usage import DiskUsage
from image_mount import (
    Rootfs,
    enlarge_image,
    ensure_image,
    extract_image,
    read_image_settings,
    say,
)
from image_system import MACHINE, Machine, container_run, prepare_rootfs, start_origin

INSTALL_FOLDER = Path(__file__).resolve().parent
IGNORED = (
    ".git",
    ".venv",
    "node_modules",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "dist",
    "artifacts",
)
VERSION_PATTERN = re.compile(r'(?m)^version = "[^"]+"')
VERSION_PARTS = 3
UPDATE_NETWORK_FILE = Path("src") / "onesheet" / "update_network.py"
URL_NAMES = ("DEFAULT_RELEASE_URL", "DEFAULT_RELEASES_API_URL")
MAIN_ENDING = 'if __name__ == "__main__":\n    raise SystemExit(main())'
BAD_MAIN_ENDING = (
    'if __name__ == "__main__":\n    raise SystemExit(main() if "--version" in sys.argv else 1)'
)


def project_version(repo: Path) -> str:
    data = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def update_network_urls(repo: Path) -> tuple[str, str]:
    source = (repo / UPDATE_NETWORK_FILE).read_text(encoding="utf-8")
    found: dict[str, str] = {}
    for node in ast.parse(source).body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name) or target.id not in URL_NAMES:
            continue
        value = ast.literal_eval(node.value)
        if isinstance(value, str):
            found[target.id] = value
    missing = [name for name in URL_NAMES if name not in found]
    if missing:
        raise RuntimeError(f"update_network.py has no {', '.join(missing)}.")
    return found["DEFAULT_RELEASE_URL"], found["DEFAULT_RELEASES_API_URL"]


def bump_minor(version: str) -> str:
    parts = [int(part) for part in version.split(".")]
    while len(parts) < VERSION_PARTS:
        parts.append(0)
    parts[1] += 1
    parts[2] = 0
    return ".".join(str(part) for part in parts)


def set_version(repo: Path, version: str) -> None:
    path = repo / "pyproject.toml"
    text = path.read_text(encoding="utf-8")
    path.write_text(VERSION_PATTERN.sub(f'version = "{version}"', text, count=1), encoding="utf-8")


def make_bad_version(repo: Path) -> None:
    main = repo / "src" / "onesheet" / "__main__.py"
    text = main.read_text(encoding="utf-8")
    if MAIN_ENDING not in text:
        raise RuntimeError("Could not make the bad test version stop at once.")
    main.write_text(text.replace(MAIN_ENDING, BAD_MAIN_ENDING), encoding="utf-8")


def copy_repo(source: Path, target: Path, version: str, *, bad: bool = False) -> None:
    def ignore(_folder: str, names: list[str]) -> list[str]:
        return [name for name in names if name in IGNORED or name.endswith(".pyc")]

    shutil.copytree(source, target, ignore=ignore)
    if version != project_version(source):
        set_version(target, version)
    if bad:
        make_bad_version(target)


def build_command(info: dict[str, str]) -> str:
    builds = [
        (slot, info[key])
        for slot, key in (
            ("current", "current"),
            ("next", "next"),
            ("bad", "bad"),
        )
    ]
    lines = [
        "set -euo pipefail",
        "update-ca-certificates",
        "if ! python3 -m pip --version >/dev/null 2>&1; then",
        "  apt-get update",
        "  apt-get install -y python3-pip",
        "fi",
    ]
    for slot, version in builds:
        lines += [
            f"cd /opt/onesheet-test/repos/{slot}",
            f"PYTHONPATH=src /usr/bin/python3 -m tools.build_release --tag v{version} "
            f"--output /opt/onesheet-test/releases/{version}",
        ]
    return "\n".join(lines)


# LightDM's automatic login and Raspberry Pi's first-start setup are not tested:
# they need text consoles that a container doesn't have. They are part of
# Raspberry Pi OS, not of OneSheet.
def _start_pi_session(machine: Machine, disk: DiskUsage, password_hash: str | None = None) -> None:
    if password_hash is not None:
        disk.step("Set up the pi user")
        set_up_user(MACHINE, password_hash, container_run)
    disk.step("Start pi's desktop session")
    start_desktop(MACHINE)
    disk.step("Wait for pi's desktop session")
    machine.wait_for_desktop_session()
    disk.step("Check user namespaces")
    check_user_namespaces(MACHINE, container_run)


def run_phases(
    machine: Machine,
    artifacts: Path,
    urls: tuple[str, str],
    disk: DiskUsage,
) -> None:
    scenario = ["/usr/bin/python3", "-u", "/opt/onesheet-test/arm_scenarios.py"]
    disk.step("Run the install phase")
    disk.before_phase()
    output = machine.run([*scenario, "install"], user="pi", timeout=1200.0)
    say(output.strip())
    disk.after_phase("install")
    disk.step("Boot after the install")
    machine.stop()
    machine.start()
    _start_pi_session(machine, disk)
    start_origin(machine, *urls)
    disk.step("Run the after-boot phase")
    disk.before_phase()
    output = machine.run([*scenario, "after-boot"], user="pi", timeout=1200.0)
    say(output.strip())
    disk.after_phase("after-boot")
    disk.step("Power cut the container")
    machine.kill_hard()
    machine.start()
    _start_pi_session(machine, disk)
    start_origin(machine, *urls)
    try:
        disk.step("Run the after-power-cut phase")
        disk.before_phase()
        output = machine.run([*scenario, "after-power-cut"], user="pi", timeout=1800.0)
        say(output.strip())
        disk.after_phase("after-power-cut")
    finally:
        copy_pictures(machine.root, artifacts)


def setup_image(
    repo: Path, rootfs: Rootfs, work: Path, args: argparse.Namespace
) -> tuple[dict[str, str], str]:
    current = project_version(repo)
    next_version = bump_minor(current)
    info = {
        "current": current,
        "next": next_version,
        "bad": bump_minor(next_version),
    }
    test_folder = work / "test-folder"
    test_folder.mkdir()
    (test_folder / "info.json").write_text(json.dumps(info), encoding="utf-8")
    uv_path = Path(args.uv).expanduser() if args.uv else None
    password_hash = prepare_rootfs(rootfs, test_folder, uv_path)
    repos = rootfs.root / "opt" / "onesheet-test" / "repos"
    copy_repo(repo, repos / "current", current)
    copy_repo(repo, repos / "next", next_version)
    copy_repo(repo, repos / "bad", info["bad"], bad=True)
    latest = rootfs.root / "opt" / "onesheet-test" / "latest"
    latest.write_text(current, encoding="utf-8")
    latest.chmod(0o666)
    return info, password_hash


def _start_and_build(
    machine: Machine,
    info: dict[str, str],
    password_hash: str,
    urls: tuple[str, str],
    disk: DiskUsage,
) -> None:
    disk.step("Start the container")
    machine.start()
    _start_pi_session(machine, disk, password_hash)
    disk.step("Build the release archives")
    container_run(
        "onesheet-test",
        ["/bin/bash", "-c", build_command(info)],
        timeout=1800.0,
    )
    disk.after_build()
    disk.step("Start the fake origin")
    start_origin(machine, *urls)


def _close_run(machine: Machine | None, rootfs: Rootfs | None, work: Path | None) -> None:
    if machine is not None:
        machine.stop()
    if rootfs is not None:
        rootfs.close()
    elif work is not None:
        shutil.rmtree(work, ignore_errors=True)


def run_suite(repo: Path, args: argparse.Namespace) -> int:
    settings = read_image_settings()
    cache = Path(args.cache).expanduser()
    urls = update_network_urls(repo)
    artifacts = Path(args.artifacts).expanduser()
    disk = DiskUsage(repo)
    work: Path | None = None
    rootfs: Rootfs | None = None
    machine: Machine | None = None
    try:
        disk.step("Check and download the image")
        archive = ensure_image(cache, settings)
        disk.step("Extract and enlarge the image")
        work = Path(tempfile.mkdtemp(prefix="onesheet-arm-"))
        image = extract_image(archive, work)
        enlarge_image(image)
        disk.step("Mount the image")
        rootfs = Rootfs.mount(image, work)
        machine = Machine(rootfs.root)
        disk.machine = machine
        disk.step("Prepare the image")
        info, password_hash = setup_image(repo, rootfs, work, args)
        _start_and_build(machine, info, password_hash, urls, disk)
        run_phases(machine, artifacts, urls, disk)
    except BaseException as error:
        report_failure_safely(
            error,
            machine,
            rootfs.root if rootfs is not None else None,
            artifacts,
        )
        raise
    finally:
        _close_run(machine, rootfs, work)
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--uv", type=Path, default=None)
    return parser.parse_args(argv)


def main() -> int:
    args = parse_args(sys.argv[1:])
    try:
        return run_suite(args.repository.resolve(), args)
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        say(f"ARM install test failed: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
