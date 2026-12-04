"""Spec 6 trial: headless rendering of a result field with PyVista (images for reports).

Meshes the plate with a hole (Gmsh, quadratic tetrahedra), puts a made-up scalar field on
it (the distance from the hole axis; not a solver result), and renders one PNG off screen.
Also extracts the outer surface, decimates it, and writes the decimated surface as .vtp and
glTF (.glb), the candidate payloads for the interface's viewer, reporting their sizes.

The render window is chosen by VTK at run time; run_offscreen.py runs this script under
each back end in turn (no display, Xvfb, EGL, OSMesa) and records what works.

Install (scratch venv, outside the repository):
    uv venv -p 3.12 gm && VIRTUAL_ENV=$PWD/gm uv pip install gmsh==4.15.2 pyvista==0.49.3
Run: bash run_offscreen.py <venv python> > output_offscreen.txt
"""

import sys
import tempfile
import time
from pathlib import Path

import gmsh
import numpy as np
import pyvista as pv

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trial_children import path_arg, text_arg


def plate(size: float) -> pv.UnstructuredGrid:
    gmsh.initialize(["-noenv"])
    gmsh.option.setNumber("General.Terminal", 0)
    box = gmsh.model.occ.addBox(0, -20, 0, 100, 40, 5)
    hole = gmsh.model.occ.addCylinder(50, 0, -1, 0, 0, 7, 5)
    gmsh.model.occ.cut([(3, box)], [(3, hole)])
    gmsh.model.occ.synchronize()
    gmsh.option.setNumber("Mesh.MeshSizeMax", size)
    gmsh.option.setNumber("Mesh.ElementOrder", 2)
    gmsh.model.mesh.generate(3)
    with tempfile.TemporaryDirectory() as d:
        path = (
            Path(d) / "plate.vtk"
        )  # Gmsh's legacy VTK writer (pv.read of this .msh fails in meshio)
        gmsh.write(str(path))
        gmsh.finalize()
        grid = pv.read(path)
    grid = grid.extract_cells_by_type(pv.CellType.QUADRATIC_TETRA)
    r = np.hypot(grid.points[:, 0] - 50, grid.points[:, 1])
    grid.point_data["field"] = 5.0 / np.maximum(r, 5.0)
    return grid


def main() -> None:
    out = path_arg(1)
    label = text_arg(2)
    pv.OFF_SCREEN = True
    grid = plate(2.0)
    t = time.perf_counter()
    try:
        p = pv.Plotter(off_screen=True, window_size=(800, 400))
        p.add_mesh(grid, scalars="field", show_edges=False)
        p.view_isometric()
        img = p.screenshot(str(out / f"plate_{label}.png"), return_img=True)
        info = p.render_window.ReportCapabilities().splitlines()[:3]
        cls = p.render_window.GetClassName()
        p.close()
        nonblank = int((img.reshape(-1, img.shape[-1])[:, :3].std(axis=1) > 0).sum())
        print(
            f"{label}: OK {cls} {time.perf_counter() - t:.2f} s, image {img.shape}, "
            f"{nonblank} coloured pixels; {' | '.join(s.strip() for s in info)}"
        )
    except Exception as exc:
        print(f"{label}: FAILED {type(exc).__name__}: {str(exc)[:200]}")
    if label != "payload":
        return
    surf = grid.extract_surface(nonlinear_subdivision=0).triangulate()
    print(
        f"volume mesh: {grid.n_points} points, {grid.n_cells} quadratic tetrahedra; "
        f"outer surface: {surf.n_points} points, {surf.n_cells} triangles"
    )
    for target in (0.0, 0.5, 0.9):
        s = surf.decimate_pro(target, preserve_topology=True) if target else surf
        s = s.sample(surf) if target else s  # keep the field on the decimated surface
        vtp = out / f"surface_{int(target * 100)}.vtp"
        s.save(vtp, binary=True)
        glb = out / f"surface_{int(target * 100)}.glb"
        pl = pv.Plotter(off_screen=True)
        pl.add_mesh(s, scalars="field")
        pl.export_gltf(str(glb))
        pl.close()
        print(
            f"  decimate {target:.0%}: {s.n_cells} triangles; .vtp {vtp.stat().st_size} bytes;"
            f" .glb {glb.stat().st_size} bytes"
        )


if __name__ == "__main__":
    main()
