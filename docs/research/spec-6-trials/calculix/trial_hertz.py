"""Trial (f): Hertz line contact, elastic cylinder pressed on an elastic block,
plane strain, CalculiX face-to-face contact vs Hertz.

Half model (symmetry at x = 0). Cylinder radius R = 10 mm (a quarter disc
centred at (0, R)), block 10 x 10 mm below y = 0, both steel E = 210000 MPa,
nu = 0.3, CPE8 elements, thickness 1 mm. The top edge of the quarter disc is
moved down by a prescribed displacement; the line load F' is the summed
reaction (doubled for the full model) per mm of length.
Named regions: "cyl", "block", "cyl_arc" (slave), "block_top" (master),
"cyl_top", "sym", "block_bottom".

Known answer (Hertz line contact; Johnson, Contact Mechanics, Cambridge 1985,
section 4.2, eqs. 4.43 and 4.45):
    1/E* = (1 - nu1^2)/E1 + (1 - nu2^2)/E2
    b = sqrt(4 F' R / (pi E*))        half-width of the contact strip
    p0 = 2 F' / (pi b)                peak pressure
Relevant to the rolling-mill reference case: roll flattening is the same
line-contact problem (Hitchcock's formula builds on it).

Install: see ccxlib.py. Run:
    /tmp/gmsh-venv/bin/python trial_hertz.py > output_hertz.txt
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import ccxlib
import gmsh

R, E, NU = 10.0, 210000.0, 0.3
RUNS = ccxlib.runs_folder()


def build(fine: float) -> ccxlib.Mesh:
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    occ = gmsh.model.occ
    disk = occ.addDisk(0, R, 0, R, R)
    box = occ.addRectangle(0, 0, 0, R, R)
    cyl, _ = occ.intersect([(2, disk)], [(2, box)])
    block = occ.addRectangle(0, -10, 0, 10, 10)
    occ.synchronize()
    eps = 1e-6
    cyl_tag = cyl[0][1]

    def curves(x0: float, y0: float, x1: float, y1: float) -> list[int]:
        return [
            t
            for _, t in gmsh.model.getEntitiesInBoundingBox(
                x0 - eps, y0 - eps, -eps, x1 + eps, y1 + eps, eps, 1
            )
        ]

    cyl_curves = [t for _, t in gmsh.model.getBoundary([(2, cyl_tag)], oriented=False)]
    arc = [c for c in cyl_curves if gmsh.model.getType(1, c) != "Line"]
    groups = {
        "cyl_arc": arc,
        "cyl_top": [c for c in curves(0, R, R, R) if c in cyl_curves],
        "block_top": [c for c in curves(0, 0, 10, 0) if c not in cyl_curves],
        "block_bottom": curves(0, -10, 10, -10),
        "sym": curves(0, -10, 0, R),
    }
    for name, tags in groups.items():
        gmsh.model.setPhysicalName(1, gmsh.model.addPhysicalGroup(1, tags), name)
    gmsh.model.setPhysicalName(2, gmsh.model.addPhysicalGroup(2, [cyl_tag]), "cyl")
    gmsh.model.setPhysicalName(2, gmsh.model.addPhysicalGroup(2, [block]), "block")
    fd = gmsh.model.mesh.field.add("Distance")
    p = occ.addPoint(0, 0, 0)
    occ.synchronize()
    gmsh.model.mesh.field.setNumbers(fd, "PointsList", [p])
    ft = gmsh.model.mesh.field.add("Threshold")
    gmsh.model.mesh.field.setNumber(ft, "InField", fd)
    gmsh.model.mesh.field.setNumber(ft, "SizeMin", fine)
    gmsh.model.mesh.field.setNumber(ft, "SizeMax", 1.0)
    gmsh.model.mesh.field.setNumber(ft, "DistMin", 0.4)
    gmsh.model.mesh.field.setNumber(ft, "DistMax", 4.0)
    gmsh.model.mesh.field.setAsBackgroundMesh(ft)
    gmsh.option.setNumber("Mesh.MeshSizeExtendFromBoundary", 0)
    gmsh.option.setNumber("Mesh.MeshSizeFromPoints", 0)
    gmsh.option.setNumber("Mesh.Algorithm", 8)
    gmsh.option.setNumber("Mesh.RecombineAll", 1)
    gmsh.option.setNumber("Mesh.SecondOrderIncomplete", 1)
    gmsh.model.mesh.generate(2)
    gmsh.model.mesh.setOrder(2)
    mesh = ccxlib.mesh_from_gmsh(2)
    gmsh.finalize()
    return mesh


def deck(wd: Path, mesh: ccxlib.Mesh, delta: float, kind: str) -> None:
    with open(wd / "job.inp", "w") as f:
        ccxlib.write_mesh(f, mesh, "CPE8")
        f.write(f"*MATERIAL, NAME=STEEL\n*ELASTIC\n{E}, {NU}\n")
        f.write("*SOLID SECTION, ELSET=cyl, MATERIAL=STEEL\n1.\n")
        f.write("*SOLID SECTION, ELSET=block, MATERIAL=STEEL\n1.\n")
        f.write("*SURFACE INTERACTION, NAME=SI\n")
        if kind == "SURFACE TO SURFACE":
            f.write("*SURFACE BEHAVIOR, PRESSURE-OVERCLOSURE=LINEAR\n1.e7\n")
        f.write(f"*CONTACT PAIR, INTERACTION=SI, TYPE={kind}\nS_cyl_arc, S_block_top\n")
        f.write("*BOUNDARY\nsym, 1, 1\nblock_bottom, 1, 2\n")
        f.write(
            f"*STEP, NLGEOM=NO, INC=200\n*STATIC\n0.1, 1.\n*BOUNDARY\ncyl_top, 2, 2, {-delta}\n"
        )
        f.write("*NODE PRINT, NSET=cyl_top, TOTALS=ONLY\nRF\n*NODE FILE\nU\n*EL FILE\nS\n")
        f.write("*CONTACT FILE\nCSTR, CDIS\n*END STEP\n")


def main() -> None:
    print(ccxlib.ccx_version())
    estar = 1 / (2 * (1 - NU**2) / E)
    print(f"E* = {estar:.2f} MPa, R = {R} mm (cylinder on flat: R* = R)")
    for kind in ("SURFACE TO SURFACE", "MORTAR"):
        for fine in (0.02, 0.01):
            wd = RUNS / f"hertz_{kind.split()[0].lower()}_{fine}"
            wd.mkdir(parents=True, exist_ok=True)
            mesh = build(fine)
            deck(wd, mesh, 0.01, kind)
            r = ccxlib.run_ccx(wd, check=False)  # exit: MORTAR fails in ccx 2.21 and 2.24; recorded
            print(f"{kind} fine size {fine}: {ccxlib.resource_line(r, mesh)}")
            if not ccxlib.ran(r):
                print("  ccx failed; last lines:", " | ".join(r.stdout.strip().splitlines()[-4:]))
                continue
            tot = ccxlib.dat_table(wd / "job.dat", r"total force", last=True)
            fy = -2 * tot[-1][1]  # full model, per mm
            b = math.sqrt(4 * fy * R / (math.pi * estar))
            p0 = 2 * fy / (math.pi * b)
            stress = ccxlib.read_frd(wd / "job.frd")["STRESS"][-1]
            surf = [n for n in mesh.nsets["block_top"]]
            prof = sorted((mesh.nodes[n][0], -stress[n][1]) for n in surf if n in stress)
            pmax = max(v for _, v in prof)
            loaded = [x for x, v in prof if v > 0.01 * pmax]
            # half-width from the last node carrying pressure, refined to the next node
            print(f"  F' = {fy:.2f} N/mm; Hertz: b = {b:.4f} mm, p0 = {p0:.1f} MPa")
            print(
                "  ccx: peak -sigma_yy on block surface = "
                f"{pmax:.1f} MPa ({(pmax / p0 - 1) * 100:+.2f} %); "
                f"loaded strip edge between x = {max(loaded):.4f} and the next node; "
                f"block surface nodes in strip = {len(loaded)}"
            )
            cont = ccxlib.read_frd(wd / "job.frd").get("CONTACT")
            if cont:
                cp = max(v[3] for v in cont[-1].values() if len(v) > 3)
                print(
                    f"  ccx contact output CPRESS max = {cp:.1f} MPa ({(cp / p0 - 1) * 100:+.2f} %)"
                )
            sys.stdout.flush()


if __name__ == "__main__":
    main()
