"""Download, extract and mount the Raspberry Pi OS image."""

from __future__ import annotations

import hashlib
import lzma
import re
import shutil
import subprocess
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

INSTALL_FOLDER = Path(__file__).resolve().parent
ENV_FILE = INSTALL_FOLDER / "image.env"
IMAGE_BASE = "https://downloads.raspberrypi.com/raspios_arm64/images"
IMAGE_FOLDER_PREFIX = "raspios_arm64-"
IMAGE_SUFFIX = "-raspios-trixie-arm64.img.xz"
SHA_CHUNK = 1024 * 1024
IMAGE_EXTRA_BYTES = 2 * 1024 * 1024 * 1024
PARTITION_LINE = re.compile(r"^(\d+):", re.MULTILINE)


def say(text: str) -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def read_image_settings() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        if line and "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            values[key] = value
    version = values["RASPIOS_VERSION"]
    values["RASPIOS_IMAGE"] = f"{version}{IMAGE_SUFFIX}"
    values["RASPIOS_URL"] = f"{IMAGE_BASE}/{IMAGE_FOLDER_PREFIX}{version}/{values['RASPIOS_IMAGE']}"
    return values


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(SHA_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ensure_image(cache: Path, settings: dict[str, str]) -> Path:
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / settings["RASPIOS_IMAGE"]
    expected = settings["RASPIOS_SHA256"]
    if not archive.exists() or sha256_file(archive) != expected:
        temporary = archive.with_suffix(".download")
        say(f"Downloading {settings['RASPIOS_URL']}")
        urllib.request.urlretrieve(settings["RASPIOS_URL"], temporary)
        if sha256_file(temporary) != expected:
            temporary.unlink(missing_ok=True)
            raise RuntimeError("The Raspberry Pi OS image SHA-256 does not match.")
        temporary.replace(archive)
    if sha256_file(archive) != expected:
        raise RuntimeError("The Raspberry Pi OS image SHA-256 does not match.")
    return archive


def extract_image(archive: Path, work: Path) -> Path:
    work.mkdir(parents=True, exist_ok=True)
    image = work / archive.name.removesuffix(".xz")
    say("Extracting the Raspberry Pi OS image")
    with lzma.open(archive, "rb") as source, image.open("wb") as target:
        shutil.copyfileobj(source, target, SHA_CHUNK)
    return image


def _partition_numbers(image: Path) -> list[int]:
    completed = subprocess.run(
        ["parted", "--script", "--machine", str(image), "unit", "s", "print"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return [int(match.group(1)) for match in PARTITION_LINE.finditer(completed.stdout)]


def enlarge_image(image: Path, extra_bytes: int = IMAGE_EXTRA_BYTES) -> None:
    size = image.stat().st_size
    with image.open("ab") as file:
        file.truncate(size + extra_bytes)
    partitions = _partition_numbers(image)
    if not partitions:
        raise RuntimeError("The image has no partitions.")
    subprocess.run(
        ["parted", "--script", str(image), "resizepart", str(partitions[-1]), "100%"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )


def check_filesystem(partition: str) -> None:
    completed = subprocess.run(["e2fsck", "-f", "-p", partition], check=False)
    if completed.returncode not in (0, 1):
        raise RuntimeError(f"e2fsck could not repair {partition}.")


@dataclass
class Rootfs:
    image: Path
    base: Path
    loop: str
    root: Path
    boot: Path

    @classmethod
    def mount(cls, image: Path, base: Path) -> Rootfs:
        root = base / "rootfs"
        boot = base / "boot"
        root.mkdir(parents=True)
        boot.mkdir(parents=True)
        loop = subprocess.check_output(
            ["losetup", "--find", "--show", "--partscan", str(image)], text=True
        ).strip()
        partitions = sorted(str(path) for path in Path("/dev").glob(f"{Path(loop).name}p*"))
        if not partitions:
            raise RuntimeError("The image has no partitions.")
        check_filesystem(partitions[-1])
        subprocess.run(["resize2fs", partitions[-1]], check=True)
        subprocess.run(["mount", partitions[-1], str(root)], check=True)
        if len(partitions) > 1:
            subprocess.run(["mount", partitions[0], str(boot)], check=True)
        return cls(image=image, base=base, loop=loop, root=root, boot=boot)

    def close(self) -> None:
        if self.boot.is_mount():
            subprocess.run(["umount", str(self.boot)], check=False)
        if self.root.is_mount():
            subprocess.run(["umount", str(self.root)], check=False)
        subprocess.run(["losetup", "--detach", self.loop], check=False)
        shutil.rmtree(self.base, ignore_errors=True)
