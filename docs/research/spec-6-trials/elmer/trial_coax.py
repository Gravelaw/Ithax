"""Spec 6 annex G trial: Elmer (ElmerSolver 26.2) on the coaxial line of ../getdp.

The script meshes the cross-section with Gmsh's Python API, converts it with ElmerGrid,
fills coax.sif and runs ElmerSolver as a separate process, then reads the energies Elmer
prints. Elmer's MagnetoDynamics2D and StatElecSolve do the finite-element work; the
script computes only the closed-form answers and the meshed area of the core.

Install (outside the repository; Elmer has no Ubuntu 24.04 package and the CSC PPA did
not answer from the research container, so it is built from source, about 15 minutes):
    apt-get install gfortran libblas-dev liblapack-dev cmake
    git clone --branch release-26.2.1 --depth 1 https://github.com/ElmerCSC/elmerfem
    cmake elmerfem -B build -DCMAKE_INSTALL_PREFIX=$PWD/elmer -DWITH_MPI=FALSE \
      -DWITH_ElmerIce=FALSE -DWITH_ELMERGUI=FALSE -DCMAKE_BUILD_TYPE=Release
    make -C build -j4 install
    uv venv -p 3.12 venv && VIRTUAL_ENV=$PWD/venv uv pip install gmsh==4.15.2
Run (from this folder; the Elmer bin folder is the argument):
    <venv>/bin/python -I trial_coax.py $PWD/elmer/bin > output.txt

Case and known answers as ../getdp/trial_coax.py: a = 1 mm, b = 4 mm, vacuum, V = 1 V,
I = 1 A spread uniformly over the meshed core; C' = 2 pi eps0 / ln(b/a),
L' = mu0/(2 pi) (ln(b/a) + 1/4). Elmer's 2D energies are per metre of depth.
First-order triangles; three mesh sizes.
"""

import math
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import gmsh

A, B, CURRENT, VOLT = 1.0e-3, 4.0e-3, 1.0, 1.0
EPS0, MU0 = 8.8541878128e-12, 1.25663706212e-6
HERE = Path(__file__).resolve().parent


def core_area() -> float:
    """Area of the meshed core: the sum of its triangles' areas."""
    total = 0.0
    for tag in gmsh.model.getEntitiesForPhysicalGroup(2, 10):
        types, _, nodes = gmsh.model.mesh.getElements(2, tag)
        for kind, conn in zip(types, nodes, strict=False):
            assert kind == 2
            for i in range(0, len(conn), 3):
                p = [gmsh.model.mesh.getNode(int(n))[0] for n in conn[i : i + 3]]
                total += (
                    abs(
                        (p[1][0] - p[0][0]) * (p[2][1] - p[0][1])
                        - (p[2][0] - p[0][0]) * (p[1][1] - p[0][1])
                    )
                    / 2
                )
    return float(total)


def mesh(path: Path, size: float) -> tuple[int, float]:
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("coax")
    occ = gmsh.model.occ
    core = occ.addDisk(0, 0, 0, A, A)
    outer = occ.addDisk(0, 0, 0, B, B)
    occ.fragment([(2, outer)], [(2, core)])
    occ.synchronize()
    for dim, tag in gmsh.model.getEntities(2):
        is_core = occ.getMass(dim, tag) < math.pi * A**2 * 1.01
        gmsh.model.addPhysicalGroup(2, [tag], 10 if is_core else 11, "core" if is_core else "gap")
    for dim, tag in gmsh.model.getEntities(1):
        is_inner = occ.getMass(dim, tag) < 2 * math.pi * A * 1.01
        gmsh.model.addPhysicalGroup(
            1, [tag], 1 if is_inner else 2, "inner" if is_inner else "outer"
        )
    gmsh.option.setNumber("Mesh.MeshSizeMax", size)
    gmsh.option.setNumber("Mesh.MshFileVersion", 2.2)
    gmsh.model.mesh.generate(2)
    triangles = len(gmsh.model.mesh.getElementsByType(2)[0])
    area = core_area()
    gmsh.write(str(path))
    gmsh.finalize()
    return triangles, area


def names(folder: Path) -> dict[str, int]:
    found = re.findall(r"\$\s*(\w+)\s*=\s*(\d+)", (folder / "coax" / "mesh.names").read_text())
    return {name: int(number) for name, number in found}


def solve(bin_dir: Path, folder: Path, area: float) -> tuple[float, float, str]:
    subprocess.run(
        [str(bin_dir / "ElmerGrid"), "14", "2", "coax.msh", "-autoclean"],
        cwd=folder,
        check=True,
        capture_output=True,
    )
    ids = names(folder)
    text = (HERE / "coax.sif").read_text()
    for key, value in (
        ("CORE", ids["core"]),
        ("GAP", ids["gap"]),
        ("INNER", ids["inner"]),
        ("OUTER", ids["outer"]),
        ("JZ", repr(CURRENT / area)),
    ):
        text = text.replace(f"@{key}@", str(value))
    (folder / "case.sif").write_text(text)
    (folder / "ELMERSOLVER_STARTINFO").write_text("case.sif\n")
    done = subprocess.run(
        [str(bin_dir / "ElmerSolver"), "case.sif"],
        cwd=folder,
        check=False,
        capture_output=True,
        text=True,
    )
    if done.returncode != 0:
        raise RuntimeError(done.stdout[-2000:] + done.stderr[-500:])
    electric = float(re.search(r"Tot\. Electric Energy\s*:\s*(\S+)", done.stdout).group(1))
    magnetic = float(re.search(r"Magnetic Field Energy:\s*(\S+)", done.stdout).group(1))
    version = re.search(r"ELMER SOLVER \(v [^)]*\)", done.stdout).group(0)
    return electric, magnetic, version


def main() -> None:
    bin_dir = Path(sys.argv[1])
    c_known = 2 * math.pi * EPS0 / math.log(B / A)
    l_known = MU0 / (2 * math.pi) * (math.log(B / A) + 0.25)
    print(f"gmsh {gmsh.__version__}")
    print(f"known C' {c_known:.9e} F/m, L' {l_known:.9e} H/m")
    for size in (0.5e-3, 0.25e-3, 0.125e-3):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            triangles, area = mesh(folder / "coax.msh", size)
            began = time.perf_counter()
            w_e, w_m, version = solve(bin_dir, folder, area)
            seconds = time.perf_counter() - began
            shutil.rmtree(folder / "coax")
        c, ell = 2 * w_e / VOLT**2, 2 * w_m / CURRENT**2
        if size == 0.5e-3:
            print(version)
        print(
            f"h {size:.3e} m, {triangles} triangles: C' {c:.9e} (rel {c / c_known - 1:+.2e}),"
            f" L' {ell:.9e} (rel {ell / l_known - 1:+.2e}); Elmer time {seconds:.2f} s"
        )


if __name__ == "__main__":
    main()
