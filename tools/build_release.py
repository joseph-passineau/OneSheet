"""Build the release archive that installs OneSheet on a 64-bit ARM Raspberry Pi."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from tools.release_checks import (
    ReleaseError,
    check_build_system,
    check_versions,
    ensure_ready_made_wheels,
    read_pyproject_version,
)

RELEASE_TARGET = "arm64"
REQUIREMENTS_FILE = "requirements.txt"
VERSION_FILE = "VERSION"
PACKAGING_FOLDER = "packaging"
WHEELS_FOLDER = "wheels"
DEFAULT_OUTPUT = "dist"
RELEASE_JSON = "release.json"
WHEEL_SUFFIX = ".whl"

CommandRunner = Callable[[list[str], Path], str]


def _run_command(command: list[str], cwd: Path) -> str:
    result = subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise ReleaseError(f"The command failed: {' '.join(command)}: {detail}")
    return result.stdout


def export_requirements(root: Path, run: CommandRunner) -> str:
    """Ask uv export for the exact runtime requirements and their fingerprints."""
    command = [
        "uv",
        "export",
        "--frozen",
        "--no-dev",
        "--no-emit-project",
        "--format",
        "requirements.txt",
    ]
    return run(command, root)


def build_app_wheel(root: Path, wheels_folder: Path, run: CommandRunner) -> None:
    """Build the OneSheet wheel into the archive's wheels folder."""
    command = [
        "uv",
        "build",
        "--wheel",
        "--out-dir",
        str(wheels_folder),
        "--no-create-gitignore",
    ]
    run(command, root)


def download_wheels(requirements_path: Path, wheels_folder: Path, run: CommandRunner) -> None:
    """Download the runtime wheels chosen by pip for this system."""
    command = [
        sys.executable,
        "-m",
        "pip",
        "download",
        "--dest",
        str(wheels_folder),
        "--only-binary=:all:",
        "--require-hashes",
        "--no-deps",
        "-r",
        str(requirements_path),
    ]
    run(command, requirements_path.parent)


def copy_packaging(root: Path, staging_folder: Path) -> None:
    """Copy the installer and service files from packaging/ into the archive."""
    source = root / PACKAGING_FOLDER
    if not source.is_dir():
        raise ReleaseError(f"The {PACKAGING_FOLDER} folder is missing.")
    files = sorted(path for path in source.iterdir() if path.is_file())
    if not files:
        raise ReleaseError(f"The {PACKAGING_FOLDER} folder has no files.")
    for path in files:
        shutil.copy2(path, staging_folder / path.name)


def _stage_release(
    root: Path,
    staging_folder: Path,
    version: str,
    run: CommandRunner,
) -> None:
    requirements_text = export_requirements(root, run)
    if not requirements_text.strip():
        raise ReleaseError("uv export produced an empty requirements.txt.")
    requirements_path = staging_folder / REQUIREMENTS_FILE
    requirements_path.write_text(requirements_text, encoding="utf-8", newline="\n")
    wheels_folder = staging_folder / WHEELS_FOLDER
    wheels_folder.mkdir()
    build_app_wheel(root, wheels_folder, run)
    download_wheels(requirements_path, wheels_folder, run)
    ensure_ready_made_wheels(wheels_folder, requirements_text, version)
    copy_packaging(root, staging_folder)
    version_path = staging_folder / VERSION_FILE
    version_path.write_text(f"{version}\n", encoding="utf-8", newline="\n")


def _pack_archive(staging_folder: Path, archive_path: Path) -> None:
    with tarfile.open(archive_path, "w:gz") as archive:
        for path in sorted(staging_folder.rglob("*")):
            relative = path.relative_to(staging_folder)
            archive.add(path, arcname=relative.as_posix(), recursive=False)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_release_json(archive_path: Path, version: str) -> dict[str, Any]:
    """Write release.json beside the archive and return its contents."""
    manifest: dict[str, Any] = {
        "version": version,
        "name": archive_path.name,
        "size": archive_path.stat().st_size,
        "sha256": _sha256(archive_path),
    }
    path = archive_path.parent / RELEASE_JSON
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return manifest


def build_release(
    root: Path,
    output_dir: Path,
    tag: str | None = None,
    run: CommandRunner = _run_command,
) -> dict[str, Any]:
    """Build the release archive and its manifest, returning the manifest."""
    version = read_pyproject_version(root)
    check_versions(tag, version, f"{version}\n")
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="onesheet-release-") as temporary:
        staging = Path(temporary)
        _stage_release(root, staging, version, run)
        version_text = (staging / VERSION_FILE).read_text(encoding="utf-8")
        check_versions(tag, version, version_text)
        archive_path = output_dir / f"onesheet-{version}-{RELEASE_TARGET}.tar.gz"
        if archive_path.exists():
            archive_path.unlink()
        _pack_archive(staging, archive_path)
    return write_release_json(archive_path, version)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m tools.build_release",
        description="Build the OneSheet release archive for a Raspberry Pi.",
    )
    parser.add_argument("--tag", help="the release tag, such as v1.0.0")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(DEFAULT_OUTPUT),
        help="folder for the archive and release.json",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    tag = args.tag if args.tag is not None else os.environ.get("GITHUB_REF_NAME")
    try:
        check_build_system()
        manifest = build_release(Path.cwd(), args.output, tag)
    except ReleaseError as error:
        print(str(error), file=sys.stderr)
        return 1
    print(f"Built {args.output / manifest['name']} ({manifest['size']} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
