"""Spec 6 annex B trial: drive OpenFOAM 14 (Foundation) from Python.

Cases
  (a) plane Poiseuille flow in a 2D channel: velocity profile and pressure
      gradient against the closed form (u = 6 Um (y/h)(1 - y/h), dp/dx = -12 nu Um / h^2,
      kinematic pressure);
  (b) lid-driven cavity at Re = 100 against Ghia, Ghia and Shin (1982), Table I
      (u on the vertical centreline; values in ghia_u_re100.txt);
  (c) two deliberate errors, to record how OpenFOAM reports them.

The script writes every dictionary, runs blockMesh and `foamRun -solver
incompressibleFluid` as subprocesses, and reads postProcessing output. It
computes only the closed-form answers and the comparison.

Install (Ubuntu 24.04, as root):
  curl -s https://dl.openfoam.org/gpg.key > /etc/apt/trusted.gpg.d/openfoam.asc
  echo "deb http://dl.openfoam.org/ubuntu noble main" > /etc/apt/sources.list.d/openfoam.list
  apt-get update && apt-get install -y openfoam14
  (dl.openfoam.org redirects the .deb to http://downloads.sourceforge.net, which apt refuses from an https source; the Foundation documents an http source, signed by its key. Or
  download it over https from
  https://downloads.sourceforge.net/project/foam/foam/ubuntu/dists/noble/main/binary-amd64/openfoam14_20261008_amd64.deb
  sha256 99fe066c827f2834474692d63c2a3c45ef094a7253d115841635ba35acbb0067, and
  `apt-get install ./openfoam14_20261008_amd64.deb`.)

Run:
  python3 trial_openfoam.py /path/to/scratch/dir > output.txt
"""

from __future__ import annotations

from pathlib import Path

from foamcase import fatal_lines, find_set_file, foam_env, n_cells, read_xy, run, write_dict
from trial_children import exit_status, fresh_folder, path_arg

HERE = Path(__file__).resolve().parent

SIMPLE_SOLUTION = """
solvers
{
    p { solver GAMG; smoother GaussSeidel; tolerance 1e-10; relTol 0.05; }
    U { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-10; relTol 0.1; }
}
SIMPLE
{
    consistent yes;
    nNonOrthogonalCorrectors 0;
    pRefCell 0;
    pRefValue 0;
    residualControl { p 1e-7; U 1e-8; }
}
relaxationFactors { equations { U 0.9; } }
"""

SCHEMES = """
ddtSchemes { default steadyState; }
gradSchemes { default Gauss linear; }
divSchemes
{
    default none;
    div(phi,U) bounded Gauss linear;
    div((nuEff*dev2(T(grad(U))))) Gauss linear;
}
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; }
snGradSchemes { default corrected; }
"""


def control(end: int, functions: str) -> str:
    return f"""
solver incompressibleFluid;
startFrom startTime; startTime 0; stopAt endTime; endTime {end}; deltaT 1;
writeControl timeStep; writeInterval {end}; writeFormat ascii; writePrecision 10;
functions
{{
{functions}
}}
"""


def block_mesh(x: float, y: float, z: float, nx: int, ny: int, patches: str) -> str:
    return f"""
vertices ( (0 0 0) ({x} 0 0) ({x} {y} 0) (0 {y} 0)
           (0 0 {z}) ({x} 0 {z}) ({x} {y} {z}) (0 {y} {z}) );
blocks ( hex (0 1 2 3 4 5 6 7) ({nx} {ny} 1) simpleGrading (1 1 1) );
boundary
(
{patches}
    frontAndBack {{ type empty; faces ((0 3 2 1) (4 5 6 7)); }}
);
"""


def common(case: Path, nu: float) -> None:
    write_dict(case / "system/fvSchemes", "fvSchemes", SCHEMES)
    write_dict(case / "system/fvSolution", "fvSolution", SIMPLE_SOLUTION)
    write_dict(
        case / "constant/physicalProperties",
        "physicalProperties",
        f"viscosityModel constant;\nnu {nu};\n",
    )
    write_dict(
        case / "constant/momentumTransport", "momentumTransport", "simulationType laminar;\n"
    )


def field(case: Path, name: str, cls: str, dims: str, internal: str, bcs: str) -> None:
    write_dict(
        case / "0" / name,
        name,
        f"dimensions {dims};\ninternalField uniform {internal};\n"
        f"boundaryField\n{{\n{bcs}\n    frontAndBack {{ type empty; }}\n}}\n",
        cls,
    )


def sets_function(
    name: str, set_name: str, axis: str, points: list[tuple[float, float, float]]
) -> str:
    pts = " ".join(f"({x:.9g} {y:.9g} {z:.9g})" for x, y, z in points)
    return f"""
    {name}
    {{
        type sets; libs ("libsampling.so"); writeControl writeTime;
        interpolationScheme cellPoint; setFormat raw; fields (U p);
        sets {{ {set_name} {{ type points; ordered yes; axis {axis}; points ({pts}); }} }}
    }}
"""


def report(tag: str, results: list) -> None:
    for r in results:
        print(
            f"  {tag} {r.cmd.split()[0]:<8} exit {exit_status(r.outcome)}  wall {r.wall_s:6.2f} s  "
            f"peak RSS {r.maxrss_mb:6.1f} MB"
        )


def poiseuille(root: Path, env: dict[str, str], ny: int) -> None:
    h, length, zt = 0.01, 0.2, 0.001
    um, nu = 0.01, 1e-5
    nx = 10 * ny
    case = fresh_folder(root / f"channel_ny{ny}")
    common(case, nu)
    patches = """
    inlet  { type patch; faces ((0 4 7 3)); }
    outlet { type patch; faces ((1 2 6 5)); }
    walls  { type wall;  faces ((0 1 5 4) (3 7 6 2)); }
"""
    write_dict(
        case / "system/blockMeshDict", "blockMeshDict", block_mesh(length, h, zt, nx, ny, patches)
    )
    xs = 0.15
    prof = [(xs, h * i / 50, zt / 2) for i in range(51)]
    axis_pts = [(0.10, h / 2, zt / 2), (0.18, h / 2, zt / 2)]
    funcs = sets_function("profile", "profile", "y", prof) + sets_function(
        "axis", "axis", "x", axis_pts
    )
    write_dict(case / "system/controlDict", "controlDict", control(20000, funcs))
    field(
        case,
        "U",
        "volVectorField",
        "[0 1 -1 0 0 0 0]",
        "(0 0 0)",
        f"    inlet {{ type fixedValue; value uniform ({um} 0 0); }}\n"
        "    outlet { type zeroGradient; }\n    walls { type noSlip; }",
    )
    field(
        case,
        "p",
        "volScalarField",
        "[0 2 -2 0 0 0 0]",
        "0",
        "    inlet { type zeroGradient; }\n"
        "    outlet { type fixedValue; value uniform 0; }\n    walls { type zeroGradient; }",
    )
    results = [run(["blockMesh"], case, env), run(["foamRun"], case, env)]
    report(f"channel ny={ny}", results)
    iters = results[1].log.count("\nTime = ")
    prof_rows = read_xy(find_set_file(case, "profile", "profile"))
    err = 0.0
    u_centre_sim = u_centre_exact = 0.0
    for row in prof_rows:
        y, u = row[0], row[1]
        exact = 6 * um * (y / h) * (1 - y / h)
        err = max(err, abs(u - exact))
        if abs(y - h / 2) < 1e-12:
            u_centre_sim, u_centre_exact = u, exact
    ax = read_xy(find_set_file(case, "axis", "axis"))
    p1 = next(r[4] for r in ax if abs(r[0] - 0.10) < 1e-9)
    p2 = next(r[4] for r in ax if abs(r[0] - 0.18) < 1e-9)
    dp_sim = p1 - p2
    dp_exact = 12 * nu * um / h**2 * (0.18 - 0.10)
    print(
        f"  channel ny={ny}: cells {n_cells(case)}, SIMPLE iterations {iters}, Re(h) = {um * h / nu:g}"
    )
    print(
        f"    centreline u at x=0.15: {u_centre_sim:.8f} m/s, exact {u_centre_exact:.8f}, "
        f"rel. error {(u_centre_sim - u_centre_exact) / u_centre_exact:+.3e}"
    )
    print(f"    max |u - exact| over profile / u_max: {err / (1.5 * um):.3e}")
    print(
        f"    kinematic dp between x=0.10 and 0.18: {dp_sim:.8e} m2/s2, exact {dp_exact:.8e}, "
        f"rel. error {(dp_sim - dp_exact) / dp_exact:+.3e}"
    )


def cavity(root: Path, env: dict[str, str], n: int) -> None:
    side, zt, lid, nu = 0.1, 0.01, 1.0, 1e-3  # Re = lid * side / nu = 100
    case = fresh_folder(root / f"cavity_n{n}")
    common(case, nu)
    patches = """
    movingWall { type wall; faces ((3 7 6 2)); }
    fixedWalls { type wall; faces ((0 4 7 3) (2 6 5 1) (1 5 4 0)); }
"""
    write_dict(
        case / "system/blockMeshDict", "blockMeshDict", block_mesh(side, side, zt, n, n, patches)
    )
    ghia = read_xy(HERE / "ghia_u_re100.txt")
    pts = [(side / 2, y * side, zt / 2) for y, _ in ghia]
    write_dict(
        case / "system/controlDict",
        "controlDict",
        control(20000, sets_function("ghia", "vline", "y", pts)),
    )
    field(
        case,
        "U",
        "volVectorField",
        "[0 1 -1 0 0 0 0]",
        "(0 0 0)",
        f"    movingWall {{ type fixedValue; value uniform ({lid} 0 0); }}\n"
        "    fixedWalls { type noSlip; }",
    )
    field(
        case,
        "p",
        "volScalarField",
        "[0 2 -2 0 0 0 0]",
        "0",
        "    movingWall { type zeroGradient; }\n    fixedWalls { type zeroGradient; }",
    )
    results = [run(["blockMesh"], case, env), run(["foamRun"], case, env)]
    report(f"cavity n={n}", results)
    iters = results[1].log.count("\nTime = ")
    sim = read_xy(find_set_file(case, "ghia", "vline"))
    sim_u = {round(r[0] / side, 4): r[1] / lid for r in sim}
    worst = 0.0
    rows = []
    for y, u_ref in ghia:
        u = sim_u[round(y, 4)]
        worst = max(worst, abs(u - u_ref))
        rows.append(f"{y:.4f} {u_ref:+.5f} {u:+.5f} {u - u_ref:+.5f}")
    print(
        f"  cavity n={n}: cells {n_cells(case)}, SIMPLE iterations {iters}, Re = {lid * side / nu:g}"
    )
    print(f"    max |u - u_Ghia| / lid over {len(ghia)} points: {worst:.4f}")
    if n == 128:
        print("    y/L     u_Ghia    u_OpenFOAM  diff")
        for r in rows:
            print("    " + r)


def errors(root: Path, env: dict[str, str]) -> None:
    case = fresh_folder(root / "broken")
    write_dict(case / "system/controlDict", "controlDict", control(10, ""))
    write_dict(
        case / "system/blockMeshDict",
        "blockMeshDict",
        "vertices ( (0 0 0) );\nblocks ( hex (0 1 2 3 4 5 6 7) (1 1 1) simpleGrading (1 1 1) );\n",
    )
    r = run(["blockMesh"], case, env, check=False)  # exit: a broken case, expected to fail
    print(f"  blockMesh with 1 vertex for a hex: exit {exit_status(r.outcome)}")
    for line in fatal_lines(r.log):
        print("    | " + line)
    case2 = root / "cavity_n32"
    (case2 / "0/p").rename(case2 / "0/p.hidden")
    r2 = run(["foamRun"], case2, env, check=False)  # exit: 0/p removed, expected to fail
    (case2 / "0/p.hidden").rename(case2 / "0/p")
    print(f"  foamRun with 0/p missing: exit {exit_status(r2.outcome)}")
    for line in fatal_lines(r2.log):
        print("    | " + line)


def main() -> None:
    root = path_arg(1)
    root.mkdir(parents=True, exist_ok=True)
    env = foam_env()
    print(
        f"OpenFOAM {env.get('WM_PROJECT_VERSION')} at {env.get('WM_PROJECT_DIR')}, "
        f"build {env.get('WM_OPTIONS')}"
    )
    print("(a) plane Poiseuille flow, Um = 0.01 m/s, h = 0.01 m, L = 0.2 m, nu = 1e-5 m2/s")
    for ny in (10, 20, 40):
        poiseuille(root, env, ny)
    print("(b) lid-driven cavity, Re = 100, against Ghia et al. (1982) Table I")
    for n in (32, 64, 128):
        cavity(root, env, n)
    print("(c) error reporting")
    errors(root, env)


if __name__ == "__main__":
    main()
