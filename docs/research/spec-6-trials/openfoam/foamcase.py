"""Small helpers to write OpenFOAM dictionaries and run OpenFOAM tools from Python.

Used by trial_openfoam.py and trial_gmsh_to_foam.py (spec 6 annex B research).
Only standard library. The OpenFOAM environment is captured once by sourcing
$FOAM_BASHRC (default /opt/openfoam14/etc/bashrc) in bash and passed to every
subprocess, as an adapter would do; nothing is installed or compiled here.
"""

from __future__ import annotations

import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

HEADER = """FoamFile
{{
    format      ascii;
    class       {cls};
    object      {obj};
}}
"""


def foam_env(bashrc: str | None = None) -> dict[str, str]:
    """Return the environment after sourcing OpenFOAM's bashrc."""
    rc = bashrc or os.environ.get("FOAM_BASHRC", "/opt/openfoam14/etc/bashrc")
    out = subprocess.run(
        ["bash", "-c", f"source {rc} >/dev/null 2>&1; env -0"],
        check=True,
        capture_output=True,
    ).stdout
    env: dict[str, str] = {}
    for item in out.split(b"\0"):
        if b"=" in item:
            k, v = item.split(b"=", 1)
            env[k.decode()] = v.decode()
    return env


def write_dict(path: Path, obj: str, body: str, cls: str = "dictionary") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HEADER.format(cls=cls, obj=obj) + body)


@dataclass
class RunResult:
    cmd: str
    returncode: int
    wall_s: float
    maxrss_mb: float
    log: str


def run(cmd: list[str], case: Path, env: dict[str, str]) -> RunResult:
    """Run one OpenFOAM tool in a case; record wall time and peak memory."""
    log_path = case / f"log.{cmd[0]}"
    t0 = time.perf_counter()
    with open(log_path, "w") as log:
        p = subprocess.Popen(
            [*cmd, "-case", str(case)], stdout=log, stderr=subprocess.STDOUT, env=env
        )
        _, status, usage = os.wait4(p.pid, 0)
    wall = time.perf_counter() - t0
    code = os.waitstatus_to_exitcode(status)
    return RunResult(
        " ".join(cmd), code, wall, usage.ru_maxrss / 1024.0, log_path.read_text(errors="replace")
    )


def fatal_lines(log: str, n: int = 6) -> list[str]:
    """The lines after 'FOAM FATAL' in a log, as an adapter would report them."""
    lines = log.splitlines()
    for i, line in enumerate(lines):
        if "FOAM FATAL" in line:
            return [s for s in lines[i : i + n] if s.strip()]
    return []


def read_xy(path: Path) -> list[list[float]]:
    rows = []
    for line in path.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            rows.append([float(x) for x in line.split()])
    return rows


def find_set_file(case: Path, func: str, set_name: str) -> Path:
    """Latest-time output of a 'sets' function object."""
    base = case / "postProcessing" / func
    times = sorted((d for d in base.iterdir() if d.is_dir()), key=lambda d: float(d.name))
    files = sorted(times[-1].glob(f"{set_name}*"))
    return files[0]


def n_cells(case: Path) -> int:
    owner = (case / "constant/polyMesh/owner").read_text()
    match = re.search(r"nCells:\s*(\d+)", owner)
    if match is None:
        raise ValueError("nCells not found")
    return int(match.group(1))
