"""Small helpers to write OpenFOAM dictionaries and run OpenFOAM tools from Python.

Used by trial_openfoam.py and trial_gmsh_to_foam.py (spec 6 annex B research).
Only standard library. The OpenFOAM environment is captured once by sourcing
$FOAM_BASHRC (default /opt/openfoam14/etc/bashrc) in bash and passed to every
child process, as an adapter would do; nothing is installed or compiled here.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import Child, Outcome, env_path, run_one, run_supervised

HEADER = """FoamFile
{{
    format      ascii;
    class       {cls};
    object      {obj};
}}
"""


def foam_env(bashrc: str | None = None) -> dict[str, str]:
    """Return the environment after sourcing OpenFOAM's bashrc."""
    rc = bashrc or str(env_path("FOAM_BASHRC", "/opt/openfoam14/etc/bashrc"))
    out = run_supervised(
        ["bash", "-c", f"source {rc} >/dev/null 2>&1; env -0"], 60.0, check=True
    ).stdout
    env: dict[str, str] = {}
    for item in out.split("\0"):
        if "=" in item:
            k, v = item.split("=", 1)
            env[k] = v
    return env


def write_dict(path: Path, obj: str, body: str, cls: str = "dictionary") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HEADER.format(cls=cls, obj=obj) + body)


@dataclass
class RunResult:
    cmd: str
    outcome: Outcome  # read through succeeded() and exit_status()
    wall_s: float
    maxrss_mb: float
    log: str


def run(cmd: list[str], case: Path, env: dict[str, str], *, check: bool = True) -> RunResult:
    """Run one OpenFOAM tool in a case; record wall time and peak memory. A non-zero exit
    raises, unless ``check=False`` (see trial_children)."""
    log_path = case / f"log.{cmd[0]}"
    child = Child([*cmd, "-case", str(case)], env=env, log=log_path)
    out = run_one(child, deadline_s=3600.0, check=check)
    return RunResult(
        " ".join(cmd), out, out.wall_s, out.maxrss_mb, log_path.read_text(errors="replace")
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
