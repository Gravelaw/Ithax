"""Spec 6 trial: build123d (over OCP / OpenCASCADE) as the geometry layer.

Builds a parametric plate with a central hole at two parameter sets, exports STEP,
re-imports it, and names faces by geometric predicates ("face with normal -x at x=0")
rather than by face index, to show that named regions survive a parameter change while
face order need not. Also imports a public STEP file (NIST MBE PMI FTC-11, geometry only,
"can be used without any restrictions" per the NIST download page) and lists its faces.

Install (scratch venv, outside the repository):
    uv venv -p 3.12 b123 && VIRTUAL_ENV=$PWD/b123 uv pip install build123d==0.13.0
Run (from this folder):
    <venv>/bin/python trial_build123d.py > output_build123d.txt
"""

import sys
import tempfile
import time
from pathlib import Path

t0 = time.perf_counter()
import build123d as bd  # noqa: E402

IMPORT_S = time.perf_counter() - t0
HERE = Path(__file__).parent
TOL = 1e-6


def plate(length: float, width: float, thick: float, radius: float) -> bd.Part:
    """Plate on [0, L] x [-W/2, W/2] x [0, t] with a through hole at its centre."""
    box = bd.Box(length, width, thick, align=(bd.Align.MIN, bd.Align.CENTER, bd.Align.MIN))
    hole = bd.Cylinder(radius, thick * 3).translate((length / 2, 0, thick / 2))
    return box - hole


def name_faces(shape: bd.Shape, length: float) -> dict[str, list[int]]:
    """Name faces by predicate on geometry; returns name -> face indices in this shape."""
    names: dict[str, list[int]] = {"clamped_end": [], "loaded_end": [], "hole": [], "other": []}
    for i, f in enumerate(shape.faces()):
        c = f.center()
        kind = f.geom_type
        if kind == bd.GeomType.PLANE:
            n = f.normal_at(c)
            if abs(n.X + 1) < TOL and abs(c.X) < TOL:
                names["clamped_end"].append(i)
                continue
            if abs(n.X - 1) < TOL and abs(c.X - length) < TOL:
                names["loaded_end"].append(i)
                continue
        if kind == bd.GeomType.CYLINDER:
            names["hole"].append(i)
            continue
        names["other"].append(i)
    return names


def describe(shape: bd.Shape) -> None:
    print(
        f"  solids={len(shape.solids())} faces={len(shape.faces())} "
        f"edges={len(shape.edges())} volume={shape.volume:.6f}"
    )
    for i, f in enumerate(shape.faces()):
        c = f.center()
        print(
            f"   face {i:2d} {f.geom_type.name:8s} area={f.area:10.4f} "
            f"centre=({c.X:8.3f},{c.Y:8.3f},{c.Z:8.3f})"
        )


def trial_plate(tmp: Path) -> None:
    for params in [(100.0, 40.0, 5.0, 5.0), (120.0, 40.0, 5.0, 8.0)]:
        length, width, thick, radius = params
        print(f"plate L={length} W={width} t={thick} r={radius}")
        part = plate(*params)
        expected = length * width * thick - 3.141592653589793 * radius**2 * thick
        print(f"  built volume={part.volume:.6f} expected={expected:.6f}")
        step = tmp / f"plate_{int(length)}_{int(radius)}.step"
        bd.export_step(part, step)
        print(f"  STEP written: {step.stat().st_size} bytes")
        back = bd.import_step(step)
        describe(back)
        print(f"  named (built):     {name_faces(part, length)}")
        print(f"  named (reimported):{name_faces(back, length)}")


def trial_labels(tmp: Path) -> None:
    """Do face labels written by build123d survive a STEP round trip?"""
    part = plate(100.0, 40.0, 5.0, 5.0)
    names = name_faces(part, 100.0)
    faces = part.faces()
    for name, idx in names.items():
        for i in idx:
            faces[i].label = name
    part.label = "plate"
    step = tmp / "plate_labelled.step"
    bd.export_step(part, step)
    text = step.read_text(errors="replace")
    for name in ("clamped_end", "loaded_end", "hole", "plate"):
        print(f"  label {name!r} present in STEP text: {name in text}")
    back = bd.import_step(step)
    print(
        f"  re-imported labels: top={back.label!r} faces={sorted({f.label for f in back.faces()})}"
    )


def trial_nist() -> None:
    path = HERE / "nist_ftc_11_asme1_rb.stp"
    t = time.perf_counter()
    shape = bd.import_step(path)
    print(f"NIST FTC-11 import {time.perf_counter() - t:.3f} s")
    print(
        f"  solids={len(shape.solids())} faces={len(shape.faces())} "
        f"volume={shape.volume:.3f} bbox={shape.bounding_box().size}"
    )
    kinds: dict[str, int] = {}
    for f in shape.faces():
        kinds[f.geom_type.name] = kinds.get(f.geom_type.name, 0) + 1
    print(f"  face kinds: {kinds}")


def main() -> None:
    print(f"python {sys.version.split()[0]}  build123d {bd.__version__}")
    print(f"import build123d: {IMPORT_S:.2f} s")
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        trial_plate(tmp)
        print("labels through STEP")
        trial_labels(tmp)
    trial_nist()


if __name__ == "__main__":
    main()
