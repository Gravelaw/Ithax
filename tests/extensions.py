"""Engine extensions installed for a test: packages outside the repository (#816).

A package is a module and the metadata that ``pip install`` would write beside it, in a folder
that a child process finds on ``PYTHONPATH``.
"""

import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def install(folder: Path, package: str, source: str, engines: Mapping[str, str]) -> None:
    """Install ``package`` 1.0 in ``folder``: ``source`` as its module, and an entry point for
    each engine, by name, with the class of the module it names."""
    (folder / f"{package}.py").write_text(source, encoding="utf-8")
    metadata = folder / f"{package}-1.0.dist-info"
    metadata.mkdir(parents=True)
    (metadata / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: {package}\nVersion: 1.0\n", encoding="utf-8"
    )
    points = "".join(f"{name} = {package}:{kind}\n" for name, kind in engines.items())
    (metadata / "entry_points.txt").write_text(f"[ithax.engines]\n{points}", encoding="utf-8")


def run_with(folder: Path, script: str) -> str:
    """What ``script`` prints in a new Python process that has ``folder``'s packages."""
    path = os.pathsep.join([str(folder), str(ROOT / "src")])
    done = subprocess.run(
        [sys.executable, "-c", script],
        env={**os.environ, "PYTHONPATH": path},
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout
