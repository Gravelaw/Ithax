"""Shared helpers for the CalculiX trials (spec 6 annex A research, issue #122).

Research code, not product code. It shows the path an adapter would take:
Gmsh physical groups (named regions) -> CalculiX *NSET / *ELSET / *SURFACE,
an input deck written into a run folder, ccx run as a separate process,
and results read back from the .dat and .frd files.

Install (scratch, outside the repository):
    apt-get install calculix-ccx time          # ccx 2.21 on Ubuntu 24.04
    python3 -m venv /tmp/gmsh-venv && /tmp/gmsh-venv/bin/pip install gmsh numpy
Run each trial_*.py with that venv's python; this file is imported by them.
For ccx 2.24 from conda-forge instead of the apt 2.21 binary:
    micromamba create -p /tmp/ccx224 -c conda-forge calculix=2.24
    CCX=/tmp/ccx224/bin/ccx TRIAL_RUNS=/tmp/ithax-ccx224 python trial_cantilever.py

Node ordering: Gmsh and CalculiX (Abaqus convention) agree on corner nodes but
not on mid-side nodes, so each quadratic element's mid-side nodes are matched to
the CalculiX edge list by distance to the edge's corner midpoint, which also
works for curved edges. Element orientation is checked from the signed volume.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TextIO

import gmsh
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import (
    Outcome,
    env_command,
    env_path,
    exit_status,
    remove_outputs,
    run_supervised,
    succeeded,
)

#: What ccx writes beside job.inp; removed before each run (review of #303, tenth finding).
OUTPUTS = (".dat", ".frd", ".sta", ".cvg", ".12d", ".out", ".exo")

# Gmsh element type -> (CalculiX type family, corner count, CalculiX edge list
# for mid-side nodes as pairs of corner indices, face list as corner indices).
HEX_FACES = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
TET_FACES = [(0, 1, 2), (0, 3, 1), (1, 3, 2), (2, 3, 0)]
QUAD_EDGES = [(0, 1), (1, 2), (2, 3), (3, 0)]
TRI_EDGES = [(0, 1), (1, 2), (2, 0)]
HEX_EDGES = [
    (0, 1),
    (1, 2),
    (2, 3),
    (3, 0),
    (4, 5),
    (5, 6),
    (6, 7),
    (7, 4),
    (0, 4),
    (1, 5),
    (2, 6),
    (3, 7),
]
TET_EDGES = [(0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)]

GMSH_TYPES = {
    17: ("hex20", 8, HEX_EDGES, HEX_FACES, 3),
    5: ("hex8", 8, [], HEX_FACES, 3),
    11: ("tet10", 4, TET_EDGES, TET_FACES, 3),
    4: ("tet4", 4, [], TET_FACES, 3),
    16: ("quad8", 4, QUAD_EDGES, QUAD_EDGES, 2),
    3: ("quad4", 4, [], QUAD_EDGES, 2),
    9: ("tri6", 3, TRI_EDGES, TRI_EDGES, 2),
    2: ("tri3", 3, [], TRI_EDGES, 2),
}


@dataclass
class Mesh:
    nodes: dict[int, np.ndarray]
    elements: list[tuple[int, list[int]]]  # (element id, CalculiX-ordered node ids)
    kind: str
    elsets: dict[str, list[int]] = field(default_factory=dict)
    nsets: dict[str, list[int]] = field(default_factory=dict)
    surfaces: dict[str, list[tuple[int, int]]] = field(default_factory=dict)  # (elem, face 1-based)


def _reorder(kind_info: tuple[Any, ...], conn: list[int], xyz: dict[int, np.ndarray]) -> list[int]:
    _, ncorner, edges, _, dim = kind_info
    corners = list(conn[:ncorner])
    # orientation: make the signed volume (3D) or area (2D, xy-plane) positive
    p = [xyz[n] for n in corners]
    if dim == 3:
        a, b, c = (
            p[1] - p[0],
            p[3 if ncorner == 8 else 2] - p[0],
            p[4 if ncorner == 8 else 3] - p[0],
        )
        sign = np.dot(np.cross(a, b), c)
        if ncorner == 4 and sign < 0:
            corners[1], corners[2] = corners[2], corners[1]
        if ncorner == 8 and sign < 0:
            corners = corners[4:] + corners[:4]
    else:
        area = 0.0
        for i in range(ncorner):
            q, r = p[i], p[(i + 1) % ncorner]
            area += q[0] * r[1] - r[0] * q[1]
        if area < 0:
            corners = corners[::-1]
    if not edges:
        return corners
    mids = list(conn[ncorner:])
    ordered = []
    for i, j in edges:
        target = 0.5 * (xyz[corners[i]] + xyz[corners[j]])
        k = min(range(len(mids)), key=lambda m: float(np.linalg.norm(xyz[mids[m]] - target)))
        ordered.append(mids.pop(k))
    return corners + ordered


@contextlib.contextmanager
def stdout_to_stderr() -> Iterator[None]:
    """OpenCASCADE's STEP reader and writer print to file descriptor 1 even with
    General.Terminal = 0; move them to stderr so the trial's stdout holds results."""
    sys.stdout.flush()
    saved = os.dup(1)
    os.dup2(2, 1)
    try:
        yield
    finally:
        sys.stdout.flush()
        os.dup2(saved, 1)
        os.close(saved)


def mesh_from_gmsh(dim: int) -> Mesh:
    """Read the current Gmsh model's mesh of dimension `dim` with its physical groups."""
    tags, coords, _ = gmsh.model.mesh.getNodes()
    xyz = {int(t): coords[3 * i : 3 * i + 3].copy() for i, t in enumerate(tags)}
    elements: list[tuple[int, list[int]]] = []
    kind = ""
    for etype, etags, enodes in zip(*gmsh.model.mesh.getElements(dim), strict=False):
        info = GMSH_TYPES[int(etype)]
        kind = info[0]
        n = len(enodes) // len(etags)
        for i, et in enumerate(etags):
            conn = [int(x) for x in enodes[n * i : n * (i + 1)]]
            elements.append((int(et), _reorder(info, conn, xyz)))
    used = {n for _, c in elements for n in c}
    mesh = Mesh({k: v for k, v in xyz.items() if k in used}, elements, kind)
    info = next(v for v in GMSH_TYPES.values() if v[0] == kind)
    ncorner, faces = info[1], info[3]
    face_index: dict[frozenset[int], tuple[int, int]] = {}
    elem_of_entity: dict[int, list[int]] = {}
    for e, conn in elements:
        for f, face in enumerate(faces):
            face_index[frozenset(conn[i] for i in face)] = (e, f + 1)
    for pdim, ptag in gmsh.model.getPhysicalGroups():
        name = gmsh.model.getPhysicalName(pdim, ptag)
        ents = gmsh.model.getEntitiesForPhysicalGroup(pdim, ptag)
        ntags: set[int] = set()
        for ent in ents:
            nt, _, _ = gmsh.model.mesh.getNodes(pdim, int(ent), includeBoundary=True)
            ntags.update(int(x) for x in nt)
        mesh.nsets[name] = sorted(ntags & used)
        if pdim == dim:
            els = []
            for ent in ents:
                for _, et, _ in zip(*gmsh.model.mesh.getElements(pdim, int(ent)), strict=False):
                    els.extend(int(x) for x in et)
            mesh.elsets[name] = sorted(els)
        elif pdim == dim - 1:
            surf = []
            for ent in ents:
                for etype, _, enodes in zip(
                    *gmsh.model.mesh.getElements(pdim, int(ent)), strict=False
                ):
                    nn = gmsh.model.mesh.getElementProperties(int(etype))[3]
                    nc = (
                        {1: 2, 2: 3, 3: 4}[pdim] if pdim < 2 else (3 if int(etype) in (2, 9) else 4)
                    )
                    for i in range(len(enodes) // nn):
                        key = frozenset(int(x) for x in enodes[nn * i : nn * i + nc])
                        surf.append(face_index[key])
            mesh.surfaces[name] = surf
    del ncorner, elem_of_entity
    return mesh


def write_mesh(f: TextIO, mesh: Mesh, eltype: str, elset_all: str = "EALL") -> None:
    f.write("*NODE, NSET=NALL\n")
    for n, p in sorted(mesh.nodes.items()):
        f.write(f"{n}, {p[0]:.12g}, {p[1]:.12g}, {p[2]:.12g}\n")
    f.write(f"*ELEMENT, TYPE={eltype}, ELSET={elset_all}\n")
    for e, conn in mesh.elements:
        items = [str(e)] + [str(x) for x in conn]
        # ccx: at most 16 entries per line, continuation lines allowed
        lines = [", ".join(items[i : i + 16]) for i in range(0, len(items), 16)]
        f.write(",\n".join(lines) + "\n")
    for name, ids in mesh.nsets.items():
        _write_set(f, "NSET", name, ids)
    for name, ids in mesh.elsets.items():
        _write_set(f, "ELSET", name, ids)
    for name, faces in mesh.surfaces.items():
        f.write(f"*SURFACE, NAME=S_{name}, TYPE=ELEMENT\n")
        for e, k in faces:
            f.write(f"{e}, S{k}\n")


def _write_set(f: TextIO, kw: str, name: str, ids: list[int]) -> None:
    f.write(f"*{kw}, {kw}={name}\n")
    for i in range(0, len(ids), 10):
        f.write(", ".join(str(x) for x in ids[i : i + 10]) + ",\n")


def ccx_binary() -> str:
    """The ccx executable: $CCX if set (e.g. a conda-forge build), else ccx on PATH."""
    return env_command("CCX") or shutil.which("ccx") or "ccx"


def ran(r: RunResult) -> bool:
    """Whether ccx finished: exit 0, not stopped, not timed out (trial_children.succeeded)."""
    return succeeded(r.outcome)


def runs_folder(default: str = "/tmp/ithax-ccx-runs") -> Path:
    """Where the trials put their run folders: $TRIAL_RUNS, or ``default``, made absolute."""
    return env_path("TRIAL_RUNS", default)


def ccx_version() -> str:
    out = run_supervised([ccx_binary(), "-v"], 60.0, check=False).stdout  # exit: ccx -v exits 201
    m = re.search(r"Version\s+(\S+)", out)
    return f"ccx {m.group(1) if m else '?'} ({ccx_binary()})"


@dataclass
class RunResult:
    outcome: Outcome  # read through succeeded() and exit_status()
    wall_s: float
    max_rss_kb: int
    stdout: str
    workdir: Path


def run_ccx(workdir: Path, job: str = "job", threads: int = 1, *, check: bool = True) -> RunResult:
    """Run ccx as a separate process in `workdir`, under /usr/bin/time -v. The outputs of an
    earlier run there are removed first; a non-zero exit raises unless ``check=False``."""
    remove_outputs(workdir, *(f"{job}{s}" for s in OUTPUTS), "spooles.out", "time.txt")
    env = dict(os.environ, OMP_NUM_THREADS=str(threads), CCX_NPROC_EQUATION_SOLVER=str(threads))
    t0 = time.perf_counter()
    p = run_supervised(
        ["/usr/bin/time", "-v", "-o", "time.txt", ccx_binary(), "-i", job],
        3600.0,
        cwd=workdir,
        env=env,
        check=check,
    )
    wall = time.perf_counter() - t0
    timetxt = (workdir / "time.txt").read_text()
    rss = int(re.search(r"Maximum resident set size \(kbytes\): (\d+)", timetxt).group(1))
    return RunResult(p.outcome, wall, rss, p.stdout + p.stderr, workdir)


def read_frd(path: Path) -> dict[str, list[dict[int, list[float]]]]:
    """Read nodal result blocks from an ASCII .frd file.

    Returns name -> list of {node: values}, one entry per step or mode."""
    out: dict[str, list[dict[int, list[float]]]] = {}
    current: dict[int, list[float]] | None = None
    with open(path) as fh:
        for line in fh:
            if line.startswith(" -4"):
                name = line[5:13].strip()
                current = {}
                out.setdefault(name, []).append(current)
            elif line.startswith(" -1") and current is not None:
                node = int(line[3:13])
                rest = line[13:].rstrip("\n")
                vals = [
                    float(rest[i : i + 12])
                    for i in range(0, len(rest), 12)
                    if rest[i : i + 12].strip()
                ]
                current[node] = vals
            elif line.startswith(" -3"):
                current = None
    return out


def frd_nodes(path: Path) -> dict[int, np.ndarray]:
    nodes: dict[int, np.ndarray] = {}
    inblock = False
    with open(path) as fh:
        for line in fh:
            if line.startswith("    2C"):
                inblock = True
                continue
            if inblock:
                if line.startswith(" -3"):
                    break
                rest = line[13:]
                nodes[int(line[3:13])] = np.array([float(rest[i : i + 12]) for i in (0, 12, 24)])
    return nodes


def dat_table(path: Path, header_regex: str, last: bool = False) -> list[list[float]]:
    """Rows of numbers following the first (or, with last=True, the last) header
    matching `header_regex` in a .dat file. A nonlinear step prints one table per
    increment; the last one is the end of the step."""
    rows: list[list[float]] = []
    lines = Path(path).read_text().splitlines()
    hits = [i for i, line in enumerate(lines) if re.search(header_regex, line)]
    if last:
        hits = hits[-1:]
    for i, _line in enumerate(lines):
        if hits and i == hits[0]:
            for nxt in lines[i + 1 :]:
                parts = nxt.split()
                if not parts:
                    if rows:
                        break
                    continue
                try:
                    rows.append([float(x) for x in parts])
                except ValueError:
                    if rows:
                        break
            break
    return rows


def resource_line(r: RunResult, mesh: Mesh) -> str:
    return (
        f"nodes={len(mesh.nodes)} elements={len(mesh.elements)} ({mesh.kind}) "
        f"ccx exit={exit_status(r.outcome)} wall={r.wall_s:.2f} s peak RSS={r.max_rss_kb / 1024:.1f} MiB"
    )
