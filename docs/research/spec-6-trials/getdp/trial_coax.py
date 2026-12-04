"""Spec 6 annex G / spec 7 "2D electromagnetics" trial: GetDP on a coaxial line.

The script meshes the cross-section with Gmsh's Python API, copies coax.pro into a temporary
run folder, runs `getdp` as a separate process and reads the energy it prints to a file.
The finite-element work is GetDP's; the script only computes the closed-form answer.

Install (outside the repository):
    apt-get install getdp                      # Ubuntu 24.04: 3.2.0+dfsg1-1.1build12
    uv venv -p 3.12 venv && VIRTUAL_ENV=$PWD/venv uv pip install gmsh==4.15.2
Run (from this folder):
    <venv>/bin/python -I trial_coax.py > output.txt

Geometry: inner conductor radius a = 1 mm, outer conductor radius b = 4 mm, vacuum between.
Electrostatics (gap only): v = 1 V on r = a, 0 on r = b.  C' = 2 W_e / V^2.
  Known: C' = 2 pi eps0 / ln(b/a).
Magnetostatics (disc and gap): current I = 1 A spread uniformly over the meshed inner disc,
  a_z = 0 on r = b (thin return conductor).  L' = 2 W_m / I^2.
  Known: L' = mu0/(2 pi) (ln(b/a) + 1/4), the 1/4 being the inner conductor's internal
  inductance per unit length, mu0/(8 pi) (e.g. Cheng, Field and Wave Electromagnetics,
  2nd ed., 1989, chapter 6, inductance of a coaxial transmission line).
First-order triangles; three mesh sizes.
"""

import math
import shutil
import sys
import tempfile
import time
from pathlib import Path

import gmsh

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import run_supervised

A, B, CURRENT, VOLT = 1.0e-3, 4.0e-3, 1.0, 1.0
EPS0, MU0 = 8.8541878128e-12, 4e-7 * math.pi
HERE = Path(__file__).resolve().parent


def mesh(path: Path, size: float) -> int:
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("coax")
    occ = gmsh.model.occ
    core = occ.addDisk(0, 0, 0, A, A)
    outer = occ.addDisk(0, 0, 0, B, B)
    occ.fragment([(2, outer)], [(2, core)])
    occ.synchronize()
    surfaces = gmsh.model.getEntities(2)
    for dim, tag in surfaces:
        mass = occ.getMass(dim, tag)
        gmsh.model.addPhysicalGroup(2, [tag], 10 if mass < math.pi * A**2 * 1.01 else 11)
    for dim, tag in gmsh.model.getEntities(1):
        length = occ.getMass(dim, tag)
        gmsh.model.addPhysicalGroup(1, [tag], 1 if length < 2 * math.pi * A * 1.01 else 2)
    gmsh.option.setNumber("Mesh.MeshSizeMax", size)
    gmsh.option.setNumber("Mesh.MshFileVersion", 2.2)
    gmsh.model.mesh.generate(2)
    triangles = len(gmsh.model.mesh.getElementsByType(2)[0])
    gmsh.write(str(path))
    gmsh.finalize()
    return triangles


def getdp(folder: Path, resolution: str, out: str) -> float:
    args = ["getdp", "coax.pro", "-msh", "coax.msh", "-solve", resolution, "-v", "2"]
    for name, value in (("a", A), ("b", B), ("I", CURRENT), ("V", VOLT)):
        args += ["-setnumber", name, repr(value)]
    run_supervised(args, 600.0, cwd=folder, check=True)
    return float((folder / out).read_text().split()[-1])


def main() -> None:
    version = run_supervised(["getdp", "--version"], 60.0)
    print(f"getdp {(version.stdout + version.stderr).strip()}, gmsh {gmsh.__version__}")
    c_known = 2 * math.pi * EPS0 / math.log(B / A)
    l_known = MU0 / (2 * math.pi) * (math.log(B / A) + 0.25)
    print(f"known C' {c_known:.9e} F/m, L' {l_known:.9e} H/m")
    for size in (0.5e-3, 0.25e-3, 0.125e-3):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            shutil.copy(HERE / "coax.pro", folder / "coax.pro")
            triangles = mesh(folder / "coax.msh", size)
            began = time.perf_counter()
            c = 2 * getdp(folder, "Elec", "We.txt") / VOLT**2
            ell = 2 * getdp(folder, "Mag", "Wm.txt") / CURRENT**2
            seconds = time.perf_counter() - began
        print(
            f"h {size:.3e} m, {triangles} triangles: C' {c:.9e} (rel {c / c_known - 1:+.2e}),"
            f" L' {ell:.9e} (rel {ell / l_known - 1:+.2e}); getdp time {seconds:.2f} s"
        )
    sys.stdout.flush()


if __name__ == "__main__":
    main()
