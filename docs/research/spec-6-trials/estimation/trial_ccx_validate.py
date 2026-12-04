"""Spec 6 trial: a second annex A shape to test the memory model fitted on the cantilever.

The plate with a circular hole in tension (spec 6 benchmark table): 100 x 40 x 5 mm, hole
radius 5 mm at the centre, x=0 face fixed in x (with y and z held at one corner line to
stop rigid motion, enough for a timing run), 100 N spread over the x=100 face nodes in +x.
Meshed with quadratic tetrahedra at four sizes, run with SPOOLES and ITERATIVE CHOLESKY on
one thread; nodes, equations, wall time and peak memory are printed as CSV, as
trial_ccx_scaling.py prints them. fit_estimator.py fits on the cantilever and predicts
these runs.

Install and run as trial_ccx_scaling.py (same venv, ccx 2.21):
    OMP_NUM_THREADS=1 <venv>/bin/python trial_ccx_validate.py > output_ccx_validate.txt
"""

import os
import sys
import tempfile
from pathlib import Path

import gmsh
import trial_ccx_scaling as base

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import run_supervised

SIZES = [3.0, 2.0, 1.4, 1.0]


def mesh(size: float, inp: Path) -> tuple[int, int, int]:
    gmsh.initialize(["-noenv"])
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("plate")
    box = gmsh.model.occ.addBox(0, -20, 0, 100, 40, 5)
    hole = gmsh.model.occ.addCylinder(50, 0, -1, 0, 0, 7, 5)
    gmsh.model.occ.cut([(3, box)], [(3, hole)])
    gmsh.model.occ.synchronize()
    fix = tip = 0
    for _, s in gmsh.model.getEntities(2):
        x0, _, _, x1, _, _ = gmsh.model.getBoundingBox(2, s)
        if x1 < 1e-6:
            fix = s
        elif x0 > 100 - 1e-6:
            tip = s
    gmsh.model.addPhysicalGroup(3, [v for _, v in gmsh.model.getEntities(3)], name="BEAM")
    fix_tag = gmsh.model.addPhysicalGroup(2, [fix], name="FIX")
    tip_tag = gmsh.model.addPhysicalGroup(2, [tip], name="TIP")
    gmsh.option.setNumber("Mesh.MeshSizeMax", size)
    gmsh.option.setNumber("Mesh.MeshSizeMin", size)
    gmsh.option.setNumber("Mesh.ElementOrder", 2)
    gmsh.option.setNumber("Mesh.SaveGroupsOfNodes", 1)
    gmsh.option.setNumber("Mesh.SaveAll", 0)
    gmsh.model.mesh.generate(3)
    nodes = len(gmsh.model.mesh.getNodes()[0])
    nfix = len(gmsh.model.mesh.getNodesForPhysicalGroup(2, fix_tag)[0])
    ntip = len(gmsh.model.mesh.getNodesForPhysicalGroup(2, tip_tag)[0])
    gmsh.write(str(inp))
    gmsh.finalize()
    return nodes, nfix, ntip


def deck(mesh_inp: Path, job: Path, solver: str, tip_nodes: int) -> None:
    job.write_text(
        base.volume_only(mesh_inp.read_text())
        + f"""
*NSET, NSET=CORNER
1
*MATERIAL, NAME=STEEL
*ELASTIC
210000., 0.3
*SOLID SECTION, ELSET=BEAM, MATERIAL=STEEL
*BOUNDARY
FIX, 1, 1, 0.
FIX, 3, 3, 0.
CORNER, 2, 2, 0.
*STEP
*STATIC, SOLVER={solver}
*CLOAD
TIP, 1, {100.0 / tip_nodes:.10e}
*NODE PRINT, NSET=TIP
U
*END STEP
"""
    )


def main() -> None:
    print(
        f"ccx: {run_supervised(['ccx', '-v'], 60.0, check=False).stdout.strip()}"  # exit: ccx -v exits 201
        f"; gmsh {gmsh.__version__}; threads=1; plate with hole"
    )
    print("solver,size_mm,nodes,equations,wall_s,cpu_s,peak_rss_mb,tip_uy_mm,load1")
    for size in SIZES:
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            nodes, nfix, ntip = mesh(size, work / "mesh.inp")
            neq = 3 * nodes - 2 * nfix - 1
            for name, card in base.SOLVERS.items():
                job = work / "job.inp"
                deck(work / "mesh.inp", job, card, ntip)
                secs, cpu, rss, uy = base.run(job, 1)
                print(
                    f"{name},{size},{nodes},{neq},{secs:.2f},{cpu:.2f},{rss / 1024:.1f},{uy:.6f},"
                    f"{os.getloadavg()[0]:.1f}",
                    flush=True,
                )


if __name__ == "__main__":
    main()
