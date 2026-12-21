"""Tests for the ARM install workflow and its test files."""

from __future__ import annotations

import re
import runpy
from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path
from typing import Any, cast

import pytest

from onesheet.poster_store import poster_filename

ROOT = Path(__file__).resolve().parent.parent
INSTALL_FOLDER = ROOT / "tests" / "install"
WORKFLOW = ROOT / ".github" / "workflows" / "install.yml"
ACTION_USE = re.compile(r"uses:\s*([^\s@]+)@([0-9a-f]{40})\b")
IMAGE_MOUNT = INSTALL_FOLDER / "image_mount.py"
IMAGE_SYSTEM = INSTALL_FOLDER / "image_system.py"
FAKE_ORIGIN = INSTALL_FOLDER / "fake_origin.py"
RUN = INSTALL_FOLDER / "run.py"
SCENARIOS = INSTALL_FOLDER / "arm_scenarios.py"
SCENARIO_CLIENT = INSTALL_FOLDER / "scenario_client.py"


def test_the_image_version_is_written_in_one_place() -> None:
    values: dict[str, str] = {}
    for line in (INSTALL_FOLDER / "image.env").read_text(encoding="utf-8").splitlines():
        if line and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    version = values["RASPIOS_VERSION"]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", version)
    assert re.fullmatch(r"[0-9a-f]{64}", values["RASPIOS_SHA256"])
    mentions = 0
    for path in [WORKFLOW, *INSTALL_FOLDER.glob("*")]:
        if path.is_file():
            mentions += path.read_text(encoding="utf-8", errors="ignore").count(version)
    assert mentions == 1


def test_the_workflow_runs_on_the_named_changes_and_by_hand() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "runs-on: ubuntu-24.04-arm" in text
    for path in (
        "packaging/**",
        "site/install.sh",
        "src/onesheet/updater.py",
        "src/onesheet/update_*.py",
        "src/onesheet/updates.py",
        "uv.lock",
    ):
        assert path in text
    assert "workflow_call:" in text
    assert "workflow_dispatch:" in text
    assert "actions/cache@" in text
    assert "actions/upload-artifact@" in text
    assert "artifacts/" in text
    assert "if: always()" in text
    assert "contents: read" in text
    assert "contents: write" not in text


def test_every_action_in_the_install_workflow_is_pinned() -> None:
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    uses = [line.strip() for line in lines if "uses:" in line]
    assert uses
    for line in uses:
        assert ACTION_USE.search(line), line


def test_setup_uv_saves_no_cache_in_the_install_workflow() -> None:
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    start = next(n for n, line in enumerate(lines) if "astral-sh/setup-uv@" in line)
    step = []
    for line in lines[start + 1 :]:
        if line.lstrip().startswith("- "):
            break
        step.append(line.strip())
    assert "enable-cache: false" in step


def test_the_workflow_allows_chromium_sandbox_before_the_arm_suite() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    sysctl_path = "/proc/sys/kernel/apparmor_restrict_unprivileged_userns"
    command = "sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0"
    assert f"if [ -f {sysctl_path} ]; then" in text
    assert f"cat {sysctl_path}" in text
    assert command in text
    assert (
        text.index(f"cat {sysctl_path}") < text.index(command) < text.index("tests/install/run.py")
    )
    kiosk = (ROOT / "packaging" / "onesheet-kiosk").read_text(encoding="utf-8")
    assert "--no-sandbox" not in kiosk
    for path in INSTALL_FOLDER.glob("*.py"):
        assert "--no-sandbox" not in path.read_text(encoding="utf-8")


def test_the_arm_origin_uses_the_real_github_address_from_the_app() -> None:
    run_text = RUN.read_text(encoding="utf-8")
    origin_text = FAKE_ORIGIN.read_text(encoding="utf-8")
    system_text = IMAGE_SYSTEM.read_text(encoding="utf-8")
    assert "update_network.py" in run_text
    assert "DEFAULT_RELEASE_URL" in run_text
    assert "DEFAULT_RELEASES_API_URL" in run_text
    assert "/OneSheet/releases" not in origin_text
    assert "/OneSheet/releases" not in system_text
    assert "--release-url" in origin_text and "--releases-api-url" in origin_text
    assert "releases_api_path" in origin_text
    assert "wait_origin(machine, release_url)" in system_text


def test_the_arm_services_trust_the_made_up_certificate_and_sysctl_is_writable() -> None:
    system_text = IMAGE_SYSTEM.read_text(encoding="utf-8")
    assert 'SSL_CERTIFICATE_BUNDLE = "/etc/ssl/certs/ca-certificates.crt"' in system_text
    assert "DefaultEnvironment=SSL_CERT_FILE={SSL_CERTIFICATE_BUNDLE}" in system_text
    assert 'environment["SYSTEMD_NSPAWN_API_VFS_WRITABLE"] = "network"' in system_text
    assert 'root / "etc" / "systemd" / "user.conf"' in system_text


def test_the_arm_container_comments_out_the_card_partitions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(INSTALL_FOLDER))
    namespace = runpy.run_path(str(IMAGE_SYSTEM))
    disable_fstab = cast(Callable[[Path], None], namespace["disable_fstab"])
    (tmp_path / "etc").mkdir()
    fstab = tmp_path / "etc" / "fstab"
    fstab.write_text("proc /proc proc defaults 0 0\n# keep\n\n", encoding="utf-8")
    disable_fstab(tmp_path)
    assert fstab.read_text(encoding="utf-8") == "#proc /proc proc defaults 0 0\n# keep\n\n"
    source = IMAGE_SYSTEM.read_text(encoding="utf-8")
    assert "disable_fstab(root)" in source


def test_the_arm_image_repairs_the_filesystem_before_enlarging_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    namespace = runpy.run_path(str(IMAGE_MOUNT))
    check_filesystem = cast(Callable[[str], None], namespace["check_filesystem"])
    calls: list[list[str]] = []
    codes = [1, 2]

    class Done:
        def __init__(self, code: int) -> None:
            self.returncode = code

    def run(command: list[str], **_kwargs: Any) -> Done:
        calls.append(command)
        return Done(codes.pop(0))

    monkeypatch.setattr("subprocess.run", run)
    check_filesystem("sda2")
    assert calls == [["e2fsck", "-f", "-p", "sda2"]]
    with pytest.raises(RuntimeError):
        check_filesystem("sda2")
    source = IMAGE_MOUNT.read_text(encoding="utf-8")
    assert source.index("check_filesystem(partitions[-1])") < source.index("resize2fs")


def test_the_arm_image_runs_on_a_fresh_enlarged_copy_and_only_the_xz_is_cached() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")
    mount_text = IMAGE_MOUNT.read_text(encoding="utf-8")
    run_text = RUN.read_text(encoding="utf-8")
    assert "~/.cache/onesheet-arm-image/*.xz" in workflow
    assert "parted" in workflow and "e2fsprogs" in workflow
    assert "def extract_image" in mount_text
    assert "def enlarge_image" in mount_text
    assert "resizepart" in mount_text
    assert "resize2fs" in mount_text
    assert "IMAGE_EXTRA_BYTES" in mount_text
    assert "extract_image(archive, work)" in run_text
    assert "enlarge_image(image)" in run_text


def test_the_made_up_poster_is_a_png_at_an_accepted_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(INSTALL_FOLDER))
    namespace = runpy.run_path(str(FAKE_ORIGIN))
    details = cast(Callable[[], dict[str, Any]], namespace["_movie_details"])()
    assert details["poster_path"] == "/poster.png"
    assert details["images"]["posters"][0]["file_path"] == "/poster.png"
    assert poster_filename(details["poster_path"]) == "poster.png"
    response = cast(Callable[[str], tuple[int, bytes, str]], namespace["_tmdb_response"])
    status, body, content_type = response("/t/p/original/poster.png")
    assert status == HTTPStatus.OK
    assert content_type == "image/png"
    assert body.startswith(b"\x89PNG\r\n\x1a\n")
    assert "poster.svg" not in FAKE_ORIGIN.read_text(encoding="utf-8")


def test_the_arm_test_waits_for_the_poster_before_the_turned_picture() -> None:
    scenario_text = SCENARIOS.read_text(encoding="utf-8")
    client_text = SCENARIO_CLIENT.read_text(encoding="utf-8")
    assert '"/posters/poster.png"' in scenario_text
    assert "def wait_poster(" in client_text
    assert "The poster was not downloaded" in client_text
    assert "onesheet.log" in scenario_text
    assert "POSTER_LOG_TAIL" in client_text
    setup = scenario_text[scenario_text.index("def setup_requests(") :]
    setup = setup[: setup.index("def kill_browser(")]
    assert setup.index("wait_poster(") < setup.index('capture("02-poster-turned.png")')


def test_a_missing_arm_picture_fails_and_the_good_update_checks_the_page_reloaded() -> None:
    scenario_text = SCENARIOS.read_text(encoding="utf-8")
    routes_text = (ROOT / "src" / "onesheet" / "web" / "routes.py").read_text(encoding="utf-8")
    assert "picture skipped" not in scenario_text
    assert "could not be taken" in scenario_text
    assert "check_reload=True" in scenario_text
    assert "Serving display page for version" in scenario_text
    assert "Serving display page for version" in routes_text
    assert "wait_new_log_line" in scenario_text


def test_the_install_test_scripts_are_valid_python() -> None:
    scripts = sorted(INSTALL_FOLDER.glob("*.py"))
    assert scripts
    for path in scripts:
        source = path.read_text(encoding="utf-8")
        compile(source, str(path), "exec")
