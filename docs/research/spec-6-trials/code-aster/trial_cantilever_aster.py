"""Trial: the CalculiX cantilever (trial_cantilever.py) run in code_aster as a cross-check.

Same beam: L = 100, h = b = 10 mm, steel E = 210000 MPa, nu = 0.3, end load
P = 100 N. Gmsh builds the same named regions and writes a MED file (the
wheel is built with MED); code_aster reads the physical groups as GROUP_MA.
run_aster is given --workdir inside the run folder; by default it works in
/tmp/run_aster_*, outside the run folder. The end load is a uniform face
traction FORCE_FACE FY = -P / (h b) on
"loaded_end" (code_aster's equivalent of a distributed load on a named
region); CalculiX used a distributing coupling with the same total force.
A modal step (CALC_MODES) gives the first frequency of the same cantilever,
compared with 1.8751^2 / (2 pi L^2) sqrt(E I / (rho A)) (Blevins 1979, table 8-1).

Install (scratch, outside the repository), sequential build without ParMETIS:
    micromamba create -p /tmp/aster-seq -c conda-forge --override-channels \
        "code-aster=18.1.17=*nompi*" python=3.12
    python3 -m venv /tmp/gmsh-venv && /tmp/gmsh-venv/bin/pip install gmsh numpy
Run:
    ASTER=/tmp/aster-seq /tmp/gmsh-venv/bin/python trial_cantilever_aster.py > output.txt
"""

from __future__ import annotations

import math
import re
import shutil
import sys
import time
from pathlib import Path

import gmsh

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import env_path, exit_status, run_supervised, succeeded

L, H, B, P = 100.0, 10.0, 10.0, 100.0
E, NU, RHO = 210000.0, 0.3, 7.85e-9
ASTER = env_path("ASTER", "/tmp/aster-seq")
RUNS = env_path("TRIAL_RUNS", "/tmp/ithax-aster-runs")

COMM = """
DEBUT(LANG='EN')
mesh = LIRE_MAILLAGE(UNITE=20, FORMAT='MED')
mesh = DEFI_GROUP(reuse=mesh, MAILLAGE=mesh,
                  CREA_GROUP_NO=_F(GROUP_MA=('clamped_end', 'loaded_end')))
model = AFFE_MODELE(MAILLAGE=mesh,
                    AFFE=_F(TOUT='OUI', PHENOMENE='MECANIQUE', MODELISATION='3D'))
steel = DEFI_MATERIAU(ELAS=_F(E={E}, NU={NU}, RHO={RHO}))
mat = AFFE_MATERIAU(MAILLAGE=mesh, AFFE=_F(TOUT='OUI', MATER=steel))
fix = AFFE_CHAR_MECA(MODELE=model, DDL_IMPO=_F(GROUP_MA='clamped_end', DX=0., DY=0., DZ=0.))
load = AFFE_CHAR_MECA(MODELE=model, FORCE_FACE=_F(GROUP_MA='loaded_end', FY={FY}))
res = MECA_STATIQUE(MODELE=model, CHAM_MATER=mat, EXCIT=(_F(CHARGE=fix), _F(CHARGE=load)))
tip = POST_RELEVE_T(ACTION=_F(INTITULE='tip', OPERATION='MOYENNE', RESULTAT=res,
                              NOM_CHAM='DEPL', GROUP_NO='loaded_end', NOM_CMP='DY'))
IMPR_TABLE(TABLE=tip, UNITE=8)
asm = ASSEMBLAGE(MODELE=model, CHAM_MATER=mat, CHARGE=fix, NUME_DDL=CO('nddl'),
                 MATR_ASSE=(_F(MATRICE=CO('kmat'), OPTION='RIGI_MECA'),
                            _F(MATRICE=CO('mmat'), OPTION='MASS_MECA')))
modes = CALC_MODES(MATR_RIGI=kmat, MATR_MASS=mmat, OPTION='PLUS_PETITE',
                   CALC_FREQ=_F(NMAX_FREQ=2))
freq = RECU_TABLE(CO=modes, NOM_PARA='FREQ')
IMPR_TABLE(TABLE=freq, UNITE=8)
IMPR_RESU(FORMAT='MED', UNITE=80, RESU=_F(RESULTAT=res))
FIN()
"""

EXPORT = """P time_limit 600
P memory_limit 2048
P ncpus 1
P mpi_nbcpu 1
F comm {wd}/job.comm D 1
F mmed {wd}/mesh.med D 20
F mess {wd}/job.mess R 6
F resu {wd}/tables.txt R 8
F rmed {wd}/result.med R 80
"""


def build(wd: Path, kind: str, size: float) -> tuple[int, int]:
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.occ.addBox(0, 0, 0, L, H, B)
    gmsh.model.occ.synchronize()
    eps = 1e-6
    for name, x in (("clamped_end", 0.0), ("loaded_end", L)):
        ents = gmsh.model.getEntitiesInBoundingBox(
            x - eps, -eps, -eps, x + eps, H + eps, B + eps, 2
        )
        gmsh.model.setPhysicalName(2, gmsh.model.addPhysicalGroup(2, [t for _, t in ents]), name)
    gmsh.model.setPhysicalName(3, gmsh.model.addPhysicalGroup(3, [1]), "beam")
    if kind == "hex20":
        for _, c in gmsh.model.getEntities(1):
            x0, y0, z0, x1, y1, z1 = gmsh.model.getBoundingBox(1, c)
            gmsh.model.mesh.setTransfiniteCurve(c, round(max(x1 - x0, y1 - y0, z1 - z0) / size) + 1)
        for _, s in gmsh.model.getEntities(2):
            gmsh.model.mesh.setTransfiniteSurface(s)
            gmsh.model.mesh.setRecombine(2, s)
        gmsh.model.mesh.setTransfiniteVolume(1)
        gmsh.option.setNumber("Mesh.SecondOrderIncomplete", 1)
    else:
        gmsh.option.setNumber("Mesh.MeshSizeMin", size)
        gmsh.option.setNumber("Mesh.MeshSizeMax", size)
    gmsh.model.mesh.generate(3)
    gmsh.model.mesh.setOrder(2)
    gmsh.write(str(wd / "mesh.med"))
    nn = len(gmsh.model.mesh.getNodes()[0])
    ne = sum(len(t) for t in gmsh.model.mesh.getElements(3)[1])
    gmsh.finalize()
    return nn, ne


def main() -> None:
    i_ = B * H**3 / 12
    d_eb = P * L**3 / (3 * E * i_)
    k = 10 * (1 + NU) / (12 + 11 * NU)
    d_t = d_eb + P * L / (k * E / (2 * (1 + NU)) * B * H)
    f1 = 1.8751**2 / (2 * math.pi * L**2) * math.sqrt(E * i_ / (RHO * B * H))
    out = run_supervised([str(ASTER / "bin" / "run_aster"), "--version"], 120.0)
    print(out.stdout.strip().splitlines()[-1])
    print(f"Known: EB {d_eb:.6f} mm, Timoshenko {d_t:.6f} mm, cantilever f1 (EB) {f1:.2f} Hz")
    for kind, size in (("hex20", 5.0), ("hex20", 2.5), ("tet10", 5.0), ("tet10", 2.5)):
        wd = RUNS / f"aster_cantilever_{kind}_{size}"
        shutil.rmtree(wd, ignore_errors=True)
        wd.mkdir(parents=True)
        nn, ne = build(wd, kind, size)
        (wd / "job.comm").write_text(COMM.format(E=E, NU=NU, RHO=RHO, FY=-P / (H * B)))
        (wd / "job.export").write_text(EXPORT.format(wd=wd))
        t0 = time.perf_counter()
        p = run_supervised(
            [
                "/usr/bin/time",
                "-v",
                "-o",
                str(wd / "time.txt"),
                str(ASTER / "bin" / "run_aster"),
                "--workdir",
                str(wd / "work"),
                str(wd / "job.export"),
            ],
            3600.0,
            cwd=wd,
            check=False,  # exit: a failed case is recorded with its last lines, then skipped
        )
        wall = time.perf_counter() - t0
        rss = int(
            re.search(
                r"Maximum resident set size \(kbytes\): (\d+)", (wd / "time.txt").read_text()
            ).group(1)
        )
        print(
            f"{kind} size {size}: nodes={nn} elements={ne} exit={exit_status(p)} wall={wall:.1f} s "
            f"peak RSS={rss / 1024:.0f} MiB"
        )
        if not succeeded(p):
            print("  last lines: " + " | ".join(p.stdout.strip().splitlines()[-6:]))
            continue
        tables = (wd / "tables.txt").read_text()
        nums = re.findall(r"(-?\d\.\d+E[+-]\d+)\s+MOMENT_0", tables)  # mean over the group
        uy = -float(nums[0])
        freqs = [float(x) for x in re.findall(r"^\s*\d+\s+(\d\.\d+E[+-]\d+)", tables, re.M)]
        print(
            f"  mean tip uy = {uy:.6f} mm ({(uy / d_eb - 1) * 100:+.2f} "
            f"% vs EB, {(uy / d_t - 1) * 100:+.2f} % vs Timoshenko)"
        )
        print(
            f"  first two frequencies: {', '.join(f'{f:.2f}' for f in freqs[:2])} Hz "
            f"({(freqs[0] / f1 - 1) * 100:+.2f} % vs EB)"
        )


if __name__ == "__main__":
    main()
