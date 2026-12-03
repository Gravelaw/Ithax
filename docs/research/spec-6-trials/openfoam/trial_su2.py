"""Spec 6 annex B trial: SU2 incompressible solver on plane Poiseuille flow.

Writes a structured quadrilateral mesh in SU2's native format, a configuration
file, runs SU2_CFD as a subprocess, and reads restart_flow.csv. Known answer as
in trial_openfoam.py: u_max = 1.5 Um, dp/dx = -12 mu Um / h^2 (rho = 1).

Install: SU2 8.5.0 from conda-forge, e.g. with micromamba
  micromamba create -p ./su2env -c conda-forge su2=8.5.0
Run: python3 trial_su2.py /path/to/su2env/bin /path/to/scratch/dir > output_su2.txt
"""

from __future__ import annotations

import csv
import itertools
import os
import subprocess
import sys
import time
from pathlib import Path

H, LENGTH, UM, MU = 0.01, 0.2, 0.01, 1e-5


def write_mesh(path: Path, nx: int, ny: int) -> None:
    def node(i: int, j: int) -> int:
        return j * (nx + 1) + i

    lines = ["NDIME= 2", f"NELEM= {nx * ny}"]
    k = 0
    for j in range(ny):
        for i in range(nx):
            lines.append(
                f"9 {node(i, j)} {node(i + 1, j)} {node(i + 1, j + 1)} {node(i, j + 1)} {k}"
            )
            k += 1
    lines.append(f"NPOIN= {(nx + 1) * (ny + 1)}")
    for j in range(ny + 1):
        for i in range(nx + 1):
            lines.append(f"{LENGTH * i / nx:.12g} {H * j / ny:.12g} {node(i, j)}")
    markers = {
        "inlet": [(node(0, j), node(0, j + 1)) for j in range(ny)],
        "outlet": [(node(nx, j), node(nx, j + 1)) for j in range(ny)],
        "walls": [(node(i, 0), node(i + 1, 0)) for i in range(nx)]
        + [(node(i, ny), node(i + 1, ny)) for i in range(nx)],
    }
    lines.append(f"NMARK= {len(markers)}")
    for name, edges in markers.items():
        lines += [f"MARKER_TAG= {name}", f"MARKER_ELEMS= {len(edges)}"]
        lines += [f"3 {a} {b}" for a, b in edges]
    path.write_text("\n".join(lines) + "\n")


CONFIG = f"""
SOLVER= INC_NAVIER_STOKES
KIND_TURB_MODEL= NONE
MATH_PROBLEM= DIRECT
RESTART_SOL= NO
INC_NONDIM= DIMENSIONAL
INC_DENSITY_MODEL= CONSTANT
INC_DENSITY_INIT= 1.0
INC_VELOCITY_INIT= ( {UM}, 0.0, 0.0 )
VISCOSITY_MODEL= CONSTANT_VISCOSITY
MU_CONSTANT= {MU}
MARKER_HEATFLUX= ( walls, 0.0 )
INC_INLET_TYPE= VELOCITY_INLET
MARKER_INLET= ( inlet, 0.0, {UM}, 1.0, 0.0, 0.0 )
INC_OUTLET_TYPE= PRESSURE_OUTLET
MARKER_OUTLET= ( outlet, 0.0 )
NUM_METHOD_GRAD= GREEN_GAUSS
CFL_NUMBER= 50
ITER= 20000
LINEAR_SOLVER= FGMRES
LINEAR_SOLVER_PREC= ILU
LINEAR_SOLVER_ERROR= 1E-10
LINEAR_SOLVER_ITER= 20
CONV_NUM_METHOD_FLOW= FDS
MUSCL_FLOW= YES
SLOPE_LIMITER_FLOW= NONE
TIME_DISCRE_FLOW= EULER_IMPLICIT
CONV_FIELD= RMS_PRESSURE
CONV_RESIDUAL_MINVAL= -14
MESH_FILENAME= channel.su2
MESH_FORMAT= SU2
OUTPUT_FILES= ( RESTART_ASCII )
RESTART_FILENAME= restart_flow
SCREEN_OUTPUT= ( INNER_ITER, RMS_PRESSURE, RMS_VELOCITY-X )
SCREEN_WRT_FREQ_INNER= 500
"""


def main() -> None:
    bindir, root = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    env = dict(
        os.environ, PATH=f"{bindir}:{os.environ['PATH']}", OMPI_MCA_rmaps_base_oversubscribe="1"
    )
    for ny in (10, 20):
        nx = 10 * ny
        case = root / f"su2_channel_ny{ny}"
        case.mkdir(parents=True, exist_ok=True)
        write_mesh(case / "channel.su2", nx, ny)
        (case / "channel.cfg").write_text(CONFIG)
        t0 = time.perf_counter()
        with open(case / "log.SU2_CFD", "w") as log:
            p = subprocess.Popen(
                [str(bindir / "SU2_CFD"), "channel.cfg"],
                cwd=case,
                stdout=log,
                stderr=subprocess.STDOUT,
                env=env,
            )
            _, status, usage = os.wait4(p.pid, 0)
        wall = time.perf_counter() - t0
        code = os.waitstatus_to_exitcode(status)
        logtext = (case / "log.SU2_CFD").read_text(errors="replace")
        version = logtext.split("Release", 1)[1].split("|", 1)[0].strip()
        conv = "converged" if "All convergence criteria satisfied" in logtext else "NOT converged"
        print(
            f"ny={ny}: SU2 {version}; exit {code}, wall {wall:.2f} s, peak RSS {usage.ru_maxrss / 1024:.1f} MB, "
            f"cells {nx * ny}; {conv}"
        )
        with open(case / "restart_flow.csv") as fh:
            rows = list(csv.DictReader(fh, skipinitialspace=True))
        keys = {k.strip().strip('"'): k for k in rows[0]}

        def val(r: dict[str, str], name: str, keys: dict[str, str] = keys) -> float:
            return float(r[keys[name]])

        def at(x: float, y: float, rows: list[dict[str, str]] = rows) -> dict[str, str]:
            return min(rows, key=lambda row: (val(row, "x") - x) ** 2 + (val(row, "y") - y) ** 2)

        a, b, c = at(0.10, H / 2), at(0.18, H / 2), at(0.15, H / 2)
        dp = val(a, "Pressure") - val(b, "Pressure")
        dp_exact = 12 * MU * UM / H**2 * 0.08
        print(
            f"  centreline u at x=0.15: {val(c, 'Velocity_x'):.8f}, exact {1.5 * UM:.8f}, "
            f"rel. error {(val(c, 'Velocity_x') - 1.5 * UM) / (1.5 * UM):+.3e}"
        )
        print(
            f"  dp between x=0.10 and 0.18: {dp:.8e} Pa, exact {dp_exact:.8e}, "
            f"rel. error {(dp - dp_exact) / dp_exact:+.3e}"
        )
        # The uniform inlet velocity is imposed on nodes; the wall nodes are no-slip, so the
        # inflow is smaller than Um * h. Check against the mean velocity SU2 actually carries,
        # from the trapezoidal rule over the nodes of the section x = 0.15.
        sec = sorted(
            (val(r, "y"), val(r, "Velocity_x")) for r in rows if abs(val(r, "x") - 0.15) < 1e-9
        )
        um_sim = (
            sum((y2 - y1) * (u1 + u2) / 2 for (y1, u1), (y2, u2) in itertools.pairwise(sec)) / H
        )
        dp_sim_exact = 12 * MU * um_sim / H**2 * 0.08
        print(
            f"  mean velocity carried: {um_sim:.8f} (inlet Um {UM}); with it: u_max/Um "
            f"{val(c, 'Velocity_x') / um_sim:.6f} (exact 1.5), dp rel. error {(dp - dp_sim_exact) / dp_sim_exact:+.3e}"
        )


if __name__ == "__main__":
    main()
