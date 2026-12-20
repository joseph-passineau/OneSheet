"""Run every project check: `uv run python -m tools.check`."""

import io
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PYTHON_MODULE = [sys.executable, "-m"]
BIOME = ["node", "node_modules/@biomejs/biome/bin/biome"]
SHELL_CHECK_FOLDERS = (Path("site"), Path("packaging"))


def shell_scripts() -> list[str]:
    scripts: list[str] = []
    for folder in SHELL_CHECK_FOLDERS:
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob("*")):
            if not path.is_file():
                continue
            with path.open("r", encoding="utf-8", errors="ignore") as file:
                first = file.readline()
            if first.startswith("#!") and "sh" in first:
                scripts.append(str(path))
    return scripts


CHECKS = {
    "format": [*PYTHON_MODULE, "ruff", "format", "--check"],
    "lint": [*PYTHON_MODULE, "ruff", "check"],
    "types": [*PYTHON_MODULE, "mypy"],
    "types on Linux": [*PYTHON_MODULE, "mypy", "--platform", "linux"],
    "duplication": [*PYTHON_MODULE, "pylint", "src", "tests", "tools"],
    "tests": [*PYTHON_MODULE, "pytest", "--quiet"],
    "private data": [*PYTHON_MODULE, "tools.check_private"],
    "JavaScript and CSS": [*BIOME, "ci", "--error-on-warnings", "--no-errors-on-unmatched"],
    "JavaScript tests": ["node", "--test", "tests/web/*.test.js"],
    "page rules": [*PYTHON_MODULE, "tools.check_pages"],
}


def run_check(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, capture_output=True, encoding="utf-8", errors="replace", check=False
    )


def main() -> int:
    if shutil.which("node") is None:
        print("Node.js is missing. Install it, then run: npm ci")
        return 1
    checks = dict(CHECKS)
    shellcheck = shutil.which("shellcheck")
    if shellcheck is None:
        print("SKIPPED shell scripts: shellcheck is not installed. See https://www.shellcheck.net/")
    else:
        checks["shell scripts"] = [shellcheck, *shell_scripts()]

    with ThreadPoolExecutor() as executor:
        results = dict(zip(checks, executor.map(run_check, checks.values()), strict=True))

    for name, result in results.items():
        if result.returncode == 0:
            print(f"ok      {name}")
        else:
            print(f"FAILED  {name}\n{result.stdout}{result.stderr}")

    return int(any(result.returncode != 0 for result in results.values()))


if __name__ == "__main__":
    # Windows consoles can't show every symbol the tools print.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")
    sys.exit(main())
