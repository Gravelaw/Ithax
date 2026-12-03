"""Trial (a): cantilever beam under an end load, CalculiX vs beam theory.

Path tested: Gmsh OCC box -> STEP file in the run folder -> STEP re-imported ->
faces named by physical groups ("clamped_end", "loaded_end", "beam") ->
mesh (C3D20R hexahedra or C3D10 tetrahedra, two sizes each) -> ccx input
deck -> ccx as a separate process -> tip deflection from the .dat file.

Units: mm, N, MPa. Steel E = 210000 MPa, nu = 0.3. L = 100, h = b = 10, P = 100 N.
Known answers: Euler-Bernoulli d = P L^3 / (3 E I); Timoshenko adds P L / (k G A)
with Cowper's shear coefficient k = 10 (1 + nu) / (12 + 11 nu) for a rectangle
(Cowper 1966, J. Appl. Mech. 33(2):335-340, doi:10.1115/1.3625046).

Install: see ccxlib.py. Run:
    /tmp/gmsh-venv/bin/python trial_cantilever.py > output_cantilever.txt
Run folders are created under $TRIAL_RUNS (default: /tmp/ithax-ccx-runs).
"""

from __future__ import annotations

import os
from pathlib import Path

import ccxlib
import gmsh
import numpy as np

L, H, B, P = 100.0, 10.0, 10.0, 100.0
E, NU = 210000.0, 0.3
RUNS = Path(os.environ.get("TRIAL_RUNS", "/tmp/ithax-ccx-runs"))


def build(workdir: Path, kind: str, size: float) -> ccxlib.Mesh:
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("beam")
    gmsh.model.occ.addBox(0, 0, 0, L, H, B)
    gmsh.model.occ.synchronize()
    step = workdir / "beam.step"
    with ccxlib.stdout_to_stderr():
        gmsh.write(str(step))
    gmsh.clear()
    gmsh.model.add("beam_from_step")
    with ccxlib.stdout_to_stderr():
        gmsh.model.occ.importShapes(str(step))
    gmsh.model.occ.synchronize()
    eps = 1e-6
    clamped = gmsh.model.getEntitiesInBoundingBox(-eps, -eps, -eps, eps, H + eps, B + eps, 2)
    loaded = gmsh.model.getEntitiesInBoundingBox(L - eps, -eps, -eps, L + eps, H + eps, B + eps, 2)
    vols = gmsh.model.getEntities(3)
    gmsh.model.setPhysicalName(
        2, gmsh.model.addPhysicalGroup(2, [t for _, t in clamped]), "clamped_end"
    )
    gmsh.model.setPhysicalName(
        2, gmsh.model.addPhysicalGroup(2, [t for _, t in loaded]), "loaded_end"
    )
    gmsh.model.setPhysicalName(3, gmsh.model.addPhysicalGroup(3, [t for _, t in vols]), "beam")
    if kind == "hex20":
        for _, c in gmsh.model.getEntities(1):
            x0, y0, z0, x1, y1, z1 = gmsh.model.getBoundingBox(1, c)
            length = max(x1 - x0, y1 - y0, z1 - z0)
            gmsh.model.mesh.setTransfiniteCurve(c, round(length / size) + 1)
        for _, s in gmsh.model.getEntities(2):
            gmsh.model.mesh.setTransfiniteSurface(s)
            gmsh.model.mesh.setRecombine(2, s)
        gmsh.model.mesh.setTransfiniteVolume(vols[0][1])
        gmsh.option.setNumber("Mesh.SecondOrderIncomplete", 1)
    else:
        gmsh.option.setNumber("Mesh.MeshSizeMin", size)
        gmsh.option.setNumber("Mesh.MeshSizeMax", size)
    gmsh.model.mesh.generate(3)
    gmsh.model.mesh.setOrder(2)
    mesh = ccxlib.mesh_from_gmsh(3)
    gmsh.finalize()
    return mesh


def deck(workdir: Path, mesh: ccxlib.Mesh, eltype: str) -> None:
    ref = max(mesh.nodes) + 1
    with open(workdir / "job.inp", "w") as f:
        f.write("*HEADING\nCantilever, Ithax spec 6 trial\n")
        ccxlib.write_mesh(f, mesh, eltype)
        f.write(f"*NODE, NSET=REF\n{ref}, {L}, {H / 2}, {B / 2}\n")
        f.write("*MATERIAL, NAME=STEEL\n*ELASTIC\n210000., 0.3\n")
        f.write("*SOLID SECTION, ELSET=beam, MATERIAL=STEEL\n")
        f.write(
            f"*COUPLING, REF NODE={ref}, SURFACE=S_loaded_end, "
            "CONSTRAINT NAME=LOAD\n*DISTRIBUTING\n1, 3\n"
        )
        f.write("*BOUNDARY\nclamped_end, 1, 3\n")
        f.write(f"*STEP\n*STATIC\n*CLOAD\n{ref}, 2, {-P}\n")
        f.write("*NODE PRINT, NSET=loaded_end\nU\n*NODE FILE\nU\n*EL FILE\nS\n*END STEP\n")


def main() -> None:
    print(ccxlib.ccx_version())
    i_ = B * H**3 / 12
    g = E / (2 * (1 + NU))
    k = 10 * (1 + NU) / (12 + 11 * NU)
    d_eb = P * L**3 / (3 * E * i_)
    d_timo = d_eb + P * L / (k * g * B * H)
    print(f"Known: Euler-Bernoulli {d_eb:.6f} mm, Timoshenko (k={k:.4f}) {d_timo:.6f} mm")
    for kind, eltype, sizes in (("hex20", "C3D20R", (5.0, 2.5)), ("tet10", "C3D10", (5.0, 2.5))):
        for size in sizes:
            wd = RUNS / f"cantilever_{kind}_{size}"
            wd.mkdir(parents=True, exist_ok=True)
            mesh = build(wd, kind, size)
            deck(wd, mesh, eltype)
            r = ccxlib.run_ccx(wd)
            rows = ccxlib.dat_table(wd / "job.dat", r"displacements \(vx,vy,vz\)")
            uy = np.mean([row[2] for row in rows])
            print(f"{eltype} size {size}: {ccxlib.resource_line(r, mesh)}")
            print(
                f"  mean tip uy = {-uy:.6f} mm; vs EB {(-uy / d_eb - 1) * 100:+.2f} %, "
                f"vs Timoshenko {(-uy / d_timo - 1) * 100:+.2f} %"
            )
            print(f"  run folder files: {sorted(p.name for p in wd.iterdir())}")


if __name__ == "__main__":
    main()
