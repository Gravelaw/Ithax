"""Runs a canary's code in an interpreter of its own (#572)."""

import subprocess
import sys


def run_fresh(code: str, *args: str) -> subprocess.CompletedProcess[str]:
    """``code`` in a fresh interpreter with warnings as errors, so that another test's imports
    or warning filters cannot hide what the library does on its own."""
    return subprocess.run(
        [sys.executable, "-W", "error", "-c", code, *args],
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
