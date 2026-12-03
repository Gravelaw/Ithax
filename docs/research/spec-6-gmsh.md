# Spec 6 research: Gmsh as the shared meshing service

## Question

Spec 6 proposes Gmsh for the meshing service. Which version installs from PyPI, under which licence and with what code compiled in; may Ithax import it in-process under the spec 1 engine licence rule; how are named regions, quality controls, quadrilateral and hexahedral meshes and size fields driven from Python; and do region names survive a remesh at a different size (spec 6 acceptance test)?

## Finding

Read and run on 2026-12-03.

- **Version and install.** `pip install gmsh` gives 4.15.2, the latest on PyPI, wheel `gmsh-4.15.2-py2.py3-none-manylinux_2_24_x86_64.whl` (40,006,930 bytes, uploaded 2026-03-24, SHA-256 `4076a948ce22625330d1413d4982e22b5c69fc2f0f7951f5df64c778cf54108c`). A venv with Gmsh and numpy took 173 MB. conda-forge has the same version (`gmsh`, `python-gmsh`, GPL-2.0-or-later). The Python module is a single `gmsh.py` over a C API (`lib/libgmsh.so.4.15`, 92.6 MB).
- **What is compiled in.** `General.BuildInfo`: built 2026-03-24 on gmsh.info; OCC 7.8.1 (OpenCASCADE, statically linked), FLTK 1.3.11, PETSc 3.14.4, MED 4.1.0; build options `ALGLIB[contrib] ANN[contrib] Bamg Blas[petsc] Blossom Cgns ... Hxt ... Med Mesh Metis[contrib] Mmg ... Netgen ... OpenCASCADE OpenCASCADE-CAF OpenGL OpenMP OptHom PETSc ... QuadMeshingTools ... TetGen/BR TinyXML2[contrib] ... Voro++[contrib] WinslowUntangler Zlib tinyobjloader`. `readelf -d` lists only system libraries as NEEDED: `libGLU`, `libGL`, X11 and Xft libraries, `libfontconfig`, `libgomp`, `libstdc++`, `libz`. So **a headless server still needs the OpenGL and X11 client libraries installed** for `import gmsh` to work, although no display is used (they were present in the container).
- **Licence.** Wheel `share/doc/gmsh/LICENSE.txt` read: "GNU General Public License (GPL), Version 2 or later, with the following exception: ... permission to combine Gmsh with code included in the standard release of Netgen, METIS, OpenCASCADE and ParaView under their respective licenses". SPDX: `GPL-2.0-or-later` with a Gmsh-specific linking exception (no SPDX exception id). `METADATA`: `License: GPLv2+`. Matches the spec 6 entry read on 2026-11-05.
- **Bundled code licences.** The wheel ships only `LICENSE.txt`, `CREDITS.txt` and no third-party licence texts. CREDITS.txt names contrib code: ANN, gmm, HXT, kbipack, MathEx, METIS, mpeg_encode, Netgen, Bamg (FreeFem++), ALGLIB, Blossom ("copyright (C) 1995-1997 Bill Cook et al."), tinyxml2, Voro++, MiniZip, plus TetGen/BR "relicensed under the terms of LICENSE.txt ... thanks to a Software License Agreement" and BSD/MIT pieces (picojson, nanoflann, libOL, robin_hood). Debian's `gmsh` 4.12.1 copyright file (read from the .deb) gives: Bamg, MathEx, Netgen LGPL-2.1; kbipack, HXT GPL-2+; contrib/mmg3d GPL-3; Revoropt MPL-2.0; zipper zlib; several Expat; contrib/mobile GPL-2 (the phone app, not in the library build); and **Blossom: "License: other. Free to use for both academic and non-academic work. Concorde license is granted only for use within the Gmsh system."** OCCT 7.8 is LGPL-2.1 with the Open CASCADE exception (not read here; the wheel ships no OCCT text). Blossom is used by the default quadrilateral recombination: `Mesh.RecombinationAlgorithm` defaults to 1 (Blossom).
- **In-process import under the spec 1 rule.** GPL-2.0-or-later may be used under GPL-3.0, and GPL-3.0 section 13 allows combining with AGPL-3.0 code, so Gmsh's own licence permits a combined work with Ithax. The parts that need a lawyer are the Blossom terms ("only for use within the Gmsh system": a restriction a GPL combination may not add) and the fact that the wheel bundles OCCT, MED and others without their licence texts, which a redistributing package (the AppImage, spec 3) would have to add. A separate worker process avoids the Blossom question only if the worker is not itself Ithax code linked with Gmsh, which it would be; so the process boundary does not settle the licence point. It does help with three practical points seen here: Gmsh keeps one global model per process (`gmsh.initialize()`), OpenCASCADE writes progress text straight to file descriptor 1 even with `General.Terminal = 0` (seen in the CalculiX cantilever trial when writing and reading STEP), and a crash in a mesher must not take the service down.
- **Python interface used in the trials.** `gmsh.model.occ.addBox/addCylinder/addDisk/addRectangle/cut/intersect/importShapes` (STEP in and out), `gmsh.model.getEntitiesInBoundingBox` to pick faces by position, `addPhysicalGroup` + `setPhysicalName` for named regions, `mesh.setTransfiniteCurve/Surface/Volume` + `setRecombine` for structured hexahedra and quadrilaterals, `Mesh.RecombineAll` with `Mesh.Algorithm = 8` (frontal-Delaunay for quads), `mesh.setOrder(2)` with `Mesh.SecondOrderIncomplete = 1` (20-node serendipity hexahedra, 8-node quads), size fields `Distance` + `Threshold` + `setAsBackgroundMesh`, `getElementQualities(tags, "minSICN" | "gamma")`, and `gmsh.write("*.med" | "*.step")`.
- **Physical groups to solver regions.** A physical group of the model's top dimension becomes an element set; one of the dimension below becomes a node set and a face-based surface. CalculiX: `*ELSET`, `*NSET`, `*SURFACE, TYPE=ELEMENT` with face numbers found by matching each boundary element's corner nodes to the faces of the volume elements (`spec-6-trials/calculix/ccxlib.py`). code_aster: the MED file carries the names as `GROUP_MA` directly. Gmsh's mid-side node order differs from CalculiX's (Abaqus) order for quadratic elements; the trial matches mid-side nodes to edges by position.
- **Quality measures.** `minSICN` (signed inverse condition number, 1 best, negative inverted) and `gamma` (inscribed to circumscribed radius ratio, simplices only: it is 0 for hexahedra in the trial). `Mesh.QualityType` defaults to 2. `Mesh.Optimize` is on by default; `Mesh.OptimizeNetgen = 1` adds Netgen's optimiser.
- **Hexahedral meshing limits.** Gmsh gives all-hexahedral meshes only (a) by transfinite (mapped) meshing of blocks with four-sided faces, which needs the geometry decomposed into such blocks, or (b) by subdividing every tetrahedron into four hexahedra (`Mesh.SubdivisionAlgorithm = 2`), which gives many elements of poor shape (trial: SICN min 0.184, mean 0.584). Recombination into hex-dominant meshes (`Mesh.Recombine3DAll`) leaves pyramids and prisms. For annex A, quadratic tetrahedra (C3D10) are the practical default for imported parts; hexahedra for parametric shapes that Ithax builds itself. Alternatives for automatic hexahedra (outside this note's trials) belong to the meshing research item.

## Sources

- PyPI JSON, <https://pypi.org/pypi/gmsh/4.15.2/json>, read 2026-12-03.
- Wheel files as installed: `share/doc/gmsh/LICENSE.txt`, `CREDITS.txt`, `gmsh-4.15.2.dist-info/METADATA`, `WHEEL`, `RECORD`; `readelf -d lib/libgmsh.so.4.15`; `gmsh.option.getString("General.BuildInfo")`.
- Debian `gmsh_4.12.1+ds1-1.1build2_amd64.deb` (Ubuntu 24.04), `usr/share/doc/gmsh/copyright`, read 2026-12-03.
- conda-forge API, <https://api.anaconda.org/package/conda-forge/gmsh>, read 2026-12-03.
- Gmsh reference manual, options `Mesh.RecombinationAlgorithm`, `Mesh.SubdivisionAlgorithm`, `Mesh.QualityType`: <https://gmsh.info/doc/texinfo/gmsh.html> (defaults read from the installed library instead).

## Decision

Proposed (owner to confirm with the shared-services section of spec 6):

- **Gmsh 4.15.2 from PyPI is the meshing service**, run in a meshing worker process of Ithax that imports `gmsh`, one model per process, its stdout captured. Licence recorded as `GPL-2.0-or-later` with the Gmsh exception, `invocation` `in-process` within that worker.
- **Named regions are Gmsh physical groups**, created from Ithax's region definitions after every geometry build and before every mesh; solver adapters read them by name, never by entity tag.
- **Default element**: quadratic tetrahedra for 3D, 8-node quadrilaterals for 2D; hexahedra only where Ithax builds a block geometry itself.
- **Quality gate**: refuse a mesh with any element of `minSICN` ≤ 0 and warn below 0.1 (trial meshes: minimum 0.296 without and 0.445 with Netgen optimisation).
- **Quadrilateral recombination** uses `Mesh.RecombinationAlgorithm = 0` (simple) until the Blossom question is answered, if the lawyer review finds a problem.

Open questions:

- **Blocking (licence acceptance):** whether Ithax may import the Gmsh wheel in-process (GPL-2.0-or-later taken as GPL-3.0, combined with AGPL-3.0), given Blossom's "only within the Gmsh system" terms and the missing third-party licence texts in the wheel. Options: (a) accept in a worker process, licences page lists Gmsh and its bundled components, lawyer confirms before the first public release (recommended default, consistent with F4's deferred review); (b) drive the `gmsh` command line only through `.geo` files; (c) build a Gmsh without Blossom. Default (a) on the date of the spec 6 detailed section.
- **Reversible:** region definitions for a changed geometry. In the trial, changing the hole diameter from 20 to 24 mm kept every entity tag, but a topology change (a fillet, a hole that cuts an edge) will renumber entities; regions should be stored as selection rules (a face picked by position, normal or STEP name), re-applied after each rebuild. This links to the geometry layer research.
- **Reversible:** whether 2D models need `Mesh.Algorithm = 8` or the default 6 with recombination.

## Tested

`docs/research/spec-6-trials/gmsh/trial_regions_remesh.py`, output in `output.txt`. Gmsh 4.15.2 wheel, numpy, Python 3.13.

- **Part.** A 100 × 40 × 10 mm block with a 20 mm through hole; regions `fixed`, `load`, `hole` (faces) and `body` (volume).
- **Region names through remeshing.** Physical groups `(2, 1, 'fixed', [8]), (2, 2, 'load', [13]), (2, 3, 'hole', [7]), (3, 4, 'body', [1])` were identical after meshing at 4, 2 and 1 mm (and after the hexahedral subdivision); only the node counts changed:

  | Size (mm) | Nodes | `generate(3)` time | Nodes in fixed / load / hole |
  | --- | --- | --- | --- |
  | 4 | 989 | 0.13 s | 48 / 48 / 69 |
  | 2 | 5430 | 0.62 s | 150 / 150 / 229 |
  | 1 | 34014 | 5.03 s | 524 / 525 / 818 |

  The CalculiX trials (`spec-6-trials/calculix/`) used the same mechanism at two or three sizes each, and the region names reached the solver unchanged.
- **Geometry change.** Rebuilt with a 24 mm hole: the same names, group tags and entity tags.
- **Quality, 2 mm, second-order tetrahedra.** Default optimiser: 23,017 elements, SICN min 0.296, mean 0.809, gamma min 0.270, mean 0.780. With `Mesh.OptimizeNetgen = 1`: 22,596 elements, SICN min 0.445, mean 0.857, gamma min 0.407, mean 0.832. No element below SICN 0.1 in either.
- **Hexahedra.** Subdivision of the holed block: 92,068 8-node hexahedra, SICN min 0.184, mean 0.584. Transfinite plain box at 2.5 mm: 2,560 hexahedra, SICN 1.000.
- **Not tried:** STEP files from other CAD systems (see the geometry note), boundary layers, `Mesh.Recombine3DAll`, Mmg remeshing, and meshes above about 100,000 nodes.
