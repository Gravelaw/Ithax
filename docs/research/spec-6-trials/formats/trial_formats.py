"""Spec 6 trial: mesh and result formats, and what each conversion loses.

1. Gmsh meshes a plate with a hole (100 x 40 x 5 mm, hole radius 5 mm) with quadratic
   tetrahedra and four physical groups (volume "plate"; surfaces "clamped_end",
   "loaded_end", "hole"), and writes .msh 4.1 (ASCII and binary), .msh 2.2 and its own .inp.
2. meshio reads the .msh 4.1 and writes .inp, .vtu, .xdmf (+ .h5), .med and .exo; each file is
   read back and the script reports what survived: points, cells by type, named sets,
   cell data and field data.
3. Node order of quadratic tetrahedra: the volume of the meshed plate is summed with VTK's
   cell sizes after each route (a wrong mid-side node order changes the volume or makes
   cells inverted), against the exact volume 100*40*5 - pi*5^2*5.
4. Result fields: a point field (displacement u = (1e-3 x, 0, 0) mm) and a cell field are
   written to .vtu by meshio and read back with PyVista; also an XDMF time series (meshio)
   and VTKHDF (VTK's own HDF5 format, written and read by PyVista/VTK).

Install (scratch venv, outside the repository):
    uv venv -p 3.12 gm && VIRTUAL_ENV=$PWD/gm uv pip install gmsh==4.15.2 meshio==5.3.5 \
        pyvista==0.49.3 h5py==3.16.0 netCDF4==1.7.5.1.post1   # vtk 9.7.2 comes with pyvista;
    netCDF4 only for meshio's Exodus writer
Run (from this folder):
    <venv>/bin/python trial_formats.py > output_formats.txt
"""

import math
import os
import tempfile
import warnings
from pathlib import Path

import gmsh
import meshio
import numpy as np
import pyvista as pv

EXACT_VOLUME = 100 * 40 * 5 - math.pi * 5**2 * 5


def make_mesh(work: Path) -> dict[str, Path]:
    gmsh.initialize(["-noenv"])
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("plate")
    box = gmsh.model.occ.addBox(0, -20, 0, 100, 40, 5)
    hole = gmsh.model.occ.addCylinder(50, 0, -1, 0, 0, 7, 5)
    gmsh.model.occ.cut([(3, box)], [(3, hole)])
    gmsh.model.occ.synchronize()
    groups: dict[str, list[int]] = {"clamped_end": [], "loaded_end": [], "hole": []}
    for _, s in gmsh.model.getEntities(2):
        x0, _, _, x1, _, _ = gmsh.model.getBoundingBox(2, s)
        if x1 < 1e-6:
            groups["clamped_end"].append(s)
        elif x0 > 100 - 1e-6:
            groups["loaded_end"].append(s)
        elif gmsh.model.getType(2, s) == "Cylinder":
            groups["hole"].append(s)
    gmsh.model.addPhysicalGroup(3, [v for _, v in gmsh.model.getEntities(3)], name="plate")
    for name, tags in groups.items():
        gmsh.model.addPhysicalGroup(2, tags, name=name)
    gmsh.option.setNumber("Mesh.MeshSizeMax", 4.0)
    gmsh.option.setNumber("Mesh.ElementOrder", 2)
    gmsh.model.mesh.generate(3)
    nodes = len(gmsh.model.mesh.getNodes()[0])
    print(
        f"gmsh {gmsh.__version__}: {nodes} nodes; physical groups "
        f"{[(d, gmsh.model.getPhysicalName(d, t)) for d, t in gmsh.model.getPhysicalGroups()]}"
    )
    out = {}
    for key, name, opts in [
        ("msh41", "plate41.msh", {"Mesh.MshFileVersion": 4.1, "Mesh.Binary": 0}),
        ("msh41b", "plate41b.msh", {"Mesh.MshFileVersion": 4.1, "Mesh.Binary": 1}),
        ("msh22", "plate22.msh", {"Mesh.MshFileVersion": 2.2, "Mesh.Binary": 0}),
        ("gmsh_inp", "plate_gmsh.inp", {"Mesh.SaveGroupsOfNodes": 1}),
    ]:
        for k, v in opts.items():
            gmsh.option.setNumber(k, v)
        out[key] = work / name
        gmsh.write(str(out[key]))
    gmsh.finalize()
    return out


def summary(m: meshio.Mesh) -> str:
    cells = [(c.type, len(c.data)) for c in m.cells]  # one block per entity
    sets = {k: [len(x) if x is not None else 0 for x in v] for k, v in m.cell_sets.items()}
    psets = {k: len(v) for k, v in m.point_sets.items()}
    return (
        f"points={len(m.points)} cells={cells}\n      cell_sets={sets}\n"
        f"      point_sets={psets}\n      cell_data={list(m.cell_data)} "
        f"point_data={list(m.point_data)} field_data={dict(m.field_data)}"
    )


def volume(path: Path) -> str:
    grid = pv.read(path)
    if isinstance(grid, pv.MultiBlock):
        grid = grid.combine()
    tets = grid.extract_cells_by_type([pv.CellType.QUADRATIC_TETRA, pv.CellType.TETRA])
    sizes = tets.compute_cell_sizes(length=False, area=False, volume=True)["Volume"]
    return (
        f"VTK volume of tetrahedra={sizes.sum():.4f} (exact {EXACT_VOLUME:.4f}), "
        f"negative cells={(sizes < 0).sum()}"
    )


def merged(m: meshio.Mesh) -> meshio.Mesh:
    """One block per cell type, keeping only the physical-group number as cell data."""
    blocks: dict[str, list[np.ndarray]] = {}
    phys: dict[str, list[np.ndarray]] = {}
    for block, tag in zip(m.cells, m.cell_data["gmsh:physical"], strict=True):
        blocks.setdefault(block.type, []).append(block.data)
        phys.setdefault(block.type, []).append(tag)
    return meshio.Mesh(
        m.points,
        [(t, np.vstack(b)) for t, b in blocks.items()],
        cell_data={"gmsh:physical": [np.concatenate(phys[t]) for t in blocks]},
        field_data=m.field_data,
    )


def write_read(m: meshio.Mesh, work: Path, label: str, stem: str) -> None:
    for ext in ("inp", "vtu", "xdmf", "med", "exo"):
        out = work / f"{stem}.{ext}"
        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                meshio.write(out, m)
            note = "; ".join(sorted({str(w.message)[:90] for w in caught}))
            size = sum(
                p.stat().st_size
                for p in work.glob(f"{stem}.*")
                if p.suffix in (f".{ext}", ".h5") and (ext == "xdmf" or p.suffix != ".h5")
            )
            back = meshio.read(out)
            print(
                f"  {label} -> .{ext} ({size} bytes){' warnings: ' + note if note else ''}"
                f"\n      read back: {summary(back)}"
            )
        except (Exception, SystemExit) as exc:
            print(f"  {label} -> .{ext}: FAILED {type(exc).__name__}: {exc}")
        for p in work.glob(f"{stem}.h5"):
            p.unlink()


def conversions(files: dict[str, Path], work: Path) -> meshio.Mesh:
    m = meshio.read(files["msh41"])
    print(f"meshio {meshio.__version__} read .msh 4.1:\n      {summary(m)}")
    for key in ("msh41b", "msh22", "gmsh_inp"):
        try:
            back = summary(meshio.read(files[key]))
        except (Exception, SystemExit) as exc:  # meshio 5.3.5 calls sys.exit on a failed read
            back = f"FAILED {type(exc).__name__}: {exc}"
        print(f"  meshio read {files[key].name} ({files[key].stat().st_size} bytes):\n      {back}")
    write_read(m, work, ".msh 4.1 as read", "plate_meshio")
    write_read(merged(m), work, ".msh 4.1, blocks merged by type", "plate_merged")
    cards = sorted(
        {
            ln.strip()
            for ln in (work / "plate_meshio.inp").read_text().splitlines()
            if ln.upper().startswith(("*ELEMENT", "*ELSET", "*NSET"))
        }
    )
    print(f"  keyword lines meshio wrote to .inp: {cards}")
    cards = sorted(
        {
            ln.strip()
            for ln in files["gmsh_inp"].read_text().splitlines()
            if ln.upper().startswith(("*ELEMENT", "*ELSET", "*NSET"))
        }
    )
    print(f"  keyword lines Gmsh wrote to .inp (Mesh.SaveGroupsOfNodes=1): {cards}")
    return m


def node_order(files: dict[str, Path], work: Path) -> None:
    print("quadratic tetrahedra node order (volume by VTK):")
    print(f"  meshio .msh -> .vtu: {volume(work / 'plate_meshio.vtu')}")
    m = meshio.read(files["msh41"])
    swapped = [
        (c.type, c.data[:, [0, 1, 2, 3, 4, 5, 6, 7, 9, 8]] if c.type == "tetra10" else c.data)
        for c in m.cells
    ]
    meshio.write(work / "swapped.vtu", meshio.Mesh(m.points, swapped))
    print(f"  control, mid-side nodes 9 and 10 swapped on purpose: {volume(work / 'swapped.vtu')}")
    m = meshio.read(work / "plate_meshio.inp")
    meshio.write(work / "via_inp.vtu", m)
    print(f"  meshio .inp -> meshio -> .vtu: {volume(work / 'via_inp.vtu')}")
    print(f"  pyvista reads .msh 4.1 directly (via meshio): {volume(files['msh41'])}")


def fields(m: meshio.Mesh, work: Path) -> None:
    tets = m.get_cells_type("tetra10")
    u = np.zeros_like(m.points)
    u[:, 0] = 1e-3 * m.points[:, 0]
    cid = np.arange(len(tets), dtype=np.float64)
    out = meshio.Mesh(
        m.points, [("tetra10", tets)], point_data={"displacement": u}, cell_data={"cell_id": [cid]}
    )
    path = work / "result.vtu"
    out.write(path)
    grid = pv.read(path)
    err = np.abs(grid.point_data["displacement"] - u).max()
    print(
        f"result .vtu ({path.stat().st_size} bytes) read by pyvista: arrays "
        f"{list(grid.point_data)} + {list(grid.cell_data)}; max |u - u_written| = {err:.3e}; "
        f"cell type {grid.celltypes[0]} (24 = VTK_QUADRATIC_TETRA)"
    )
    xdmf = work / "series.xdmf"  # meshio 5.3.5 writes series.h5 into the working directory
    os.chdir(work)
    with meshio.xdmf.TimeSeriesWriter(xdmf) as w:
        w.write_points_cells(m.points, [("tetra10", tets)])
        for t in (0.0, 0.5, 1.0):
            w.write_data(t, point_data={"displacement": u * t})
    with meshio.xdmf.TimeSeriesReader(xdmf) as r:
        r.read_points_cells()
        steps = [r.read_data(k)[0] for k in range(r.num_steps)]
    h5 = sum(p.stat().st_size for p in work.glob("series*"))
    print(f"XDMF time series ({h5} bytes with .h5): meshio read back times {steps}")
    try:
        g = pv.read(xdmf)
        if isinstance(g, pv.MultiBlock):
            print(
                f"  pyvista.read(.xdmf): MultiBlock of {g.n_blocks} blocks, "
                f"first: {type(g[0]).__name__} n_points={g[0].n_points} "
                f"arrays={list(g[0].point_data)}"
            )
        else:
            print(f"  pyvista.read(.xdmf): {type(g).__name__} n_points={g.n_points}")
    except Exception as exc:
        print(f"  pyvista.read(.xdmf) FAILED {type(exc).__name__}: {str(exc)[:120]}")
    hdf = work / "result.vtkhdf"
    try:
        grid.save(hdf)
        back = pv.read(hdf)
        err = np.abs(back.point_data["displacement"] - u).max()
        print(
            f"VTKHDF ({hdf.stat().st_size} bytes): pyvista wrote and read back, "
            f"cell type {back.celltypes[0]}, max |u - u_written| = {err:.3e}"
        )
    except Exception as exc:
        print(f"VTKHDF FAILED {type(exc).__name__}: {str(exc)[:160]}")


def main() -> None:
    print(f"pyvista {pv.__version__}, vtk {pv.vtk_version_info}")
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)
        files = make_mesh(work)
        for _k, p in files.items():
            print(f"  gmsh wrote {p.name}: {p.stat().st_size} bytes")
        m = conversions(files, work)
        node_order(files, work)
        fields(m, work)


if __name__ == "__main__":
    main()
