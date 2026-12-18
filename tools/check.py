"""Run every project check: `uv run python -m tools.check`."""

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

CHECKS = {
    "format": ["ruff", "format", "--check"],
    "lint": ["ruff", "check"],
    "types": ["mypy"],
    "duplication": ["pylint", "src", "tests", "tools"],
    "tests": ["pytest", "--quiet"],
    "private data": ["tools.check_private"],
}


def run_check(module_and_arguments: list[str]) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, "-m", *module_and_arguments]
    return subprocess.run(command, capture_output=True, text=True, check=False)


def main() -> int:
    with ThreadPoolExecutor() as executor:
        results = dict(zip(CHECKS, executor.map(run_check, CHECKS.values()), strict=True))

    for name, result in results.items():
        if result.returncode == 0:
            print(f"ok      {name}")
        else:
            print(f"FAILED  {name}\n{result.stdout}{result.stderr}")

    return int(any(result.returncode != 0 for result in results.values()))


if __name__ == "__main__":
    sys.exit(main())
