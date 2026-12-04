"""Spec 6 trial: reading CalculiX results (.frd) into the common result format (.vtu).

Runs the plate with a hole of ../estimation/trial_ccx_validate.py (mesh size 3 mm, SPOOLES)
twice: once with *NODE FILE U and *EL FILE S, once with *NODE FILE U only. Each time it:
1. converts job.frd to .vtu with ccx2paraview 3.2.0 (GPL-3.0), run as a separate process;
2. reads the .vtu with PyVista and lists the arrays, cell types and point count;
3. checks the displacements survived: the x displacement of the loaded-end nodes in the
   .vtu against the same nodes' values that ccx printed to job.dat (*NODE PRINT).
Then it tries ccx's Exodus output (`ccx -i job -o exo`), which only some ccx builds have.

Install: as ../estimation/trial_ccx_scaling.py, plus in the same venv
    uv pip install ccx2paraview==3.2.0 pyvista==0.49.3      (numpy 2.5.5 was installed)
Run (from this folder):
    <venv>/bin/python trial_frd.py > output_frd.txt
"""

import re
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pyvista as pv

sys.path.insert(0, str(Path(__file__).parent.parent / "estimation"))
sys.dont_write_bytecode = True
import trial_ccx_scaling as base  # noqa: E402
import trial_ccx_validate as plate  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import exit_status, run_supervised  # noqa: E402


def check(work: Path, vtu: Path) -> None:
    grid = pv.read(vtu)
    types = sorted({int(c) for c in grid.celltypes})
    print(
        f"  pyvista: {grid.n_points} points, {grid.n_cells} cells, cell types {types}, "
        f"point arrays {list(grid.point_data)}, cell arrays {list(grid.cell_data)}"
    )
    dat = (work / "job.dat").read_text()
    pattern = re.compile(r"\s+\d+(\s+[-+\dE.]+){3}$")
    ux_dat = np.array([float(ln.split()[1]) for ln in dat.splitlines() if pattern.match(ln)])
    disp = next(k for k in grid.point_data if k.upper().startswith("U"))
    at_end = np.isclose(grid.points[:, 0], 100.0)
    ux_vtu = grid.point_data[disp][at_end, 0]
    print(
        f"  loaded end: {len(ux_dat)} nodes in job.dat, {at_end.sum()} points in .vtu; "
        f"mean ux dat={ux_dat.mean():.9e} vtu={ux_vtu.mean():.9e}; "
        f"max ux dat={ux_dat.max():.9e} vtu={ux_vtu.max():.9e}"
    )


def convert(work: Path) -> None:
    for old in work.glob("job*.vtu"):
        old.unlink()
    t = time.perf_counter()
    cmd = [sys.executable, "-m", "ccx2paraview", str(work / "job.frd"), "vtu"]
    p = run_supervised(
        cmd, 600.0, check=False
    )  # exit: ccx2paraview 3.2.0 crashes on stresses; recorded
    vtus = sorted(work.glob("job*.vtu"))
    err = (p.stderr.strip().splitlines() or [""])[-1]
    print(
        f"  ccx2paraview exit {exit_status(p)} in {time.perf_counter() - t:.2f} s -> "
        f"{[(v.name, v.stat().st_size) for v in vtus]} {err[:160]}"
    )
    if vtus:
        check(work, vtus[-1])


def main() -> None:
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)
        nodes, _, ntip = plate.mesh(3.0, work / "mesh.inp")
        job = work / "job.inp"
        for outputs, label in (("U\n*EL FILE\nS", "U and element S"), ("U", "U only")):
            plate.deck(work / "mesh.inp", job, "SPOOLES", ntip)
            job.write_text(
                job.read_text().replace("*END STEP", f"*NODE FILE\n{outputs}\n*END STEP")
            )
            secs, _, rss, _ = base.run(job, 1)
            size = (work / "job.frd").stat().st_size
            print(
                f"ccx 2.21, {label}: {nodes} nodes, {secs:.2f} s, {rss / 1024:.1f} MB; "
                f"job.frd {size} bytes"
            )
            convert(work)
        p = run_supervised(["ccx", "-i", "job", "-o", "exo"], 600.0, cwd=work)
        exo = list(work.glob("*.exo"))
        tail = " | ".join(p.stdout.strip().splitlines()[-2:])
        print(
            f"ccx -o exo: exit {exit_status(p)}, .exo files {[e.name for e in exo]}; "
            f"last lines: {tail[:200]}"
        )


if __name__ == "__main__":
    main()
