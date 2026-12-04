"""Spec 6 annex B trial: a Gmsh mesh with named physical groups, converted by
gmshToFoam, then laminar flow in a square duct against Shah and London.

Steps: the Gmsh Python API (pip `gmsh`) builds a box 0.1 x 0.01 x 0.01 m with
physical groups `inlet`, `outlet`, `walls` (surfaces) and `fluid` (volume), and
writes MSH 2.2 ASCII (gmshToFoam in OpenFOAM 14 reads format versions 1 and 2
only). gmshToFoam converts it; checkMesh checks it; foamDictionary sets the
`walls` patch type to `wall`; foamRun -solver incompressibleFluid runs steady
laminar flow. Known answer: fully developed laminar flow in a square duct has a
Darcy friction factor f Re = 56.91 (Shah and London 1978, Laminar Flow Forced
Convection in Ducts, Table for rectangular ducts, aspect ratio 1), so the
kinematic pressure gradient is dp/dx = 56.91 nu Um / (2 Dh^2), Dh = side.

Install: OpenFOAM 14 as in trial_openfoam.py; `python3 -m venv venv &&
venv/bin/pip install gmsh` (4.15.2 used).
Run: venv/bin/python trial_gmsh_to_foam.py /path/to/scratch/dir > output_gmsh.txt
"""

from __future__ import annotations

from pathlib import Path

import gmsh
from foamcase import fatal_lines, find_set_file, foam_env, n_cells, read_xy, run, write_dict
from trial_children import exit_status, fresh_folder, path_arg
from trial_openfoam import SCHEMES, SIMPLE_SOLUTION, sets_function

LENGTH, SIDE, UM, NU = 0.1, 0.01, 0.01, 1e-5


def build_mesh(path: Path, size: float, hexes: bool) -> None:
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("duct")
    vol = gmsh.model.occ.addBox(0, 0, 0, LENGTH, SIDE, SIDE)
    gmsh.model.occ.synchronize()
    inlet, outlet, walls = [], [], []
    for dim, tag in gmsh.model.getBoundary([(3, vol)], oriented=False):
        x, _, _ = gmsh.model.occ.getCenterOfMass(dim, tag)
        (inlet if x < 1e-9 else outlet if x > LENGTH - 1e-9 else walls).append(tag)
    gmsh.model.addPhysicalGroup(2, inlet, name="inlet")
    gmsh.model.addPhysicalGroup(2, outlet, name="outlet")
    gmsh.model.addPhysicalGroup(2, walls, name="walls")
    gmsh.model.addPhysicalGroup(3, [vol], name="fluid")
    gmsh.option.setNumber("Mesh.MeshSizeMax", size)
    if hexes:  # structured hexahedra: transfinite lines, recombined faces and volume
        gmsh.option.setNumber("Mesh.MeshSizeMin", size)
        gmsh.model.mesh.setTransfiniteAutomatic(recombine=True)
    gmsh.model.mesh.generate(3)
    gmsh.option.setNumber("Mesh.MshFileVersion", 2.2)
    gmsh.option.setNumber("Mesh.Binary", 0)
    gmsh.write(str(path))
    print(
        f"  Gmsh {gmsh.option.getString('General.Version')}: "
        f"{len(gmsh.model.mesh.getElementsByType(4)[0])} tetrahedra, "
        f"{len(gmsh.model.mesh.getElementsByType(5)[0])} hexahedra, size {size} m"
    )
    gmsh.finalize()


def main() -> None:
    root = path_arg(1)
    env = foam_env()
    for label, size, hexes in (("tet", 0.0007, False), ("hex", 0.000625, True)):
        print(f"mesh {label}")
        duct(root, env, label, size, hexes)


def duct(root: Path, env: dict[str, str], label: str, size: float, hexes: bool) -> None:
    case = fresh_folder(root / f"duct_{label}")
    write_dict(
        case / "system/controlDict",
        "controlDict",
        "startTime 0; endTime 1; deltaT 1; writeControl timeStep; writeInterval 1;\n",
    )
    msh = root / f"duct_{label}.msh"
    build_mesh(msh, size, hexes)
    r = run(["gmshToFoam", str(msh)], case, env)
    print(
        f"  gmshToFoam exit {exit_status(r.outcome)}, wall {r.wall_s:.2f} s, peak RSS {r.maxrss_mb:.1f} MB"
    )
    for line in r.log.splitlines():
        if "patch" in line.lower() and ("Patch" in line or "zone" in line.lower()):
            print("    | " + line.strip())
    boundary = (case / "constant/polyMesh/boundary").read_text()
    for name in ("inlet", "outlet", "walls"):
        block = boundary.split(name, 1)[1].split("}", 1)[0]
        kind = block.split("type", 1)[1].split(";", 1)[0].strip()
        n_faces = block.split("nFaces", 1)[1].split(";", 1)[0].strip()
        print(f"  patch {name}: type {kind}, nFaces {n_faces}")
    zones = case / "constant/polyMesh/cellZones"
    print(
        f"  cellZones file present: {zones.exists()}; names 'fluid' in it: "
        f"{zones.exists() and 'fluid' in zones.read_text()}"
    )
    r = run(
        [
            "foamDictionary",
            "constant/polyMesh/boundary",
            "-entry",
            "entry0/walls/type",
            "-set",
            "wall",
        ],
        case,
        env,
    )
    print(f"  foamDictionary set walls type wall: exit {exit_status(r.outcome)}")
    r = run(["checkMesh"], case, env)
    print(
        f"  checkMesh exit {exit_status(r.outcome)}; "
        + "; ".join(s.strip() for s in r.log.splitlines() if "Mesh OK" in s or "Failed" in s)
    )
    for line in fatal_lines(r.log):
        print("    | " + line)

    write_dict(case / "system/fvSchemes", "fvSchemes", SCHEMES)
    write_dict(
        case / "system/fvSolution",
        "fvSolution",
        SIMPLE_SOLUTION.replace("pRefCell 0;\n    pRefValue 0;\n", "").replace(
            "nNonOrthogonalCorrectors 0", "nNonOrthogonalCorrectors 2"
        ),
    )
    write_dict(
        case / "constant/physicalProperties",
        "physicalProperties",
        f"viscosityModel constant;\nnu {NU};\n",
    )
    write_dict(
        case / "constant/momentumTransport", "momentumTransport", "simulationType laminar;\n"
    )
    write_dict(
        case / "0/U",
        "U",
        "dimensions [0 1 -1 0 0 0 0];\ninternalField uniform (0 0 0);\n"
        f"boundaryField\n{{\n inlet {{ type fixedValue; value uniform ({UM} 0 0); }}\n"
        " outlet { type zeroGradient; }\n walls { type noSlip; }\n}\n",
        "volVectorField",
    )
    write_dict(
        case / "0/p",
        "p",
        "dimensions [0 2 -2 0 0 0 0];\ninternalField uniform 0;\n"
        "boundaryField\n{\n inlet { type zeroGradient; }\n"
        " outlet { type fixedValue; value uniform 0; }\n walls { type zeroGradient; }\n}\n",
        "volScalarField",
    )
    pts = [(0.04, SIDE / 2, SIDE / 2), (0.08, SIDE / 2, SIDE / 2)]
    ctrl = (
        "solver incompressibleFluid;\nstartFrom startTime; startTime 0; stopAt endTime;\n"
        "endTime 5000; deltaT 1; writeControl timeStep; writeInterval 5000;\n"
        "writeFormat ascii; writePrecision 10;\nfunctions\n{\n"
        + sets_function("axis", "axis", "x", pts)
        + "}\n"
    )
    write_dict(case / "system/controlDict", "controlDict", ctrl)
    r = run(["foamRun"], case, env)
    iters = r.log.count("\nTime = ")
    print(
        f"  foamRun exit {exit_status(r.outcome)}, wall {r.wall_s:.2f} s, peak RSS {r.maxrss_mb:.1f} MB, "
        f"cells {n_cells(case)}, SIMPLE iterations {iters}, Re(Dh) = {UM * SIDE / NU:g}"
    )
    ax = read_xy(find_set_file(case, "axis", "axis"))
    dp_sim = ax[0][4] - ax[1][4]
    dp_exact = 56.91 * NU * UM / (2 * SIDE**2) * (0.08 - 0.04)
    print(
        f"  kinematic dp between x=0.04 and 0.08: {dp_sim:.6e}, Shah and London {dp_exact:.6e}, "
        f"rel. error {(dp_sim - dp_exact) / dp_exact:+.3e}"
    )


if __name__ == "__main__":
    main()
