"""Trial: named regions (Gmsh physical groups) through a remesh, mesh quality
measures, Netgen optimisation and all-hexahedral subdivision.

Part: a 100 x 40 x 10 mm block with a 20 mm through hole (OCC kernel).
Named regions: "fixed" (x = 0 face), "load" (x = 100 face), "hole" (the
cylindrical face), "body" (the volume).

1. Remesh at sizes 4, 2 and 1 mm: the physical groups (dim, tag, name) and the
   entities in each group are printed and compared; node and element counts
   in each group change, names and tags do not.
2. A geometry change (hole diameter 20 -> 24 mm), rebuilt from scratch: are the
   entity tags the same? This decides whether a stored region may keep entity
   tags or must be re-found by a geometric rule.
3. Quality: minimum and mean SICN and gamma of the second-order tetrahedral
   mesh, without and with Mesh.OptimizeNetgen.
4. Hexahedra: Mesh.SubdivisionAlgorithm = 2 (every tetrahedron split into four
   hexahedra) and the transfinite + recombine route on a plain box.

Install: python3 -m venv /tmp/gmsh-venv && /tmp/gmsh-venv/bin/pip install gmsh numpy
Run:     /tmp/gmsh-venv/bin/python trial_regions_remesh.py > output.txt
"""

from __future__ import annotations

import time

import gmsh
import numpy as np

EPS = 1e-6


def build(hole_d: float) -> None:
    gmsh.model.add(f"block_{hole_d}")
    occ = gmsh.model.occ
    box = occ.addBox(0, 0, 0, 100, 40, 10)
    cyl = occ.addCylinder(50, 20, 0, 0, 0, 10, hole_d / 2)
    occ.cut([(3, box)], [(3, cyl)])
    occ.synchronize()
    find = gmsh.model.getEntitiesInBoundingBox
    fixed = find(-EPS, -EPS, -EPS, EPS, 40 + EPS, 10 + EPS, 2)
    load = find(100 - EPS, -EPS, -EPS, 100 + EPS, 40 + EPS, 10 + EPS, 2)
    r = hole_d / 2
    hole = find(50 - r - EPS, 20 - r - EPS, -EPS, 50 + r + EPS, 20 + r + EPS, 10 + EPS, 2)
    for name, ents in (("fixed", fixed), ("load", load), ("hole", hole)):
        gmsh.model.setPhysicalName(2, gmsh.model.addPhysicalGroup(2, [t for _, t in ents]), name)
    vols = [t for _, t in gmsh.model.getEntities(3)]
    gmsh.model.setPhysicalName(3, gmsh.model.addPhysicalGroup(3, vols), "body")


def groups() -> list[tuple[int, int, str, list[int]]]:
    return [
        (
            d,
            t,
            gmsh.model.getPhysicalName(d, t),
            [int(e) for e in gmsh.model.getEntitiesForPhysicalGroup(d, t)],
        )
        for d, t in gmsh.model.getPhysicalGroups()
    ]


def group_counts() -> str:
    parts = []
    for d, t in gmsh.model.getPhysicalGroups():
        nodes, _ = gmsh.model.mesh.getNodesForPhysicalGroup(d, t)
        parts.append(f"{gmsh.model.getPhysicalName(d, t)}:{len(nodes)} nodes")
    return ", ".join(parts)


def quality(label: str) -> None:
    types, tags, _ = gmsh.model.mesh.getElements(3)
    allt = np.concatenate(tags)
    sicn = gmsh.model.mesh.getElementQualities(allt, "minSICN")
    gam = gmsh.model.mesh.getElementQualities(allt, "gamma")
    names = [gmsh.model.mesh.getElementProperties(int(t))[0] for t in types]
    print(
        f"  {label}: {len(allt)} elements {names}; SICN "
        f"min {sicn.min():.3f} mean {sicn.mean():.3f}; "
        f"gamma min {gam.min():.3f} mean {gam.mean():.3f}; "
        f"elements with SICN < 0.1: {(sicn < 0.1).sum()}"
    )


def main() -> None:
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    print("gmsh", gmsh.__version__)
    build(20.0)
    first = groups()
    print("Physical groups (dim, tag, name, entities):", first)
    for size in (4.0, 2.0, 1.0):
        gmsh.model.mesh.clear()
        gmsh.option.setNumber("Mesh.MeshSizeMax", size)
        t0 = time.perf_counter()
        gmsh.model.mesh.generate(3)
        dt = time.perf_counter() - t0
        same = groups() == first
        print(
            f"size {size}: {len(gmsh.model.mesh.getNodes()[0])} nodes, generate(3) {dt:.2f} s; "
            f"groups identical to first: {same}; {group_counts()}"
        )
    # 2. geometry change
    build(24.0)
    second = groups()
    print("After hole 20 -> 24 mm, groups:", second)
    print("  same names, tags and entity tags as before:", second == first)
    # 3. quality on a second-order tetrahedral mesh, then Netgen optimisation
    gmsh.model.setCurrent("block_20.0")
    gmsh.model.mesh.clear()
    gmsh.option.setNumber("Mesh.MeshSizeMax", 2.0)
    gmsh.model.mesh.generate(3)
    gmsh.model.mesh.setOrder(2)
    quality("tet10, default optimiser")
    gmsh.model.mesh.clear()
    gmsh.option.setNumber("Mesh.OptimizeNetgen", 1)
    gmsh.model.mesh.generate(3)
    gmsh.model.mesh.setOrder(2)
    quality("tet10, Mesh.OptimizeNetgen = 1")
    gmsh.option.setNumber("Mesh.OptimizeNetgen", 0)
    # 4. hexahedra
    gmsh.model.mesh.clear()
    gmsh.option.setNumber("Mesh.SubdivisionAlgorithm", 2)
    gmsh.model.mesh.generate(3)
    quality("all-hex by subdivision (Mesh.SubdivisionAlgorithm = 2)")
    print("  groups still identical:", groups() == first, ";", group_counts())
    gmsh.option.setNumber("Mesh.SubdivisionAlgorithm", 0)
    gmsh.model.add("plain_box")
    gmsh.model.occ.addBox(0, 0, 0, 100, 40, 10)
    gmsh.model.occ.synchronize()
    for _, c in gmsh.model.getEntities(1):
        x0, y0, z0, x1, y1, z1 = gmsh.model.getBoundingBox(1, c)
        gmsh.model.mesh.setTransfiniteCurve(c, round(max(x1 - x0, y1 - y0, z1 - z0) / 2.5) + 1)
    for _, s in gmsh.model.getEntities(2):
        gmsh.model.mesh.setTransfiniteSurface(s)
        gmsh.model.mesh.setRecombine(2, s)
    gmsh.model.mesh.setTransfiniteVolume(1)
    gmsh.model.mesh.generate(3)
    quality("plain box, transfinite + recombine")
    gmsh.finalize()


if __name__ == "__main__":
    main()
