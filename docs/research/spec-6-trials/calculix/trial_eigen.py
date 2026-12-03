"""Trials (c) and (d): simply supported beam frequency (*FREQUENCY) and pinned
column Euler buckling (*BUCKLE), CalculiX C3D20R vs Euler-Bernoulli.

Beam L = 200 mm, square section 10 x 10 mm (slenderness L/h = 20), steel
E = 210000 MPa, nu = 0.3, rho = 7.85e-9 t/mm^3. Supports are lines of nodes at
mid-height (y = h/2) across each end face, so the supports lie on the neutral
axis: both lines hold u_y and u_z; u_x is held only at the centre node of the
x = 0 line (holding u_x along the whole line would clamp bending about y). The support lines are
node sets picked by coordinates, because a box has no edge at mid-height (an
adapter would embed a curve in the end face and name it).

Known answers (Euler-Bernoulli; e.g. Timoshenko and Gere, Theory of Elastic
Stability, 2nd ed. 1961, section 2.1; Blevins, Formulas for Natural Frequency
and Mode Shape, 1979, table 8-1):
    f1 = (pi / (2 L^2)) sqrt(E I / (rho A))       simply supported
    P_cr = pi^2 E I / L^2                          pinned-pinned
Shear deformation and rotary inertia lower both by under 1 % at L/h = 20:
first-order Timoshenko correction f1 (1 - (1/2)(pi/L)^2 (I/A)(1 + E/(k G))) (Timoshenko,
Young and Weaver, Vibration Problems in Engineering, 4th ed. 1974, section 5.12) and
P_cr / (1 + P_cr/(k G A)) (Timoshenko and Gere 1961, section 2.16), k as Cowper 1966.

Install: see ccxlib.py. Run:
    /tmp/gmsh-venv/bin/python trial_eigen.py > output_eigen.txt
"""

from __future__ import annotations

import math
import os
from pathlib import Path

import ccxlib
import gmsh

L, H, B = 200.0, 10.0, 10.0
E, NU, RHO = 210000.0, 0.3, 7.85e-9
RUNS = Path(os.environ.get("TRIAL_RUNS", "/tmp/ithax-ccx-runs"))


def build(size: float) -> ccxlib.Mesh:
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.occ.addBox(0, 0, 0, L, H, B)
    gmsh.model.occ.synchronize()
    eps = 1e-6
    loaded = gmsh.model.getEntitiesInBoundingBox(L - eps, -eps, -eps, L + eps, H + eps, B + eps, 2)
    gmsh.model.setPhysicalName(
        2, gmsh.model.addPhysicalGroup(2, [t for _, t in loaded]), "loaded_end"
    )
    gmsh.model.setPhysicalName(3, gmsh.model.addPhysicalGroup(3, [1]), "beam")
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
    for name, x in (("pin_a", 0.0), ("pin_b", L)):
        mesh.nsets[name] = [
            n for n, p in mesh.nodes.items() if abs(p[0] - x) < 1e-6 and abs(p[1] - H / 2) < 1e-6
        ]
    mesh.nsets["pin_centre"] = [
        n for n in mesh.nsets["pin_a"] if abs(mesh.nodes[n][2] - B / 2) < 1e-6
    ]
    return mesh


def deck(wd: Path, mesh: ccxlib.Mesh, step: str) -> None:
    ref = max(mesh.nodes) + 1
    with open(wd / "job.inp", "w") as f:
        ccxlib.write_mesh(f, mesh, "C3D20R")
        f.write(f"*NODE, NSET=REF\n{ref}, {L}, {H / 2}, {B / 2}\n")
        f.write(f"*MATERIAL, NAME=STEEL\n*ELASTIC\n{E}, {NU}\n*DENSITY\n{RHO}\n")
        f.write("*SOLID SECTION, ELSET=beam, MATERIAL=STEEL\n")
        f.write(
            f"*COUPLING, REF NODE={ref}, SURFACE=S_loaded_end, "
            "CONSTRAINT NAME=LOAD\n*DISTRIBUTING\n1, 3\n"
        )
        f.write("*BOUNDARY\npin_a, 2, 3\npin_b, 2, 3\npin_centre, 1, 1\n")
        if step == "frequency":
            f.write("*STEP\n*FREQUENCY\n6\n*NODE FILE\nU\n*END STEP\n")
        else:
            f.write(f"*STEP\n*BUCKLE\n4\n*CLOAD\n{ref}, 1, -1.\n*NODE FILE\nU\n*END STEP\n")


def main() -> None:
    print(ccxlib.ccx_version())
    i_ = B * H**3 / 12
    a = B * H
    f1 = math.pi / (2 * L**2) * math.sqrt(E * i_ / (RHO * a))
    pcr = math.pi**2 * E * i_ / L**2
    print(
        f"Known: f1 = {f1:.3f} Hz (Euler-Bernoulli, simply "
        f"supported); P_cr = {pcr:.1f} N (Euler, pinned)"
    )
    k = 10 * (1 + NU) / (12 + 11 * NU)
    g = E / (2 * (1 + NU))
    f1_t = f1 * (1 - 0.5 * (math.pi / L) ** 2 * (i_ / a) * (1 + E / (k * g)))
    pcr_t = pcr / (1 + pcr / (k * g * a))
    print(
        f"With shear (k = {k:.4f}): f1 ~ {f1_t:.3f} Hz ({(f1_t / f1 - 1) * 100:+.2f} %), "
        f"P_cr = {pcr_t:.1f} N ({(pcr_t / pcr - 1) * 100:+.2f} %)"
    )
    for size in (5.0, 2.5):
        mesh = build(size)
        for step in ("frequency", "buckle"):
            wd = RUNS / f"eigen_{step}_{size}"
            wd.mkdir(parents=True, exist_ok=True)
            deck(wd, mesh, step)
            r = ccxlib.run_ccx(wd)
            print(f"{step} C3D20R size {size}: {ccxlib.resource_line(r, mesh)}")
            if step == "frequency":
                rows = ccxlib.dat_table(wd / "job.dat", r"MODE NO\s+EIGENVALUE")
                for row in rows[:3]:
                    print(
                        f"  mode {int(row[0])}: {row[3]:.3f} Hz "
                        f"({(row[3] / f1 - 1) * 100:+.2f} % vs EB)"
                    )
            else:
                rows = ccxlib.dat_table(wd / "job.dat", r"MODE NO\s+BUCKLING")
                for row in rows[:2]:
                    print(
                        f"  mode {int(row[0])}: factor {row[1]:.1f} N "
                        f"({(row[1] / pcr - 1) * 100:+.2f} % vs Euler)"
                    )


if __name__ == "__main__":
    main()
