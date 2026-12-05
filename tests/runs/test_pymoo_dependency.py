"""pymoo's NSGA-II without matplotlib (#401; ``docs/decisions/2026-12-05-pymoo-dependency.md``).

pymoo declares matplotlib for its plots; ``pyproject.toml`` overrides it away, and NSGA-II
must import and run without it.
"""

import importlib.util
import subprocess
import sys


def test_matplotlib_is_not_installed() -> None:
    assert importlib.util.find_spec("matplotlib") is None


def test_nsga_ii_imports_without_matplotlib() -> None:
    """In a fresh interpreter, so another test's imports cannot hide a missing module."""
    code = (
        "import sys; import pymoo.algorithms.moo.nsga2, pymoo.optimize; "
        "assert 'matplotlib' not in sys.modules; print('moocore' in sys.modules)"
    )
    done = subprocess.run(
        [sys.executable, "-W", "error", "-c", code],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "True"
