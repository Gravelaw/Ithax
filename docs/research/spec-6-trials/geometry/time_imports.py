"""Spec 6 trial: import time and installed size of each geometry layer candidate.

Each venv is a scratch venv outside the repository (Python 3.12, uv):
  ocpnovtk: uv pip install cadquery-ocp-novtk==8.0.1.1.0
  b123:     uv pip install build123d==0.13.0
  cq:       uv pip install cadquery==2.8.0
  gm:       uv pip install gmsh==4.15.2 meshio==5.3.5 pyvista==0.49.3 h5py
Each import is timed three times in a fresh interpreter (the first run includes a cold file
cache); "size" is du -sh of the whole venv. Every process runs under
docs/research/trial_children.py (review of #303).

Run: python3 time_imports.py <folder holding the venvs> > output_imports.txt
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import path_arg, run_supervised

TIMER = "import time; t=time.perf_counter(); import {}; print(f' {{time.perf_counter()-t:.2f}}', end='')"


def row(venvs: Path, venv: str, module: str) -> str:
    python = str(venvs / venv / "bin" / "python")
    times = "".join(
        run_supervised([python, "-c", TIMER.format(module)], 300.0, check=True).stdout
        for _ in range(3)
    )
    size = run_supervised(["du", "-sh", str(venvs / venv)], 300.0, check=True).stdout.split()[0]
    return f"{venv} import {module}:{times} s; venv size {size}"


if __name__ == "__main__":
    for venv, module in (
        ("ocpnovtk", "OCP.BRepPrimAPI"),
        ("b123", "build123d"),
        ("cq", "cadquery"),
        ("gm", "gmsh"),
    ):
        print(row(path_arg(1), venv, module))
