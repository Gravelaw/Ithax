# Spec 6 and 7 research: code bundled inside engines, wheels and packages

## Question

Spec 5's research found code bundled inside two wheels that their own licence files did not declare: PySCIPOpt bundled EPL-2.0 Ipopt, and JuPedSim compiled in GPL CGAL (`spec-5-transitive-licences.md`). The spec 6 and 7 research looked for the same kind of problem in every engine it installed. What did it find, and what does each finding mean for spec 1's engine licence rule?

## Finding

This note gathers the bundled-code findings of the other spec 6 and 7 notes, read on 2026-12-03. Each row cites the note that read the files. None of this is legal advice. Rows marked "lawyer" go to the legal review that spec 1 requires before the first public release (F4).

### Engines run as separate processes

These need no compatibility record under spec 1's rule, because Ithax never imports or links them. The findings still matter for two things: what the environment manager installs, and what a package that ships an engine must carry.

| Engine, version | Licence of its own code (as read) | Bundled or linked code found | Consequence | Note |
| --- | --- | --- | --- | --- |
| CalculiX ccx 2.21 (Ubuntu) and 2.24 (conda-forge) | GPL-2.0-only: about 1,110 source headers say "version 2", and 12 say "or later". Debian's copyright file agrees. conda-forge's metadata says or-later, which is wrong | SPOOLES (public domain), ARPACK, LAPACK, BLAS (BSD), the GCC runtimes; `cubtri.f` is ACM Algorithm 584; `umat_johnson_cook.f` carries its own permission line | Process only. Lawyer: the ACM algorithm terms | `spec-6-annex-a-calculix.md` |
| code_aster 18.1.17 (conda-forge) | GPL-3.0-or-later (source headers). conda's metadata says GPL-3.0-only, which is wrong | **The MPI build links ParMETIS 4.0.3**, whose licence allows only non-profit and evaluation use and forbids redistribution. The sequential `nompi` build links METIS only | Sequential build only (owner question) | `spec-6-annex-a-code-aster.md` |
| SU2 8.5.0 (conda-forge) | LGPL-2.1-or-later (`LICENSE.md`, headers). The conda recipe says GPL-2.0-or-later, which is wrong | **The MPI build compiles in ParMETIS** | No install route: the council found every conda-forge SU2 8.x build compiles ParMETIS in (`spec-6-7-council/licences.md`, F1), so SU2 waits for a ParMETIS-free build (#308) | `spec-6-annex-b-openfoam.md` |
| OpenFOAM 14 (Foundation) and v2512 (ESI) | GPL-3.0-or-later (`COPYING`, Debian copyright) | Scotch libraries | Process only | `spec-6-annex-b-openfoam.md` |
| preCICE 3.5.0 | LGPL-3 (upstream does not say "or later") | — | Process only. Its CalculiX adapter is a patched GPL-3.0 ccx build | `spec-6-coupling-precice.md` |
| LAMMPS 20240207 (apt), wheel 2025.7.22.4.0 | GPL-2.0-only (README: "version 2") | The wheel needs the mpich wheel | Process only | `spec-6-annex-f-particles.md` |
| Yade (daily 20261105) | GPL-2.0-or-later (headers) | Links CGAL. **It opens TCP port 9000 and an XML-RPC port 21000 at start-up**, with no flag found to stop that | Process only, and only if the open ports are acceptable (owner question on annex F) | `spec-6-annex-f-particles.md` |
| Elmer 26.2 (built from tag release-26.2.1) | Library and the EM, Helmholtz and acoustics modules: LGPL-2.1-or-later. Nine modules, CircuitsAndDynamics among them: GPL-2.0-or-later. Elmer's own licence policy file is out of date on this | — | Process only. Which licence the adapter reports depends on the modules it runs | `spec-6-annex-g-electromagnetics.md` |
| DWSIM 9.0.5 | GPL-3.0-or-later | **Ipopt (EPL), the ChemSep database (Artistic-2.0), ThermoC libraries with no stated licence, and the ProFeatures and Simulate365 DLLs** | Ithax does not download it until a lawyer reads these (owner question) | `spec-6-annex-h-flowsheets.md` |
| DAMASK 3.1.0 | **AGPL-3.0-or-later** (sdist `LICENSE`). Spec 6 0.2 said AGPL-3.0 | PETSc, MPI, HDF5, FFTW at build | Process only | `spec-6-annex-e-materials.md` |
| OpenCourant (OpenRadioss fork) | See `spec-6-annex-c-explicit.md` | See that note | Process only | `spec-6-annex-c-explicit.md` |
| ROSS 3.2.0 | Apache-2.0 | On import, a dependency tries to load `librefprop.so` from the current folder | Process only, started in a clean folder | `spec-7-machine-elements.md` |
| PyRolL 3.1.18 | BSD-3-Clause | shapely bundles GEOS (LGPL-2.1). Plugins hook in globally when imported | Process only: results depend on which plugins are installed | `spec-7-machine-elements.md` |
| FreeFEM 4.13 (apt) | The binary says LGPL-3.0-or-later; Debian's copyright file says LGPL-2.1 | — | Research use only (owner question on rule 7) | `spec-7-unresearched-domains.md` |

### Libraries proposed for import

Spec 1's rule allows these only once `docs/DECISIONS.md` (from M17, a record under `docs/decisions/`) records each licence as compatible with AGPL-3.0 for a combined work.

| Library, version | Licence (as read) | Bundled code found | Proposed | Note |
| --- | --- | --- | --- | --- |
| Gmsh 4.15.2 wheel | GPL-2.0-or-later with a linking exception | One 92.6 MB library holds OCCT 7.8.1, FLTK 1.3.11, PETSc 3.14.4, MED 4.1.0, Netgen, Mmg, METIS, HXT and **Blossom**, whose terms say "only for use within the Gmsh system". The wheel carries no third-party licence texts. `import gmsh` needs the system OpenGL and X11 libraries even without a display | Import in a meshing worker process. Blossom and the missing texts go to the lawyer (owner question) | `spec-6-gmsh.md` |
| pycalphad 0.12.0 | MIT | symengine 0.15.0 bundles GMP, MPFR, MPC and FLINT (LGPL-3.0-or-later, dynamically linked) and zstd; LLVM is compiled into its 44 MB wrapper. pytest is a runtime dependency | Import in a worker process; LGPL-3.0-or-later added to the package's compatible terms when it is bundled | `spec-6-annex-e-materials.md` |
| kawin 0.5.0 | MIT | Needs pycalphad | Import in a worker; it is an engine (it integrates a size distribution) | `spec-7-microstructure.md` |
| vtk 9.7.2 wheel | BSD-3-Clause (its only licence file) | 36 third-party libraries. VTK's source declares all of them permissive; gl2ps and xdmf2 add mild conditions. No GPL or LGPL | Import (off-screen images in a child process) | `spec-6-viewer.md` |
| pyvista | MIT | — | Import | `spec-6-viewer.md` |
| meshio 5.3.5 | MIT | — | Not proposed: the defects in `spec-6-mesh-result-formats.md` | `spec-6-mesh-result-formats.md` |
| cadquery-ocp-novtk 8.0.1.1.0 | Declares Apache-2.0 but **holds no licence file** | 51 OCCT libraries (LGPL-2.1 with exception) and 25 AlmaLinux 8 libraries, among them FreeImage 3.17, LibRaw, libtiff, OpenEXR and JasPer | Not proposed until a template needs more than Gmsh's OCC kernel | `spec-6-geometry.md` |
| cadquery-ocp 7.9.3 | As above | Also **libjbig (GPL-2.0-or-later)**; pins `vtk==9.6.2` | Not proposed | `spec-6-geometry.md` |
| Cantera 3.2.0 | BSD-3-Clause | SUNDIALS compiled in | Import, if annex H adopts it | `spec-6-annex-h-flowsheets.md` |
| pyroomacoustics 0.10.1 | MIT | — | Import, if acoustics calculators adopt it | `spec-7-unresearched-domains.md` |

### Front-end libraries

| Package | Licence | Note |
| --- | --- | --- |
| vtk.js 38.1.1 | BSD-3-Clause; about 343 KB gzipped; bundling needs the `events` and `url` packages | `spec-6-viewer.md` |
| three.js 0.187.0 | MIT | `spec-6-viewer.md` |

### Packaging metadata is often wrong

In five cases the packaging metadata disagreed with the engine's own licence files:
- conda-forge CalculiX (or-later, should be only);
- conda-forge code_aster (only, should be or-later);
- conda-forge SU2 (GPL, should be LGPL);
- cadquery-ocp-novtk (declared with no file);
- FreeFEM (Debian copyright against the binary's own banner).

Metadata alone is therefore never the source of a licence record: every record names the file read.

## Sources

The notes named in the tables, and the files each one lists under its own Sources. The spec 5 precedent: `docs/research/spec-5-transitive-licences.md`, `docs/research/spec-5-council/licences.md`.

## Decision

Proposed (owner to confirm through the owner questions of spec 6 version 0.3):

- **Every engine in spec 6's annexes runs as a separate process**, whatever its licence, unless a later record says otherwise. The libraries imported are Gmsh (in a meshing worker), pycalphad and kawin (in a worker), VTK and PyVista.
- **No build that links ParMETIS** is installed: code_aster `nompi`; SU2 waits for a build without it (#308).
- **A licence record names the file read**, never only the package metadata, and states "-only" or "-or-later" from that file.
- **The licences page and any package add third-party licence texts the wheels omit:** Gmsh's contrib code, the OCCT notice, and VTK's third-party notices.
- **To the lawyer:** Blossom's terms, ACM Algorithm 584 in CalculiX, DWSIM's bundled parts, Elmer's mixed LGPL and GPL modules, and the CeCILL-C reading carried over from spec 5.

Open questions:

- **Blocking (licence acceptance):** the libraries above, imported in-process; filed with spec 6 version 0.3's owner questions.
- **Reversible:** when a later version of an engine is pinned, its bundled code is read again before the pin changes.

## Tested

No engine was run for this note. It collects what the other notes read from installed files, source archives, wheels (`unzip -l`, dist-info `RECORD`), `readelf -d` and `ldd`. Each SHA-256 and command is in the note that made the reading.
