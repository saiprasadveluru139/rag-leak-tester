"""Runnable demo: the tester passes an isolated retrieval system and fails
the same system with its tenant filter switched off.

Run from the repository root:

    python examples/demo_leak_check.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

EXAMPLES_DIRECTORY = Path(__file__).resolve().parent
SUITE_FILE_PATH = EXAMPLES_DIRECTORY / "example_suite.json"
RETRIEVAL_SYSTEM_PATH = EXAMPLES_DIRECTORY / "demo_retrieval_system.py"


def run_check(leaky_mode: bool) -> subprocess.CompletedProcess:
    retrieval_command = f"{sys.executable} {RETRIEVAL_SYSTEM_PATH} {SUITE_FILE_PATH}"
    if leaky_mode:
        retrieval_command += " --leaky"
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "rag_leak_tester.cli",
            "check",
            "--suite",
            str(SUITE_FILE_PATH),
            "--command",
            retrieval_command,
        ],
        capture_output=True,
        text=True,
    )


def main() -> int:
    isolated_result = run_check(leaky_mode=False)
    print("Isolated retrieval system:")
    print(f"  exit {isolated_result.returncode} — {isolated_result.stdout.strip()}")
    assert isolated_result.returncode == 0, isolated_result.stdout + isolated_result.stderr

    leaky_result = run_check(leaky_mode=True)
    print("Same system with the tenant filter off:")
    print(f"  exit {leaky_result.returncode} — first findings:")
    for finding_line in leaky_result.stdout.strip().splitlines()[:5]:
        print(f"  {finding_line}")
    assert leaky_result.returncode == 1, leaky_result.stdout + leaky_result.stderr

    print("Demo verified: isolated system passes, leaky system fails.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
