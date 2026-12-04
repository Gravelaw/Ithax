r"""Spec 6 trial: Gmsh's own OpenCASCADE kernel (gmsh.model.occ) as the geometry layer.

1. A parametric roll: a cylinder with chamfered end edges, at two parameter sets; faces
   named by predicate (planar end at z=0, planar end at z=L, barrel, chamfer cones), found
   with getEntitiesInBoundingBox and the surface type, then made physical groups.
2. STEP round trip: export the roll to STEP with gmsh.write, re-import with importShapes,
   and name the faces again by the same predicates.
3. Import the NIST MBE PMI FTC-11 file (public, "can be used without any restrictions").
4. Import plate_named.step (written by trial_ocp_xcaf_names.py) with
   Geometry.OCCImportLabels=1 and list the names Gmsh sees.

Install (scratch venv, outside the repository):
    uv venv -p 3.12 gm && VIRTUAL_ENV=$PWD/gm uv pip install gmsh==4.15.2
Run (from this folder):
    <venv>/bin/python trial_gmsh_occ.py | grep -v -E '\*\*|^\s*$|\[0m' > output_gmsh_occ.txt
    (the filter drops OCCT's STEP transfer banners, which go to stdout)
"""

import math
import tempfile
import time
from pathlib import Path

t0 = time.perf_counter()
import gmsh  # noqa: E402

IMPORT_S = time.perf_counter() - t0
HERE = Path(__file__).parent
EPS = 1e-6


def roll(radius: float, length: float, chamfer: float) -> int:
    vol = gmsh.model.occ.addCylinder(0, 0, 0, 0, 0, length, radius)
    gmsh.model.occ.synchronize()
    faces = [s for _, s in gmsh.model.getBoundary([(3, vol)], oriented=False)]
    curves: list[int] = []
    planes: list[int] = []
    for s in faces:
        if gmsh.model.getType(2, s) != "Plane":
            continue
        for _, e in gmsh.model.getBoundary([(2, s)], oriented=False):
            curves.append(abs(e))
            planes.append(s)
    out = gmsh.model.occ.chamfer([vol], curves, planes, [chamfer] * len(curves))
    gmsh.model.occ.synchronize()
    return out[0][1]


def name_roll_faces(length: float) -> dict[str, list[int]]:
    names: dict[str, list[int]] = {
        "end_z0": [],
        "end_zL": [],
        "barrel": [],
        "chamfer": [],
        "other": [],
    }
    for _, s in gmsh.model.getEntities(2):
        kind = gmsh.model.getType(2, s)
        _xmin, _ymin, zmin, _xmax, _ymax, zmax = gmsh.model.getBoundingBox(2, s)
        if kind == "Plane" and abs(zmax - zmin) < EPS * 10:
            names[
                "end_z0" if abs(zmin) < 1e-3 else "end_zL" if abs(zmin - length) < 1e-3 else "other"
            ].append(s)
        elif kind == "Cylinder":
            names["barrel"].append(s)
        elif kind == "Cone":
            names["chamfer"].append(s)
        else:
            names["other"].append(f"{s}:{kind}")  # type: ignore[arg-type]
    return names


def trial_roll(tmp: Path) -> None:
    for radius, length, chamfer in [(0.10, 1.0, 0.01), (0.15, 1.6, 0.02)]:
        gmsh.clear()
        gmsh.model.add("roll")
        v = roll(radius, length, chamfer)
        mass = gmsh.model.occ.getMass(3, v)
        # Pappus: each 45-degree chamfer removes a ring of triangular section c^2/2 whose
        # centroid lies at radius R - c/3.
        exact = (
            math.pi * radius**2 * length - 2 * 2 * math.pi * (radius - chamfer / 3) * chamfer**2 / 2
        )
        print(f"roll R={radius} L={length} c={chamfer}: volume={mass:.9f} exact={exact:.9f}")
        names = name_roll_faces(length)
        print(f"  faces {[(s, gmsh.model.getType(2, s)) for _, s in gmsh.model.getEntities(2)]}")
        print(f"  named (built): {names}")
        step = tmp / "roll.step"
        gmsh.write(str(step))
        gmsh.clear()
        gmsh.model.add("back")
        ents = gmsh.model.occ.importShapes(str(step))
        gmsh.model.occ.synchronize()
        print(f"  STEP {step.stat().st_size} bytes; re-imported {ents}")
        print(f"  named (reimported): {name_roll_faces(length)}")


def trial_nist() -> None:
    gmsh.clear()
    gmsh.model.add("nist")
    t = time.perf_counter()
    ents = gmsh.model.occ.importShapes(str(HERE / "nist_ftc_11_asme1_rb.stp"))
    gmsh.model.occ.synchronize()
    print(f"NIST FTC-11: importShapes {time.perf_counter() - t:.3f} s -> {ents}")
    kinds: dict[str, int] = {}
    for _, s in gmsh.model.getEntities(2):
        k = gmsh.model.getType(2, s)
        kinds[k] = kinds.get(k, 0) + 1
    vol = sum(gmsh.model.occ.getMass(3, v) for _, v in gmsh.model.getEntities(3))
    print(
        f"  volumes={len(gmsh.model.getEntities(3))} surfaces={len(gmsh.model.getEntities(2))} "
        f"kinds={kinds} volume={vol:.3f}"
    )
    print(f"  bbox={[round(x, 4) for x in gmsh.model.getBoundingBox(-1, -1)]}")


def trial_labels() -> None:
    path = HERE / "plate_named.step"
    if not path.exists():
        print("plate_named.step missing: run trial_ocp_xcaf_names.py first")
        return
    gmsh.clear()
    gmsh.model.add("labels")
    gmsh.option.setNumber("Geometry.OCCImportLabels", 1)
    gmsh.model.occ.importShapes(str(path))
    gmsh.model.occ.synchronize()
    print("plate_named.step with Geometry.OCCImportLabels=1")
    for dim in (2, 3):
        for _, tag in gmsh.model.getEntities(dim):
            name = gmsh.model.getEntityName(dim, tag)
            if name:
                print(f"  entity ({dim},{tag}) name={name!r}")
    print(f"  physical groups: {gmsh.model.getPhysicalGroups()}")


def main() -> None:
    gmsh.initialize(["-noenv"])
    gmsh.option.setNumber("General.Terminal", 0)
    print(f"gmsh {gmsh.__version__}  import {IMPORT_S:.2f} s")
    print(f"Gmsh build options: {gmsh.option.getString('General.BuildOptions')}")
    with tempfile.TemporaryDirectory() as d:
        trial_roll(Path(d))
    trial_nist()
    trial_labels()
    gmsh.finalize()


if __name__ == "__main__":
    main()
