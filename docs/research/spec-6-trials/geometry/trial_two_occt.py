"""Spec 6 trial: can build123d (OCP over OCCT 8.0.1) and Gmsh (its own OCCT 7.8.1) share a process?

Builds a box with build123d, writes it to STEP, and in the same process imports that STEP
into Gmsh's OCC kernel and meshes it. Shows whether two OpenCASCADE builds clash when both
are loaded into one Python process.

Install (scratch venv, outside the repository):
    uv venv -p 3.12 b123 && VIRTUAL_ENV=$PWD/b123 uv pip install build123d==0.13.0 gmsh==4.15.2
Run (from this folder), in both import orders; output_two_occt.txt holds both runs, each
followed by its exit status, with OCCT's STEP transfer banners filtered out:
    <venv>/bin/python trial_two_occt.py build123d-first
    <venv>/bin/python trial_two_occt.py gmsh-first
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import text_arg

order = text_arg(1, "build123d-first")
# isort: off
# The order of these imports is the experiment: keep it as written.
if order == "gmsh-first":
    import gmsh
    import build123d as bd
else:
    import build123d as bd
    import gmsh
# isort: on


def main() -> None:
    print(f"order={order} build123d {bd.__version__} gmsh {gmsh.__version__}")
    with tempfile.TemporaryDirectory() as d:
        step = Path(d) / "box.step"
        bd.export_step(bd.Box(10, 20, 30), step)
        gmsh.initialize(["-noenv"])
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.occ.importShapes(str(step))
        gmsh.model.occ.synchronize()
        vol = gmsh.model.occ.getMass(3, 1)
        gmsh.option.setNumber("Mesh.MeshSizeMax", 5.0)
        gmsh.model.mesh.generate(3)
        tags, _, _ = gmsh.model.mesh.getNodes()
        print(f"  gmsh volume of build123d box={vol:.6f} (exact 6000), nodes={len(tags)}")
        gmsh.finalize()
    print("  ok")


if __name__ == "__main__":
    main()
