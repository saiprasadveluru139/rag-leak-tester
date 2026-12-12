import subprocess
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent


def test_demo_verifies_isolated_pass_and_leaky_fail():
    completed_process = subprocess.run(
        [sys.executable, str(REPOSITORY_ROOT / "examples" / "demo_leak_check.py")],
        capture_output=True,
        text=True,
        cwd=REPOSITORY_ROOT,
    )
    assert completed_process.returncode == 0, completed_process.stdout + completed_process.stderr
    assert "Demo verified" in completed_process.stdout
