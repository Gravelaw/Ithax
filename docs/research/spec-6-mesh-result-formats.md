# Spec 6 research: mesh and result formats

## Question

Each physics engine reads its own mesh format and writes its own results: Gmsh writes `.msh`, CalculiX reads Abaqus-style `.inp` and writes `.frd`, OpenFOAM keeps a case folder, Code\_Aster uses MED. Which conversion tools exist between them, and what does each conversion lose: named sets (Gmsh physical groups), higher-order elements, cell data, field data? Which readers exist for CalculiX's `.frd` and OpenFOAM's results, and under which licences? Should Ithax's common result format be VTU, or XDMF with HDF5?

## Finding

Read and tried on 2026-12-03 (Ubuntu 24.04, Python 3.12, Gmsh 4.15.2, meshio 5.3.5, PyVista 0.49.3 with VTK 9.7.2, h5py 3.16.0, netCDF4 1.7.5.1, CalculiX 2.21 from Ubuntu).

### Tools

| Tool | Version (date) | Licence, as read | Role |
| --- | --- | --- | --- |
| meshio | 5.3.5 (uploaded 2024-01-31; no release since) | MIT (`LICENSE.txt` in the repository; PyPI classifier) | Reads and writes some 30 mesh formats in Python, including Gmsh `.msh`, Abaqus `.inp`, VTU, XDMF, Exodus and MED |
| Gmsh's own writers | 4.15.2 | see the meshing note | Writes `.msh` 2.2 and 4.1, `.inp`, `.vtk`, `.med`, `.unv` and others from its model |
| VTK readers (through PyVista) | 9.7.2 | BSD-3-Clause (viewer note) | VTU/VTP and VTKHDF, XDMF 2, Exodus, OpenFOAM case folders (`vtkOpenFOAMReader`), and more |
| ccx2paraview | 3.2.0 (2024-12-19) | `GPL-3.0` (PyPI metadata; `LICENSE` in calculix/ccx2paraview is GPL-3.0) | Converts CalculiX `.frd` to `.vtu` or `.vtk`, one file per output time |
| pygccx | not on PyPI | GPL-3.0 (`LICENSE`, calculix/pygccx, master) | A Python layer that writes CalculiX input and reads `.frd`; not tried |
| foamToVTK | ships with OpenFOAM | OpenFOAM's GPL-3.0 | Converts an OpenFOAM case to VTK files; not run here |

### What each conversion keeps

The trial (`trial_formats.py`, `output_formats.txt`) meshed a plate with a hole (100 × 40 × 5 mm, hole radius 5 mm) with 4,434 nodes in 2,119 quadratic tetrahedra and 118 quadratic triangles, under four physical groups: the volume `plate` and the surfaces `clamped_end`, `loaded_end` and `hole`.

| Route | Elements | Group names | Group membership | Cell and field data | Notes |
| --- | --- | --- | --- | --- | --- |
| Gmsh `.msh` 4.1 → meshio (ASCII 293,870 bytes; binary 338,211) | `tetra10`, `triangle6`, one block per Gmsh entity | yes: `cell_sets` and `field_data` | yes | `gmsh:physical`, `gmsh:geometrical` | The reference |
| Gmsh `.msh` 2.2 → meshio (309,003 bytes) | kept | in `field_data` only | through the `gmsh:physical` numbers | kept | `cell_sets` empty |
| meshio → `.inp` (466,477 bytes) | written as `C3D10MH` and `CPE6` | yes, as `*ELSET` | yes | lost | `C3D10MH` is the Abaqus hybrid tetrahedron and `CPE6` a plane-strain triangle: wrong types for a CalculiX solid model; no `*NSET`; also writes an `*ELSET` named `gmsh:bounding_entities` |
| Gmsh → `.inp` itself (349,079 bytes, `Mesh.SaveGroupsOfNodes=1`) | `C3D10`, and `CPS6` for the surface groups | yes, as `*ELSET` and `*NSET` | yes | none | meshio could not read it back ("Element type not available: CPS6"), and meshio 5.3.5 then calls `sys.exit(1)` instead of raising. CalculiX would treat the `CPS6` as plane-stress elements, so an adapter must drop them (done in `../estimation/trial_ccx_scaling.py`) |
| meshio → `.vtu` (135,427 bytes) | kept, VTK type 24 | lost | merged into one integer array named `clamped_end-loaded_end-hole-plate-gmsh:bounding_entities` | `gmsh:physical` kept as an integer array; `field_data` lost | meshio prints "VTU format cannot write cell_sets" |
| meshio → `.xdmf` + `.h5` | | | | | Fails: `KeyError: 36`, with blocks as read and with blocks merged by type, on this mesh of quadratic triangles and tetrahedra |
| meshio → `.med` | | | | | Fails with blocks as read ("MED files cannot have two sections of the same cell type"); with blocks merged by type it writes 324,080 bytes and keeps `gmsh:physical`, but the group names come back empty (`med:nom`) |
| meshio → Exodus `.exo` (needs netCDF4) | kept; blocks kept | lost | as element blocks without names | lost | 382,983 bytes |

**Node order of quadratic tetrahedra.** Gmsh and VTK number the last two mid-side nodes of a 10-node tetrahedron differently. Through meshio the order was right on every route tried: VTK's cell volumes summed to 19,614.3746 mm³ against the exact 19,607.3009 (VTK sizes quadratic cells by straight-sided subdivision, hence the 0.036 % excess), with no negative cells. The control, with nodes 9 and 10 swapped on purpose, summed to 4,901.6914 mm³. So a summed-volume check catches a wrong order.

**Result fields.** A point field (displacement) and a cell field written to `.vtu` by meshio came back through PyVista exactly (maximum difference 0). An XDMF time series of three steps (600,765 bytes with its `.h5`) came back through meshio; PyVista read it as a MultiBlock of two blocks. meshio 5.3.5's XDMF time-series writer puts the `.h5` file in the current working directory, not beside the `.xdmf`. VTKHDF, VTK's own HDF5 format, was written and read by PyVista with the quadratic cells and the field exact, at 1,855,712 bytes against 174,666 for the zlib-compressed `.vtu` (VTKHDF uncompressed by default).

### CalculiX results

`trial_frd.py` (`output_frd.txt`) ran the plate with a hole in CalculiX 2.21 (9,325 nodes) and converted `job.frd` with ccx2paraview 3.2.0 as a separate process:

- With element stresses in the `.frd` (2,627,549 bytes), ccx2paraview failed: `TypeError: '<' not supported between instances of 'complex' and 'complex'`, from sorting `numpy.linalg.eigvals` of the stress tensor (numpy 2.5.5 in the trial venv).
- With displacements only (1,582,561 bytes), it wrote `job.vtu` (535,812 bytes): 9,325 points, 4,878 cells of VTK type 24 (quadratic tetrahedra only), point array `U`. At the 157 loaded-end nodes the mean x displacement was 2.559435987e-04 mm from the `.vtu` against 2.559436427e-04 printed by CalculiX to `.dat`; the maximum 2.883850000e-04 against 2.883853000e-04. The ASCII `.frd` holds six significant digits, the `.dat` seven.
- `ccx -i job -o exo` ran (exit 0) but wrote no `.exo` file: the Ubuntu build has no Exodus output.

So the `.frd` route works but needs its own reader in Ithax: ccx2paraview is GPL-3.0, unmaintained since 2024-12-19 and broken on stresses with current numpy. The `.frd` ASCII layout is documented in the CalculiX CGX manual ("Result Format"), and reading it is file parsing, not solving.

### OpenFOAM results

OpenFOAM was not installed in this container (the annex B trial installed it elsewhere: `spec-6-trials/openfoam/`). `trial_openfoam_reader.py` (`output_openfoam_reader.txt`) wrote by hand the smallest case with results, two hexahedra and patches `inlet`, `outlet` and `walls` with fields `U` and `p` in time folder `0`, and read it with VTK's `vtkOpenFOAMReader` through `pyvista.OpenFOAMReader`: 2 cells of VTK type 12, the expected `U` and `p` values (check `True`), and the three patches by name with their fields. VTK reads OpenFOAM case folders in-process under BSD-3-Clause, so foamToVTK (GPL-3.0, a separate process) is not needed for viewing.

## Sources

- meshio: PyPI JSON <https://pypi.org/pypi/meshio/5.3.5/json> and `LICENSE.txt` at <https://github.com/nschloe/meshio>, read 2026-12-03.
- ccx2paraview: PyPI JSON and `LICENSE`, `README.md` at <https://github.com/calculix/ccx2paraview>, read 2026-12-03; pygccx `LICENSE` at <https://github.com/calculix/pygccx> (master), read 2026-12-03.
- CalculiX 2.21 as packaged by Ubuntu 24.04 (`calculix-ccx` 2.21-1).
- Gmsh 4.15.2 reference manual, "File formats" (MSH 4.1 and the writers), <https://gmsh.info/doc/texinfo/gmsh.html>.
- VTK file formats, <https://docs.vtk.org/en/latest/design_documents/VTKFileFormats.html> (XML and VTKHDF).
- Annex B trial outputs, `docs/research/spec-6-trials/openfoam/output.txt`.

## Decision

Proposed (owner to confirm with the spec 6 detailed section):

- **Mesh master: Gmsh `.msh` 4.1.** The run folder keeps the mesh Gmsh wrote, with physical groups named after the model's regions. It is the only format tried that keeps names, membership and data together.
- **Engine inputs are written by each adapter from Gmsh's API**, not converted through meshio: the CalculiX adapter writes `C3D10` elements, `*NSET` and `*ELSET` and surfaces itself (as `spec-6-trials/calculix/ccxlib.py` does), since meshio picks wrong element types and loses node sets. meshio is not a dependency.
- **Common result format: VTU**, one file per output time with a `.pvd` index, holding the engine's fields in SI, with each array's unit named in the index (owner decision #314 replaced "model units"), plus an integer cell array `region` and a JSON sidecar mapping region names to those integers (VTU cannot hold names). XDMF with HDF5 is not chosen: meshio failed to write it for a mesh of quadratic triangles and tetrahedra, and PyVista reads it as a MultiBlock. VTKHDF is the candidate to revisit for large transient results (one file, time steps, partitions) once VTK's support is older than one release.
- **Readers per engine.** CalculiX: an Ithax `.frd` reader (ASCII and binary blocks), checked against `.dat` values to six significant digits; ccx2paraview is not used. OpenFOAM: VTK's `vtkOpenFOAMReader` through PyVista, which keeps patch names. Code\_Aster and Elmer: decided in their annexes.
- **Checks in the adapter tests:** summed cell volume against the geometry's volume (catches wrong node order); each named region present with the expected member count after conversion.

Open questions:

- **Blocking (model format and run folder):** the common result format (VTU plus `.pvd` plus region sidecar) is part of spec 1's run folder and of what `collect` returns. Options: A, VTU as above; B, VTKHDF; C, XDMF and HDF5. Recommended default: A.
- **Reversible:** whether to write an Ithax `.frd` reader or fix ccx2paraview upstream; the default is our own reader (GPL-3.0 code would also be compatible as a separate process, but it is unmaintained).

## Tested

Scripts and outputs in `docs/research/spec-6-trials/formats/`; install and run lines in each docstring.

- `trial_formats.py` → `output_formats.txt`: Gmsh mesh with four physical groups, `.msh` 4.1, 4.1 binary, 2.2 and `.inp`; meshio round trips through `.inp`, `.vtu`, `.xdmf`, `.med` and `.exo`; node-order control; fields through `.vtu`, XDMF time series and VTKHDF.
- `trial_frd.py` → `output_frd.txt`: CalculiX `.frd` to `.vtu` with ccx2paraview, displacements checked against `.dat`; `ccx -o exo`.
- `trial_openfoam_reader.py` → `output_openfoam_reader.txt`: a hand-written two-cell OpenFOAM case read by VTK.
- Not tried: foamToVTK; MED from Gmsh's own writer (for Code\_Aster); binary `.frd`; hexahedral and wedge elements; meshio's Exodus with names; a real OpenFOAM result folder.

Rerun on 2026-12-04 after every engine launch moved to `run_supervised` in `docs/research/trial_children.py` (review of #303, fourth finding): `trial_frd.py` gave the same results to every printed digit, and peak memory, where printed, within 2.1 MB. Wall times differ because the machine ran the full check suite at the same time, so the times above are kept from the earlier run.
