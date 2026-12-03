"""Trial (e): heated bar with fixed ends (thermal stress), and a heat transfer
check: a fin with convection on its sides (conduction + *FILM).

(e1) Bar 100 x 10 x 10 mm, C3D20R, u_x held on both end faces, rigid-body
motion removed at two corner nodes, lateral faces free. Heated uniformly from
20 to 120 C. Steel E = 210000 MPa, nu = 0.3, alpha = 12e-6 /K.
Known answer: sigma_xx = -E alpha dT, other stresses zero (any strength of
materials text, e.g. Timoshenko and Goodier, Theory of Elasticity, 3rd ed.
1970, section 150, or Gere and Goodno, Mechanics of Materials, section 2.5).

(e2) Same bar as a fin (DC3D20 heat transfer elements), base face held at
100 C above ambient, convection h = 25 W/(m^2 K) on the four sides, tip
adiabatic, k = 50 W/(m K). Units W, mm, K.
Known answer: T(x) - T_inf = theta_b cosh(m (L - x)) / cosh(m L), m = sqrt(h P / (k A))
(Incropera, DeWitt, Bergman and Lavine, Fundamentals of Heat and Mass Transfer,
6th ed. 2007, table 3.4 case B).

Install: see ccxlib.py. Run:
    /tmp/gmsh-venv/bin/python trial_thermal.py > output_thermal.txt
"""

from __future__ import annotations

import math
import os
from pathlib import Path

import ccxlib
import gmsh
import numpy as np

L, H, B = 100.0, 10.0, 10.0
E, NU, ALPHA, DT = 210000.0, 0.3, 12e-6, 100.0
K_COND, H_FILM, THETA_B = 0.05, 25e-6, 100.0  # W/(mm K), W/(mm^2 K), K
RUNS = Path(os.environ.get("TRIAL_RUNS", "/tmp/ithax-ccx-runs"))


def build(size: float) -> ccxlib.Mesh:
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.occ.addBox(0, 0, 0, L, H, B)
    gmsh.model.occ.synchronize()
    eps = 1e-6
    faces = {
        "end_a": gmsh.model.getEntitiesInBoundingBox(-eps, -eps, -eps, eps, H + eps, B + eps, 2),
        "end_b": gmsh.model.getEntitiesInBoundingBox(
            L - eps, -eps, -eps, L + eps, H + eps, B + eps, 2
        ),
    }
    ends = {t for v in faces.values() for _, t in v}
    faces["sides"] = [(2, t) for _, t in gmsh.model.getEntities(2) if t not in ends]
    for name, ents in faces.items():
        gmsh.model.setPhysicalName(2, gmsh.model.addPhysicalGroup(2, [t for _, t in ents]), name)
    gmsh.model.setPhysicalName(3, gmsh.model.addPhysicalGroup(3, [1]), "bar")
    for _, c in gmsh.model.getEntities(1):
        x0, y0, z0, x1, y1, z1 = gmsh.model.getBoundingBox(1, c)
        gmsh.model.mesh.setTransfiniteCurve(c, round(max(x1 - x0, y1 - y0, z1 - z0) / size) + 1)
    for _, s in gmsh.model.getEntities(2):
        gmsh.model.mesh.setTransfiniteSurface(s)
        gmsh.model.mesh.setRecombine(2, s)
    gmsh.model.mesh.setTransfiniteVolume(1)
    gmsh.option.setNumber("Mesh.SecondOrderIncomplete", 1)
    gmsh.model.mesh.generate(3)
    gmsh.model.mesh.setOrder(2)
    mesh = ccxlib.mesh_from_gmsh(3)
    gmsh.finalize()

    def near(q: tuple[float, float, float]) -> int:
        return min(mesh.nodes, key=lambda n: float(np.linalg.norm(mesh.nodes[n] - np.array(q))))

    mesh.nsets["corner_o"] = [near((0, 0, 0))]
    mesh.nsets["corner_y"] = [near((0, H, 0))]
    return mesh


def stress_deck(wd: Path, mesh: ccxlib.Mesh) -> None:
    with open(wd / "job.inp", "w") as f:
        ccxlib.write_mesh(f, mesh, "C3D20R")
        f.write(f"*MATERIAL, NAME=STEEL\n*ELASTIC\n{E}, {NU}\n*EXPANSION, ZERO=20.\n{ALPHA}\n")
        f.write("*SOLID SECTION, ELSET=bar, MATERIAL=STEEL\n")
        f.write("*BOUNDARY\nend_a, 1, 1\nend_b, 1, 1\ncorner_o, 2, 3\ncorner_y, 3, 3\n")
        f.write("*INITIAL CONDITIONS, TYPE=TEMPERATURE\nNALL, 20.\n")
        f.write(
            f"*STEP\n*STATIC\n*TEMPERATURE\nNALL, {20.0 + DT}\n*EL "
            "FILE\nS\n*NODE FILE\nU\n*END STEP\n"
        )


def fin_deck(wd: Path, mesh: ccxlib.Mesh) -> None:
    with open(wd / "job.inp", "w") as f:
        ccxlib.write_mesh(f, mesh, "DC3D20")
        f.write(f"*MATERIAL, NAME=STEEL\n*CONDUCTIVITY\n{K_COND}\n")
        f.write("*SOLID SECTION, ELSET=bar, MATERIAL=STEEL\n")
        f.write("*INITIAL CONDITIONS, TYPE=TEMPERATURE\nNALL, 0.\n")
        f.write(f"*BOUNDARY\nend_a, 11, 11, {THETA_B}\n")
        f.write("*STEP\n*HEAT TRANSFER, STEADY STATE\n*FILM\n")
        for e, k in mesh.surfaces["sides"]:
            f.write(f"{e}, F{k}, 0., {H_FILM}\n")
        f.write("*NODE FILE\nNT\n*NODE PRINT, NSET=end_b\nNT\n*END STEP\n")


def main() -> None:
    print(ccxlib.ccx_version())
    sig = -E * ALPHA * DT
    m = math.sqrt(H_FILM * 2 * (H + B) / (K_COND * H * B))
    t_tip = THETA_B / math.cosh(m * L)
    print(
        f"Known: sigma_xx = -E alpha dT = {sig:.3f} MPa; "
        f"fin tip theta = {t_tip:.4f} K (mL = {m * L:.4f})"
    )
    for size in (5.0, 2.5):
        mesh = build(size)
        wd = RUNS / f"thermal_stress_{size}"
        wd.mkdir(parents=True, exist_ok=True)
        stress_deck(wd, mesh)
        r = ccxlib.run_ccx(wd)
        s = np.array(list(ccxlib.read_frd(wd / "job.frd")["STRESS"][0].values()))
        print(f"thermal stress size {size}: {ccxlib.resource_line(r, mesh)}")
        print(
            f"  sigma_xx min {s[:, 0].min():.3f} max {s[:, 0].max():.3f} MPa "
            f"({(s[:, 0].mean() / sig - 1) * 100:+.4f} % mean vs exact); "
            f"max |sigma_yy|, |sigma_zz|, |tau| = {np.abs(s[:, 1:]).max():.2e} MPa"
        )
        wd = RUNS / f"fin_{size}"
        wd.mkdir(parents=True, exist_ok=True)
        fin_deck(wd, mesh)
        r = ccxlib.run_ccx(wd)
        rows = ccxlib.dat_table(wd / "job.dat", r"temperatures")
        tip = float(np.mean([row[1] for row in rows]))
        print(f"fin size {size}: {ccxlib.resource_line(r, mesh)}")
        print(
            f"  mean tip theta = {tip:.4f} K ({(tip / t_tip - 1) * 100:+.3f} % vs 1D fin formula)"
        )


if __name__ == "__main__":
    main()
