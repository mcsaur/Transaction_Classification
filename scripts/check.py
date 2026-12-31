"""Runs the same checks as GitHub: format, mistakes, types and tests, for both parts.

uv run scripts/check.py          run all checks
uv run scripts/check.py --fix    correct the format and renew the contract first
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
# At most four at a time: more made a laptop so slow that tests gave up waiting. The tests of one
# file stay together, because they share what they prepare.
AT_ONCE = min(4, os.cpu_count() or 1)
CHECKS = [
    ("backend", "uv run --locked ruff format --check . ../scripts"),
    ("backend", "uv run --locked ruff check . ../scripts"),
    ("backend", "uv run --locked mypy"),
    ("backend", f"uv run --locked pytest -n {AT_ONCE} --dist loadfile"),
    ("frontend", "npm run contract:check"),
    ("frontend", "npm run contract:lint"),
    ("frontend", "npm run format:check"),
    ("frontend", "npm run lint"),
    ("frontend", "npm run test"),
    ("frontend", "npm run build"),
]
FIXES = [
    ("backend", "uv run --locked ruff format . ../scripts"),
    ("backend", "uv run --locked ruff check --fix . ../scripts"),
    ("backend", "uv run --locked python ../scripts/write_contract.py"),
    ("frontend", "npm run contract"),
    ("frontend", "npm run format"),
]


def run(folder: str, command: str) -> bool:
    """Run one command in a folder and say whether it succeeded."""
    print(f"\n== {folder}: {command}", flush=True)
    name, *arguments = command.split()
    program = shutil.which(name)  # on Windows, npm is a file called npm.cmd
    if program is None:
        print(f"{name} is not installed. See CONTRIBUTING.md.")
        return False
    return subprocess.run([program, *arguments], cwd=ROOT / folder, check=False).returncode == 0


def main() -> int:
    if not (ROOT / "frontend" / "node_modules").exists():
        print("Run 'npm ci' in the frontend folder first. See CONTRIBUTING.md.")
        return 1
    if "--fix" in sys.argv[1:]:
        for folder, command in FIXES:
            run(folder, command)
    failed = [f"{folder}: {command}" for folder, command in CHECKS if not run(folder, command)]
    print("\nFailed:\n  " + "\n  ".join(failed) if failed else "\nAll checks passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
