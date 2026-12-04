"""OpenCourant trial: bar impact on a rigid wall, four runs.

Writes Radioss Block format decks (starter ``<name>_0000.rad`` and engine
``<name>_0001.rad``) for a quarter of a cylindrical copper rod, runs the
OpenCourant starter and engine as separate processes, converts the outputs with
the bundled ``th_to_csv`` and ``anim_to_vtk`` tools, and compares with known
answers. The script integrates nothing itself; it only writes inputs, runs the
engine and reads its outputs.

Cases (units: mm, ms, g, so stress in MPa and velocity in m/s):

* ``elastic``: rod 32.4 mm long, radius 3.2 mm, E = 110 GPa, nu = 0 (so the
  bar is exactly one-dimensional), rho = 8970 kg/m3, 1 m/s onto a rigid wall.
  Known answer from one-dimensional wave theory: wall force rho*c*V*A for a
  contact time 2L/c, c = sqrt(E/rho) (e.g. Graff, Wave Motion in Elastic
  Solids, 1975, section 2.1; Johnson, Impact Strength of Materials, 1972).
* ``perfect``: the Abaqus Benchmarks Manual case 1.3.10 "Impact of a copper
  rod": same rod, E = 110 GPa, nu = 0.3, rho = 8970 kg/m3, elastic-perfectly
  plastic with yield 314 MPa, 227 m/s, 80 microseconds. Published
  code-to-code answer: shortening 13.10 to 13.18 mm for hexahedral and
  axisymmetric quadrilateral elements (Table 1.3.10-2).
* ``perfect_fine``: the same case on a mesh twice as fine in each direction.
* ``johnson_cook``: same rod at 227 m/s with Johnson-Cook OFHC copper
  (Johnson and Cook 1983: A = 90 MPa, B = 292 MPa, n = 0.31, C = 0.025,
  m = 1.09, T_melt = 1356 K), E = 124 GPa, nu = 0.34, rho = 8960 kg/m3,
  adiabatic heating with Cp = 383 J/(kg K). Reported only; no published
  final length for this exact case was found.

Install and run (Linux x86-64):

    curl -LO https://github.com/OpenCourant/OpenCourant/releases/download/latest-20261011/OpenCourant_linux64.zip
    sha256sum OpenCourant_linux64.zip   # 6cb419677ca36d73acb96218cc0cf5e4f7d50494d9c7812ba27935e3c0f8ec94
    unzip OpenCourant_linux64.zip
    export OPENCOURANT_PATH=$PWD/OpenCourant
    python3 -I trial_taylor.py /path/to/empty/workdir > output.txt

Standard library only.
"""

from __future__ import annotations

import math
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import (
    Child,
    Outcome,
    env_path,
    exit_status,
    path_arg,
    run_one,
    run_supervised,
    succeeded,
)

R = 3.2  # rod radius, mm
L = 32.4  # rod length, mm
N_IN = 4  # cells along each side of the inner square of the O-grid
N_RING = 4  # cells across the outer ring
N_LEN = 40  # cells along the rod

CASES = {
    "elastic": {
        "rho": 8.97e-3,
        "E": 110000.0,
        "nu": 0.0,
        "v": 1.0,
        "tend": 0.03,
        "a": 1.0e9,
        "b": 0.0,
        "n": 1.0,
        "c": 0.0,
        "m": 0.0,
        "tmelt": 0.0,
        "rhocp": 0.0,
    },
    "perfect": {
        "rho": 8.97e-3,
        "E": 110000.0,
        "nu": 0.3,
        "v": 227.0,
        "tend": 0.08,
        "a": 314.0,
        "b": 0.0,
        "n": 1.0,
        "c": 0.0,
        "m": 0.0,
        "tmelt": 0.0,
        "rhocp": 0.0,
    },
    "perfect_fine": {
        "rho": 8.97e-3,
        "E": 110000.0,
        "nu": 0.3,
        "v": 227.0,
        "tend": 0.08,
        "a": 314.0,
        "b": 0.0,
        "n": 1.0,
        "c": 0.0,
        "m": 0.0,
        "tmelt": 0.0,
        "rhocp": 0.0,
        "mesh": (8, 8, 80),
    },
    "johnson_cook": {
        "rho": 8.96e-3,
        "E": 124000.0,
        "nu": 0.34,
        "v": 227.0,
        "tend": 0.08,
        "a": 90.0,
        "b": 292.0,
        "n": 0.31,
        "c": 0.025,
        "m": 1.09,
        "tmelt": 1356.0,
        "rhocp": 8.96e-3 * 383.0,
    },
}


def section_nodes() -> tuple[list[tuple[float, float]], dict[tuple[str, int, int], int]]:
    """Points of a quarter-disc O-grid: inner square plus a ring to the arc."""
    pts: list[tuple[float, float]] = []
    index: dict[tuple[str, int, int], int] = {}
    a = 0.5 * R
    for i in range(N_IN + 1):
        for j in range(N_IN + 1):
            index[("s", i, j)] = len(pts)
            pts.append((a * i / N_IN, a * j / N_IN))
    for k in range(2 * N_IN + 1):
        if k <= N_IN:
            p = (a, a * k / N_IN)
            inner = index[("s", N_IN, k)]
        else:
            p = (a * (2 * N_IN - k) / N_IN, a)
            inner = index[("s", 2 * N_IN - k, N_IN)]
        theta = 0.5 * math.pi * k / (2 * N_IN)
        q = (R * math.cos(theta), R * math.sin(theta))
        index[("r", k, 0)] = inner
        for r in range(1, N_RING + 1):
            t = r / N_RING
            index[("r", k, r)] = len(pts)
            pts.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return pts, index


def section_quads(index: dict[tuple[str, int, int], int]) -> list[tuple[int, int, int, int]]:
    quads = []
    for i in range(N_IN):
        for j in range(N_IN):
            quads.append(
                (
                    index[("s", i, j)],
                    index[("s", i + 1, j)],
                    index[("s", i + 1, j + 1)],
                    index[("s", i, j + 1)],
                )
            )
    for k in range(2 * N_IN):
        for r in range(N_RING):
            quads.append(
                (
                    index[("r", k, r)],
                    index[("r", k, r + 1)],
                    index[("r", k + 1, r + 1)],
                    index[("r", k + 1, r)],
                )
            )
    return quads


def quad_area(pts: list[tuple[float, float]], q: tuple[int, int, int, int]) -> float:
    s = 0.0
    for a, b in zip(q, q[1:] + q[:1], strict=False):
        s += pts[a][0] * pts[b][1] - pts[b][0] * pts[a][1]
    return 0.5 * s


def write_starter(path: Path, name: str, p: dict[str, float]) -> None:
    pts, index = section_nodes()
    quads = [q if quad_area(pts, q) > 0 else q[::-1] for q in section_quads(index)]
    npl = len(pts)
    lines = [
        "#RADIOSS STARTER",
        "/BEGIN",
        name,
        "      2025         0",
        "                   1                   1                   1",
        "                   1                   1                   1",
        "/TITLE",
        f"Ithax trial {name}",
        "/MAT/PLAS_JOHNS/1",
        "copper",
        f"{p['rho']:20.6g}",
        f"{p['E']:20.6g}{p['nu']:20.6g}{0:10d}{0:10d}{0.0:20.6g}",
        f"{p['a']:20.6g}{p['b']:20.6g}{p['n']:20.6g}{0.0:20.6g}{0.0:20.6g}",
        f"{p['c']:20.6g}{1.0e-3:20.6g}{0:10d}{0:10d}{0.0:20.6g}{0.0:20.6g}",
        f"{p['m']:20.6g}{p['tmelt']:20.6g}{p['rhocp']:20.6g}{298.0:20.6g}{0.0:20.6g}",
        "/PROP/SOLID/1",
        "rod",
        f"{24:10d}{0:10d}{0:10d}{0:10d}{0:10d}{0:10d}{0:10d}{0:10d}{0.0:20.6g}",
        f"{0.0:20.6g}{0.0:20.6g}{0.0:20.6g}{0.0:20.6g}{0.0:20.6g}",
        f"{0.0:20.6g}{0.0:20.6g}{0.0:20.6g}{0.0:20.6g}{0.0:20.6g}",
        "/PART/1",
        "rod",
        f"{1:10d}{1:10d}{0:10d}",
        "/NODE",
    ]
    for k in range(N_LEN + 1):
        z = L * k / N_LEN
        for i, (x, y) in enumerate(pts):
            lines.append(f"{k * npl + i + 1:10d}{x:20.10g}{y:20.10g}{z:20.10g}")
    lines.append("/BRICK/1")
    eid = 0
    for k in range(N_LEN):
        for q in quads:
            eid += 1
            lo = [k * npl + n + 1 for n in q]
            hi = [(k + 1) * npl + n + 1 for n in q]
            lines.append(f"{eid:10d}" + "".join(f"{n:10d}" for n in lo + hi))
    sym_x = [k * npl + i + 1 for k in range(N_LEN + 1) for i, (x, _) in enumerate(pts) if x == 0.0]
    sym_y = [k * npl + i + 1 for k in range(N_LEN + 1) for i, (_, y) in enumerate(pts) if y == 0.0]
    for gid, ids in ((2, sym_x), (3, sym_y)):
        lines += [f"/GRNOD/NODE/{gid}", f"sym{gid}"]
        lines += ["".join(f"{n:10d}" for n in ids[i : i + 10]) for i in range(0, len(ids), 10)]
    lines += ["/GRNOD/PART/1", "all", f"{1:10d}"]
    lines += ["/BCS/2", "symx", f"   100 000{0:10d}{2:10d}"]
    lines += ["/BCS/3", "symy", f"   010 000{0:10d}{3:10d}"]
    lines += [
        "/INIVEL/TRA/1",
        "impact",
        f"{0.0:20.6g}{0.0:20.6g}{-p['v']:20.6g}{1:10d}{0:10d}",
        f"{0.0:20.6g}{0:10d}",
    ]
    lines += [
        "/RWALL/PLANE/1",
        "wall",
        f"{0:10d}{0:10d}{1:10d}{0:10d}{0:10d}",
        "",
        f"{0.0:20.6g}{0.0:20.6g}{0.0:20.6g}",
        f"{0.0:20.6g}{0.0:20.6g}{1.0:20.6g}",
    ]
    lines += ["/TH/RWALL/1", "wall", "DEF", f"{1:10d}"]
    lines += ["/END"]
    path.write_text("\n".join(lines) + "\n")


def write_engine(path: Path, name: str, p: dict[str, float]) -> None:
    lines = [
        "#RADIOSS ENGINE",
        f"/RUN/{name}/1",
        f"{p['tend']:20.6g}",
        "/ANIM/DT",
        f"{0.0:20.6g}{p['tend']:20.6g}",
        "/ANIM/ELEM/EPSP",
        "/ANIM/ELEM/TEMP",
        "/TFILE/4",
        f"{p['tend'] / 600:20.6g}",
        "/PRINT/-200",
        "/END",
    ]
    path.write_text("\n".join(lines) + "\n")


def run(cmd: list[str], cwd: Path, log: str) -> Outcome:
    child = Child(cmd, cwd, None, cwd / log)
    return run_one(
        child, 3600.0, check=False
    )  # exit: recorded per case; the open-reader starter fails


def read_csv(path: Path) -> tuple[list[str], list[list[float]]]:
    rows = path.read_text().splitlines()
    head = [h.strip().strip('"') for h in rows[0].split(",")]
    data = [[float(v) for v in r.split(",") if v.strip()] for r in rows[1:] if r.strip()]
    return head, data


def read_vtk_points(path: Path) -> list[tuple[float, float, float]]:
    words = path.read_text().split()
    i = words.index("POINTS")
    n = int(words[i + 1])
    vals = [float(w) for w in words[i + 3 : i + 3 + 3 * n]]
    return [(vals[3 * k], vals[3 * k + 1], vals[3 * k + 2]) for k in range(n)]


def main() -> None:
    global N_IN, N_RING, N_LEN
    root = env_path("OPENCOURANT_PATH")
    work = path_arg(1)
    env_extra = {
        "RAD_CFG_PATH": str(root / "hm_cfg_files"),
        "RAD_H3D_PATH": str(root / "extlib/h3d/lib/linux64"),
        "OMP_STACKSIZE": "400m",
        "LD_LIBRARY_PATH": str(root / "extlib/hm_reader/linux64"),
    }
    os.environ.update(env_extra)
    exe = root / "exec"
    pts, index = section_nodes()
    area = sum(abs(quad_area(pts, q)) for q in section_quads(index))
    print(
        f"mesh: {len(section_quads(index)) * N_LEN} hexahedra, quarter section area {area:.6f} mm2 "
        f"(exact quarter circle {math.pi * R * R / 4:.6f})"
    )
    for name, p in CASES.items():
        N_IN, N_RING, N_LEN = p.get("mesh", (4, 4, 40))
        pts, index = section_nodes()
        area = sum(abs(quad_area(pts, q)) for q in section_quads(index))
        d = work / name
        d.mkdir(parents=True, exist_ok=False)
        write_starter(d / f"{name.upper()}_0000.rad", name.upper(), p)
        write_engine(d / f"{name.upper()}_0001.rad", name.upper(), p)
        t0 = time.time()
        starter = run(
            [str(exe / "starter_linux64_gf"), "-i", f"{name.upper()}_0000.rad", "-np", "1"],
            d,
            "starter.log",
        )
        engine = (
            run(
                [str(exe / "engine_linux64_gf"), "-i", f"{name.upper()}_0001.rad", "-nt", "1"],
                d,
                "engine.log",
            )
            if succeeded(starter)
            else None
        )
        rc1 = exit_status(starter)
        dt = time.time() - t0
        print(
            f"\n== {name}: mesh {N_IN}+{N_RING} across the radius, {N_LEN} along; starter exit {rc1}, engine exit {exit_status(engine) if engine else -1}, {dt:.1f} s"
        )
        if engine is None or not succeeded(engine):
            continue
        print(
            "engine log tail:",
            " | ".join(line.strip() for line in (d / "engine.log").read_text().splitlines()[-2:]),
        )
        run([str(exe / "th_to_csv_linux64_gf"), f"{name.upper()}T01"], d, "th_to_csv.log")
        anims = sorted(d.glob(f"{name.upper()}A[0-9][0-9][0-9]"))
        vtk = run_supervised(
            [str(exe / "anim_to_vtk_linux64_gf"), anims[-1].name], 600.0, cwd=d, check=True
        )
        (d / "last.vtk").write_text(vtk.stdout)
        # anim_to_vtk appends the rigid wall's drawing points after the rod's nodes
        xyz = read_vtk_points(d / "last.vtk")[: len(pts) * (N_LEN + 1)]
        zmax = max(z for _, _, z in xyz)
        rfoot = max(math.hypot(x, y) for x, y, z in xyz if z < 1e-3 + min(zz for _, _, zz in xyz))
        print(
            f"anim files {len(anims)}, last {anims[-1].name}; final length {zmax:.4f} mm "
            f"(shortening {L - zmax:.4f} mm), impact-face radius {rfoot:.4f} mm (widening {rfoot - R:.4f} mm)"
        )
        head, data = read_csv(d / f"{name.upper()}T01.csv")
        out = (d / f"{name.upper()}_0001.out").read_text()
        n_err = sum(1 for line in out.splitlines() if "**ERROR" in line)
        n_negvol = out.count("ZERO OR NEGATIVE VOLUME")
        print(
            f"engine .out: 'NORMAL TERMINATION' {'NORMAL TERMINATION' in out}, '**ERROR' lines {n_err}, "
            f"negative-volume warnings {n_negvol}; last time-history time {data[-1][0]:.6g} ms of {p['tend']:.6g} ms"
        )
        print("TH columns:", ", ".join(head[:12]))
        if name == "elastic":
            # /TH/RWALL writes cumulative impulses; the first rigid-wall column is
            # FNX, the third FNZ (th_to_csv labels them only "var NN").
            col = next(i for i, h in enumerate(head) if h.startswith("wall")) + 2
            c = math.sqrt(p["E"] / p["rho"])
            f_exact = p["rho"] * c * p["v"] * area
            t_exact = 2 * L / c
            times = [r[0] for r in data]
            imp = [abs(r[col]) for r in data]
            mass = p["rho"] * area * L
            sel = [k for k, t in enumerate(times) if 0.2 * t_exact < t < 0.8 * t_exact]
            k0, k1 = sel[0], sel[-1]
            fmean = (imp[k1] - imp[k0]) / (times[k1] - times[k0])
            t_end = next(t for t, i in zip(times, imp, strict=False) if i >= 0.999 * imp[-1])
            print(
                f"wall force: exact rho*c*V*A = {f_exact:.4f} N; engine mean slope of impulse "
                f"over 0.2..0.8 of 2L/c = {fmean:.4f} N (rel {fmean / f_exact - 1:+.4f})"
            )
            print(
                f"contact time: exact 2L/c = {t_exact * 1000:.4f} us; engine (impulse reaches 99.9 % of final) "
                f"{t_end * 1000:.4f} us (rel {t_end / t_exact - 1:+.4f})"
            )
            print(
                f"total impulse: 2*m*V = {2 * mass * p['v']:.4f} N.ms; engine {imp[-1]:.4f} N.ms "
                f"(rel {imp[-1] / (2 * mass * p['v']) - 1:+.4f})"
            )
        if name.startswith("perfect"):
            print(
                f"Abaqus benchmark 1.3.10 shortening: 13.10 to 13.18 mm (C3D8R 13.10, CAX4R 13.11); "
                f"engine {L - zmax:.4f} mm (rel to 13.11: {(L - zmax) / 13.11 - 1:+.4f})"
            )


if __name__ == "__main__":
    main()
