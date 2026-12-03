"""Trial (b): plate with a circular hole in tension, CalculiX CPS8 vs Kt.

Quarter model in plane stress. Plate width W = 100 mm (half 50), half length
150 mm, hole diameter d = 20 mm (d/W = 0.2), thickness 1 mm, remote stress
sigma = 100 MPa along x, applied as a negative pressure on the far edge.
Named regions: "hole", "sym_x" (x = 0), "sym_y" (y = 0), "far_end", "plate".

Known answer: Heywood's formula as given in Pilkey and Pilkey, Peterson's Stress
Concentration Factors, 3rd ed., Wiley 2008, chart 4.1 (finite-width plate with a
central circular hole in uniaxial tension):
    Kt_n = 2 + 0.284 (1 - d/W) - 0.600 (1 - d/W)^2 + 1.32 (1 - d/W)^3   (net section)
    Kt_g = Kt_n / (1 - d/W)                                              (gross section)
The infinite-plate value is 3 (Kirsch 1898).

Install: see ccxlib.py. Run:
    /tmp/gmsh-venv/bin/python trial_plate_hole.py > output_plate_hole.txt
"""

from __future__ import annotations

import os
from pathlib import Path

import ccxlib
import gmsh

W2, L2, R, SIG = 50.0, 150.0, 10.0, 100.0
RUNS = Path(os.environ.get("TRIAL_RUNS", "/tmp/ithax-ccx-runs"))


def build(hole_size: float) -> ccxlib.Mesh:
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    occ = gmsh.model.occ
    rect = occ.addRectangle(0, 0, 0, L2, W2)
    disk = occ.addDisk(0, 0, 0, R, R)
    occ.cut([(2, rect)], [(2, disk)])
    occ.synchronize()
    eps = 1e-6

    def curves(x0: float, y0: float, x1: float, y1: float) -> list[int]:
        return [
            t
            for _, t in gmsh.model.getEntitiesInBoundingBox(
                x0 - eps, y0 - eps, -eps, x1 + eps, y1 + eps, eps, 1
            )
        ]

    groups = {
        "hole": curves(0, 0, R, R),
        "sym_x": curves(0, R, 0, W2),
        "sym_y": curves(R, 0, L2, 0),
        "far_end": curves(L2, 0, L2, W2),
    }
    for name, tags in groups.items():
        gmsh.model.setPhysicalName(1, gmsh.model.addPhysicalGroup(1, tags), name)
    surf = [t for _, t in gmsh.model.getEntities(2)]
    gmsh.model.setPhysicalName(2, gmsh.model.addPhysicalGroup(2, surf), "plate")
    # size field: fine at the hole, coarse far away
    fd = gmsh.model.mesh.field.add("Distance")
    gmsh.model.mesh.field.setNumbers(fd, "CurvesList", groups["hole"])
    ft = gmsh.model.mesh.field.add("Threshold")
    gmsh.model.mesh.field.setNumber(ft, "InField", fd)
    gmsh.model.mesh.field.setNumber(ft, "SizeMin", hole_size)
    gmsh.model.mesh.field.setNumber(ft, "SizeMax", 5.0)
    gmsh.model.mesh.field.setNumber(ft, "DistMin", 2.0)
    gmsh.model.mesh.field.setNumber(ft, "DistMax", 40.0)
    gmsh.model.mesh.field.setAsBackgroundMesh(ft)
    gmsh.option.setNumber("Mesh.MeshSizeExtendFromBoundary", 0)
    gmsh.option.setNumber("Mesh.Algorithm", 8)  # frontal-Delaunay for quads
    gmsh.option.setNumber("Mesh.RecombineAll", 1)
    gmsh.option.setNumber("Mesh.SecondOrderIncomplete", 1)
    gmsh.model.mesh.generate(2)
    gmsh.model.mesh.setOrder(2)
    mesh = ccxlib.mesh_from_gmsh(2)
    gmsh.finalize()
    return mesh


def deck(wd: Path, mesh: ccxlib.Mesh, eltype: str) -> None:
    with open(wd / "job.inp", "w") as f:
        f.write("*HEADING\nPlate with hole, Ithax spec 6 trial\n")
        ccxlib.write_mesh(f, mesh, eltype)
        f.write("*MATERIAL, NAME=STEEL\n*ELASTIC\n210000., 0.3\n")
        f.write("*SOLID SECTION, ELSET=plate, MATERIAL=STEEL\n1.\n")
        f.write("*BOUNDARY\nsym_x, 1, 1\nsym_y, 2, 2\n")
        f.write("*STEP\n*STATIC\n*DLOAD\n")
        for e, k in mesh.surfaces["far_end"]:
            f.write(f"{e}, P{k}, {-SIG}\n")
        f.write("*NODE FILE\nU\n*EL FILE\nS\n*END STEP\n")


def main() -> None:
    print(ccxlib.ccx_version())
    a = 1 - 2 * R / (2 * W2)
    kt_n = 2 + 0.284 * a - 0.600 * a**2 + 1.32 * a**3
    kt_g = kt_n / a
    print(
        f"Known (Heywood, Peterson chart 4.1), d/W = {1 - a:.2f}: "
        f"Kt_net = {kt_n:.4f}, Kt_gross = {kt_g:.4f}"
    )
    for eltype in ("CPS8",):
        for hs in (1.0, 0.5, 0.25):
            wd = RUNS / f"plate_{eltype}_{hs}"
            wd.mkdir(parents=True, exist_ok=True)
            mesh = build(hs)
            deck(wd, mesh, eltype)
            r = ccxlib.run_ccx(wd)
            res = ccxlib.read_frd(wd / "job.frd")
            nodes = ccxlib.frd_nodes(wd / "job.frd")
            stress = res["STRESS"][0]
            # node at the top of the hole: x = 0, y = R (on the 2D mesh)
            top = min(mesh.nodes, key=lambda n: abs(mesh.nodes[n][0]) + abs(mesh.nodes[n][1] - R))
            sxx = stress[top][0]
            smax = max(v[0] for v in stress.values())
            print(
                f"{eltype} hole size {hs}: {ccxlib.resource_line(r, mesh)}; frd nodes={len(nodes)}"
            )
            print(
                f"  sigma_xx at (0, R) = {sxx:.2f} MPa -> Kt_gross = {sxx / SIG:.4f} "
                f"({(sxx / SIG / kt_g - 1) * 100:+.2f} % vs "
                f"Heywood); max sigma_xx in model = {smax:.2f}"
            )


if __name__ == "__main__":
    main()
