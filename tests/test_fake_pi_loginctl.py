"""Tests for the made-up loginctl command used by the installer tests."""

from __future__ import annotations

from pathlib import Path

from installer_helpers import FakePi


def test_fake_loginctl_answers_show_user_and_rejects_show_linger(tmp_path: Path) -> None:
    pi = FakePi(tmp_path)
    script = tmp_path / "loginctl.sh"
    script.write_text(
        'loginctl show-user "$USER" --property=Linger --value\n',
        encoding="utf-8",
        newline="\n",
    )
    off = pi.run_script(script)
    assert off.returncode == 0, off.stderr
    assert off.stdout == "no\n"
    pi.update_state(linger=True)
    on = pi.run_script(script)
    assert on.returncode == 0, on.stderr
    assert on.stdout == "yes\n"
    script.write_text("loginctl show-linger\n", encoding="utf-8", newline="\n")
    refused = pi.run_script(script)
    assert refused.returncode != 0
    assert "show-linger" in refused.stderr
