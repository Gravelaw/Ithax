"""Spec 6 annex B trial: the ESI line (OpenFOAM v2512) installed next to the
Foundation line (OpenFOAM 14), each driven with its own environment.

Runs the Re = 100 lid-driven cavity (64 x 64) with ESI's simpleFoam, using the
ESI dictionary names (transportProperties, turbulenceProperties,
`application simpleFoam`, sampled set type `cloud`), and compares u on the
vertical centreline with Ghia et al. (1982) Table I (ghia_u_re100.txt), as
trial_openfoam.py does for the Foundation line. Also prints which variables
each line sets, to show the two must not be sourced in one shell.

Install (Ubuntu 24.04, as root): the ESI repository is set up by
https://dl.openfoam.com/add-debian-repo.sh (apt source https://dl.openfoam.com/repos/deb noble main);
the .deb files are served from downloads.sourceforge.net/project/openfoam/repos/deb/...
Used here: openfoam2512_2512.0-2_amd64.deb (sha256 c59e65ffd99c9143fd7c2594dc9776e9d7190124965efdb667e28677d93f3fed)
and openfoam2512-common_2512.0-2_all.deb (sha256 f438ecbfaff0248b9273502f3b43a6cb1b4f81c07224dbda811f1b48d989026f),
`apt-get install ./openfoam2512-common_*.deb ./openfoam2512_*.deb`.
Run: python3 trial_esi_coexist.py /path/to/scratch/dir > output_esi.txt
"""

from __future__ import annotations

from pathlib import Path

from foamcase import fatal_lines, foam_env, n_cells, read_xy, run, write_dict
from trial_children import exit_status, fresh_folder, path_arg
from trial_openfoam import SCHEMES, SIMPLE_SOLUTION, block_mesh

HERE = Path(__file__).resolve().parent
ESI_RC = "/usr/lib/openfoam/openfoam2512/etc/bashrc"
FOUNDATION_RC = "/opt/openfoam14/etc/bashrc"


def main() -> None:
    root = path_arg(1)
    esi, fnd = foam_env(ESI_RC), foam_env(FOUNDATION_RC)
    for name, env in (("ESI", esi), ("Foundation", fnd)):
        print(
            f"{name}: WM_PROJECT_VERSION={env.get('WM_PROJECT_VERSION')} "
            f"WM_PROJECT_DIR={env.get('WM_PROJECT_DIR')} FOAM_APPBIN={env.get('FOAM_APPBIN')}"
        )
    shared = sorted(
        k for k in set(esi) & set(fnd) if (k.startswith(("WM_", "FOAM_")) and esi[k] != fnd[k])
    )
    print(f"variables both set, with different values ({len(shared)}): {' '.join(shared[:12])} ...")

    side, zt, nu, n = 0.1, 0.01, 1e-3, 64
    case = fresh_folder(root / "esi_cavity_n64")
    write_dict(case / "system/fvSchemes", "fvSchemes", SCHEMES)
    write_dict(case / "system/fvSolution", "fvSolution", SIMPLE_SOLUTION)
    write_dict(
        case / "constant/transportProperties",
        "transportProperties",
        f"transportModel Newtonian;\nnu {nu};\n",
    )
    write_dict(
        case / "constant/turbulenceProperties", "turbulenceProperties", "simulationType laminar;\n"
    )
    patches = """
    movingWall { type wall; faces ((3 7 6 2)); }
    fixedWalls { type wall; faces ((0 4 7 3) (2 6 5 1) (1 5 4 0)); }
"""
    write_dict(
        case / "system/blockMeshDict", "blockMeshDict", block_mesh(side, side, zt, n, n, patches)
    )
    ghia = read_xy(HERE / "ghia_u_re100.txt")
    pts = " ".join(f"({side / 2:.9g} {y * side:.9g} {zt / 2:.9g})" for y, _ in ghia)
    write_dict(
        case / "system/controlDict",
        "controlDict",
        f"""
application simpleFoam;
startFrom startTime; startTime 0; stopAt endTime; endTime 20000; deltaT 1;
writeControl timeStep; writeInterval 20000; writeFormat ascii; writePrecision 10;
functions
{{
    ghia
    {{
        type sets; libs (sampling); writeControl writeTime;
        interpolationScheme cellPoint; setFormat raw; fields (U);
        sets {{ vline {{ type cloud; axis y; points ({pts}); }} }}
    }}
}}
""",
    )
    write_dict(
        case / "0/U",
        "U",
        "dimensions [0 1 -1 0 0 0 0];\ninternalField uniform (0 0 0);\n"
        "boundaryField\n{\n movingWall { type fixedValue; value uniform (1 0 0); }\n"
        " fixedWalls { type noSlip; }\n frontAndBack { type empty; }\n}\n",
        "volVectorField",
    )
    write_dict(
        case / "0/p",
        "p",
        "dimensions [0 2 -2 0 0 0 0];\ninternalField uniform 0;\n"
        "boundaryField\n{\n movingWall { type zeroGradient; }\n"
        " fixedWalls { type zeroGradient; }\n frontAndBack { type empty; }\n}\n",
        "volScalarField",
    )
    for cmd in (["blockMesh"], ["simpleFoam"]):
        r = run(cmd, case, esi)
        print(
            f"  ESI {cmd[0]}: exit {exit_status(r.outcome)}, wall {r.wall_s:.2f} s, peak RSS {r.maxrss_mb:.1f} MB"
        )
    log = (case / "log.simpleFoam").read_text()
    iters = log.count("\nTime = ")
    print(
        f"  cells {n_cells(case)}, SIMPLE iterations {iters}; "
        f"{[s for s in log.splitlines() if 'converged' in s][-1:]}"
    )
    out_dir = sorted((case / "postProcessing/ghia").iterdir(), key=lambda d: float(d.name))[-1]
    files = sorted(out_dir.iterdir())
    print(f"  sampled files: {[f.name for f in files]}")
    sim = read_xy(next(f for f in files if "U" in f.name))
    sim_u = {round(r[0] / side, 4): r[1] for r in sim}
    worst = max(abs(sim_u[round(y, 4)] - u) for y, u in ghia)
    print(f"  max |u - u_Ghia| / lid over {len(ghia)} points: {worst:.4f}")
    print(f"  u at y/L = 0.5: {sim_u[0.5]:+.5f} (Ghia -0.20581)")
    r = run(
        ["foamRun"], case, fnd, check=False
    )  # exit: an ESI case under Foundation, expected to fail
    print(f"  the same case under Foundation foamRun: exit {exit_status(r.outcome)}")
    for line in fatal_lines(r.log, 3):
        print("    | " + line)


if __name__ == "__main__":
    main()
