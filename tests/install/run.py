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

from arm_log import step
from arm_report import copy_pictures, report_failure_safely
from image_mount import (
    Rootfs,
    enlarge_image,
    ensure_image,
    extract_image,
    read_image_settings,
    say,
)
from image_system import Machine, container_run, prepare_rootfs, start_origin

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


def _wait_for_desktop_session(machine: Machine) -> None:
    step("Wait for pi's desktop session")
    machine.wait_for_desktop_session()


def run_phases(
    machine: Machine,
    rootfs: Rootfs,
    artifacts: Path,
    release_url: str,
    releases_api_url: str,
) -> None:
    scenario = ["/usr/bin/python3", "-u", "/opt/onesheet-test/arm_scenarios.py"]
    step("Run the install phase")
    output = machine.run([*scenario, "install"], user="pi", timeout=1200.0)
    say(output.strip())
    step("Boot after the install")
    machine.stop()
    machine.start()
    _wait_for_desktop_session(machine)
    start_origin(machine, release_url, releases_api_url)
    step("Run the after-boot phase")
    output = machine.run([*scenario, "after-boot"], user="pi", timeout=1200.0)
    say(output.strip())
    step("Power cut the container")
    machine.kill_hard()
    machine.start()
    _wait_for_desktop_session(machine)
    start_origin(machine, release_url, releases_api_url)
    try:
        step("Run the after-power-cut phase")
        output = machine.run([*scenario, "after-power-cut"], user="pi", timeout=1800.0)
        say(output.strip())
    finally:
        copy_pictures(rootfs.root, artifacts)


def setup_image(repo: Path, rootfs: Rootfs, work: Path, args: argparse.Namespace) -> dict[str, str]:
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
    prepare_rootfs(rootfs, test_folder, uv_path)
    repos = rootfs.root / "opt" / "onesheet-test" / "repos"
    copy_repo(repo, repos / "current", current)
    copy_repo(repo, repos / "next", next_version)
    copy_repo(repo, repos / "bad", info["bad"], bad=True)
    latest = rootfs.root / "opt" / "onesheet-test" / "latest"
    latest.write_text(current, encoding="utf-8")
    latest.chmod(0o666)
    return info


def _start_and_build(
    machine: Machine,
    info: dict[str, str],
    release_url: str,
    releases_api_url: str,
) -> None:
    step("Start the container")
    machine.start()
    _wait_for_desktop_session(machine)
    step("Build the release archives")
    container_run(
        "onesheet-test",
        ["/bin/bash", "-c", build_command(info)],
        timeout=1800.0,
    )
    step("Start the fake origin")
    start_origin(machine, release_url, releases_api_url)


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
    release_url, releases_api_url = update_network_urls(repo)
    artifacts = Path(args.artifacts).expanduser()
    work: Path | None = None
    rootfs: Rootfs | None = None
    machine: Machine | None = None
    try:
        step("Check and download the image")
        archive = ensure_image(cache, settings)
        step("Extract and enlarge the image")
        work = Path(tempfile.mkdtemp(prefix="onesheet-arm-"))
        image = extract_image(archive, work)
        enlarge_image(image)
        step("Mount the image")
        rootfs = Rootfs.mount(image, work)
        machine = Machine(rootfs.root)
        step("Prepare the image")
        info = setup_image(repo, rootfs, work, args)
        _start_and_build(machine, info, release_url, releases_api_url)
        run_phases(machine, rootfs, artifacts, release_url, releases_api_url)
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
