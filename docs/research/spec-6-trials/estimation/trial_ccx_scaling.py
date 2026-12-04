"""Spec 6 trial: how CalculiX's memory and run time grow with the mesh (resource estimator).

A steel cantilever 100 x 10 x 10 mm, clamped at x=0, a 100 N end load in -y spread over the
tip nodes, meshed by Gmsh with quadratic tetrahedra (C3D10) at decreasing sizes. Gmsh writes
the Abaqus/CalculiX .inp itself (physical groups -> *ELSET / *NSET), the script adds the
material, boundary and step cards, runs ccx 2.21 as a separate process under
/usr/bin/time -v, and records nodes, equations (3 x nodes less the clamped ones), wall time
and peak resident memory. Two equation solvers: SPOOLES (direct, the Ubuntu build's default)
and ITERATIVE CHOLESKY (preconditioned conjugate gradients). The tip deflection is printed
as a sanity check against beam theory (0.1905 mm), not as a benchmark.

Install:
    apt-get install calculix-ccx time                # ccx 2.21, SPOOLES, ARPACK
    uv venv -p 3.12 gm && VIRTUAL_ENV=$PWD/gm uv pip install gmsh==4.15.2 numpy
Run (from this folder; about 10 minutes on 4 cores):
    OMP_NUM_THREADS=1 <venv>/bin/python trial_ccx_scaling.py > output_ccx_scaling.txt
Threads: OMP_NUM_THREADS and CCX_NPROC_EQUATION_SOLVER are set to 1 for every run unless
--threads N is given, so the fit is per core. The container was shared with other
research sessions, so wall time depends on their load: each row also records CPU time
(user + system, from /usr/bin/time) and the one-minute load average when the run ended.
"""

import os
import re
import sys
import tempfile
from pathlib import Path

import gmsh
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import flag_value, remove_outputs, run_supervised

SIZES = [5.0, 3.5, 2.5, 1.8, 1.4, 1.1, 0.9]
SOLVERS = {"SPOOLES": "SPOOLES", "ITERATIVE CHOLESKY": "ITERATIVE CHOLESKY"}
RSS_STOP_KB = 9_000_000  # stop a solver's series once a run passes ~9 GB


def mesh(size: float, inp: Path) -> tuple[int, int, int]:
    gmsh.initialize(["-noenv"])
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("beam")
    vol = gmsh.model.occ.addBox(0, 0, 0, 100, 10, 10)
    gmsh.model.occ.synchronize()
    faces = {}
    for _, s in gmsh.model.getBoundary([(3, vol)], oriented=False):
        x0, _, _, x1, _, _ = gmsh.model.getBoundingBox(2, s)
        if x1 < 1e-6:
            faces["FIX"] = s
        elif x0 > 100 - 1e-6:
            faces["TIP"] = s
    gmsh.model.addPhysicalGroup(3, [vol], name="BEAM")
    fix_tag = gmsh.model.addPhysicalGroup(2, [faces["FIX"]], name="FIX")
    tip_tag = gmsh.model.addPhysicalGroup(2, [faces["TIP"]], name="TIP")
    gmsh.option.setNumber("Mesh.MeshSizeMax", size)
    gmsh.option.setNumber("Mesh.MeshSizeMin", size)
    gmsh.option.setNumber("Mesh.ElementOrder", 2)
    gmsh.option.setNumber("Mesh.SaveGroupsOfNodes", 1)
    gmsh.option.setNumber("Mesh.SaveAll", 0)
    gmsh.model.mesh.generate(3)
    nodes = len(gmsh.model.mesh.getNodes()[0])
    fix = len(gmsh.model.mesh.getNodesForPhysicalGroup(2, fix_tag)[0])
    tip = len(gmsh.model.mesh.getNodesForPhysicalGroup(2, tip_tag)[0])
    gmsh.write(str(inp))
    gmsh.finalize()
    return nodes, fix, tip


def deck(mesh_inp: Path, job: Path, solver: str, tip_nodes: int) -> None:
    job.write_text(
        volume_only(mesh_inp.read_text())
        + f"""
*MATERIAL, NAME=STEEL
*ELASTIC
210000., 0.3
*SOLID SECTION, ELSET=BEAM, MATERIAL=STEEL
*BOUNDARY
FIX, 1, 3, 0.
*STEP
*STATIC, SOLVER={solver}
*CLOAD
TIP, 2, {-100.0 / tip_nodes:.10e}
*NODE PRINT, NSET=TIP
U
*END STEP
"""
    )


def volume_only(text: str) -> str:
    """Drop the blocks Gmsh writes for 2D physical groups.

    Gmsh's .inp writer turns each physical surface into CPS6 elements, an *ELSET of them
    and an *NSET of their nodes. CalculiX would treat the CPS6 as plane-stress elements
    without a section, so only the *NSET of each surface is kept.
    """
    out, skip = [], False
    for line in text.splitlines():
        if line.startswith("*"):
            upper = line.upper().replace(" ", "")
            skip = upper.startswith("*ELEMENT,TYPE=CPS") or upper in (
                "*ELSET,ELSET=FIX",
                "*ELSET,ELSET=TIP",
            )
        if not skip:
            out.append(line)
    return "\n".join(out) + "\n"


def run(job: Path, threads: int) -> tuple[float, float, int, float]:
    """Wall seconds, CPU seconds (user + system), peak RSS in kB, mean tip uy."""
    env = dict(os.environ, OMP_NUM_THREADS=str(threads), CCX_NPROC_EQUATION_SOLVER=str(threads))
    # Both solvers run in one folder: no result may come from the run before (#303 review).
    remove_outputs(
        job.parent, *(f"{job.stem}{s}" for s in (".dat", ".frd", ".sta", ".cvg", ".12d"))
    )
    p = run_supervised(
        ["/usr/bin/time", "-v", "ccx", "-i", job.stem], 3600.0, cwd=job.parent, env=env
    )
    wall = re.search(r"Elapsed \(wall clock\) time .*: (?:(\d+):)?(\d+):([\d.]+)", p.stderr)
    assert wall, p.stderr[-2000:]
    h, m, s = wall.groups()
    secs = int(h or 0) * 3600 + int(m) * 60 + float(s)
    rss = int(re.search(r"Maximum resident set size \(kbytes\): (\d+)", p.stderr).group(1))
    cpu = sum(
        float(re.search(rf"{k} time \(seconds\): ([\d.]+)", p.stderr).group(1))
        for k in ("User", "System")
    )
    dat = (job.parent / f"{job.stem}.dat").read_text()
    uy = [
        float(line.split()[2])
        for line in dat.splitlines()
        if re.match(r"\s+\d+\s+[-+\dE.]+\s+[-+\dE.]+\s+[-+\dE.]+$", line)
    ]
    return secs, cpu, rss, float(np.mean(uy)) if uy else float("nan")


def main() -> None:
    threads = int(flag_value("--threads", "1"))
    print(
        f"ccx: {run_supervised(['ccx', '-v'], 60.0, check=False).stdout.strip()}"  # exit: ccx -v exits 201
        f"; gmsh {gmsh.__version__}; threads={threads}"
    )
    print("solver,size_mm,nodes,equations,wall_s,cpu_s,peak_rss_mb,tip_uy_mm,load1")
    stopped: set[str] = set()
    for size in SIZES:
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            nodes, fix, tip = mesh(size, work / "mesh.inp")
            neq = 3 * (nodes - fix)
            for name, card in SOLVERS.items():
                if name in stopped:
                    continue
                job = work / "job.inp"
                deck(work / "mesh.inp", job, card, tip)
                secs, cpu, rss, uy = run(job, threads)
                print(
                    f"{name},{size},{nodes},{neq},{secs:.2f},{cpu:.2f},{rss / 1024:.1f},{uy:.6f},"
                    f"{os.getloadavg()[0]:.1f}",
                    flush=True,
                )
                if rss > RSS_STOP_KB:
                    stopped.add(name)


if __name__ == "__main__":
    main()
