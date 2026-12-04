# Spec 6 annex A research: CalculiX as the structural and thermal engine

## Question

Spec 6 names CalculiX as annex A's first engine (structural and thermal, with contact and friction), with its licence "GPL-2 (only vs or-later unverified)". Issue #122 asks for the path STEP → Gmsh → solver → results, with the engine as a separate process (owner decision F4). Which version installs, under which licence and with what linked code; how does an adapter write input, run ccx and read results; does it reproduce the five annex A benchmarks and a Hertz contact; how does it report errors and use resources; how do existing front ends guide setup; and which spec 7 rows does CalculiX really cover?

## Finding

Read and run on 2026-12-03.

**Versions and install.**

| Source | Version | Notes |
| --- | --- | --- |
| Ubuntu 24.04 `calculix-ccx` (apt) | 2.21 (source tarball dated 2023-07-31) | `/usr/bin/ccx`; links shared SPOOLES 2.2, ARPACK, LAPACK, BLAS, libgfortran; Debian's SPOOLES pulls in OpenMPI. `calculix-ccx-doc` is the old 2.11 manual |
| Upstream, <http://www.dhondt.de/> | **2.24** (`ccx_2.24.src.tar.bz2`, last modified 2026-11-22, SHA-256 `99fb4f9b0ec19b100a914c3a097ea1e7f0c22f715b96338acc4a66b63306a2e2`) | Source only, plus manual (HTML, PDF) and test suites `ccx_2.24.structest`, `ccx_2.24.fluidtest` |
| conda-forge `calculix` | 2.24 (`calculix-2.24-pl5321h92dc11e_0.conda`, uploaded 2026-11-22, SHA-256 `e372fd7054edd041a566426947a583d082c36c2598383ed291fc43de65b7df4f`) | Installed with micromamba into 86 MB; links ARPACK, LAPACK, BLAS, libgomp; no SPOOLES shared library, so SPOOLES is compiled in (static and eigenvalue runs work) |
| PyPI | none | No `ccx` or `calculix` wheel (404 for `calculix`, `ccx`, `calculix-ccx`) |

Every trial below ran on both 2.21 (apt) and 2.24 (conda-forge) with the same results to all printed digits. The last printed digit of the buckling factor varied between repeated runs of the same binary (42820.5 and 42820.4 N), so eigenvalue results are not bit-reproducible. The conda-forge build is the one an environment manager can install without root, on Linux and (later) Windows.

**Licence.**

- The source headers settle the open question. In the 2.21 tarball (1,176 files in `src/`), about 1,110 header lines say "published by the Free Software Foundation(version 2)" with no "or later" (938 in Fortran style, 170 in C style, a few variants; `ccx_2.21.c` among them); 12 source files, including `CalculiX.h`, say "either version 2 of the License, or (at your option) any later version"; `gpl-2.0.txt` is in `src/`. 2.24 is the same (962 + 177 "version 2" headers). A program whose main files are GPL-2.0-only is **GPL-2.0-only** as a whole. Debian's copyright file agrees ("License: GPL-2 ... the Free Software Foundation(version 2)"); conda-forge's metadata (`GPL-2.0-or-later`) is wrong.
- Third-party code inside the source: LAPACK routines (`dgesv.f`, BSD-3-Clause per Debian), SLATEC routines (`dgmres.f`: "SLATEC: public domain"), `cubtri.f` "ALGORITHM 584, COLLECTED ALGORITHMS FROM ACM" (ACM's algorithm licence: to check), `umat_johnson_cook.f` "Permission for use with the GPL license granted by Prof. Otto Bernhardi in March 2023", and 34 files without a licence header (sorting and quadrature routines).
- Linked libraries: SPOOLES 2.2 (public domain, Debian copyright), ARPACK-ng (BSD-3-Clause), LAPACK and BLAS (BSD-3-Clause), libgfortran and libgomp (GPL-3.0 with the GCC runtime exception). No PaStiX or PARDISO in either build.
- Under F4, a GPL-2.0-only engine is fine as a separate process exchanging files. If Ithax's Linux package (spec 3) ships the ccx binary, it redistributes GPL-2.0 code and must offer its source; the ACM algorithm 584 terms are for the lawyer review.

**Driving ccx from Python.**

- **Run.** `ccx -i job` in the run folder (`cwd`), as a subprocess. Every output file stays in the run folder: `job.dat`, `job.frd`, `job.sta`, `job.cvg`, `job.12d`, `spooles.out` (listed in each trial's output). Threads: `OMP_NUM_THREADS` and `CCX_NPROC_EQUATION_SOLVER`.
- **Input deck** written by the adapter: `*NODE`, `*ELEMENT` (at most 16 entries per line), `*NSET`/`*ELSET` from Gmsh physical groups, `*SURFACE, TYPE=ELEMENT` with face numbers from the face tables in the `*DLOAD` section (hexahedra 1-2-3-4, 5-8-7-6, ...; tetrahedra 1-2-3, 1-4-2, 2-4-3, 3-4-1; plane elements edge 1-2 ...). Gmsh's corner order is CalculiX's, but mid-side nodes of quadratic elements differ; the trial helper matches them to edges by position and checks orientation by signed volume (`ccxlib.py`). Set names are case-insensitive (ccx upper-cases them).
- **Loads on named regions.** A force on a face region: `*COUPLING, REF NODE, SURFACE` + `*DISTRIBUTING` and `*CLOAD` on the reference node ("distributed among the nodes belonging to the element surface ... weights calculated from the area", `*DISTRIBUTING`); the same route gives moments (degrees of freedom 4–6). Pressure: `*DLOAD elem, Pn, value` per face (negative for tension). There is no label for a tangential surface traction in `*DLOAD`; the distributing coupling gives a uniform traction. Hydrostatic pressure needs `PxNU` and a user subroutine `dload.f`, which means compiling ccx.
- **Results.** `.dat` holds tables requested with `*NODE PRINT` / `*EL PRINT` (one table per increment in a nonlinear step; the last one is the end of the step) and eigenvalue and buckling-factor tables. `.frd` (ASCII, fixed width: ` -1` + 10-character node + 12-character values) holds nodal fields (`DISP`, `STRESS`, `NDTEMP`, `CONTACT`); for 2D elements the results are mapped back to the 2D nodes. `ccx2paraview` (PyPI 3.2.0, GPL-3.0) converts `.frd` to VTK; a small reader of our own (as in the trial) avoids the dependency.
- **Errors.** Exit code 201 with `*ERROR ...` lines on stdout for input errors; exit code 0 for two dangerous cases:

  | Case | Exit | What ccx says |
  | --- | --- | --- |
  | Section refers to a missing material | 201 | `*ERROR reading *SOLID SECTION: nonexistent material` |
  | Boundary on an undefined node set | 201 | `*ERROR reading *BOUNDARY: node set CLAMPED_ENDS` |
  | Element with reversed node order | 201 | `*ERROR in e_c3d: nonpositive jacobian` |
  | Input file missing | 201 | `*ERROR in readinput: cannot open file job.inp` |
  | Mortar contact on 2D (expanded) elements | 201 | `*ERROR in catsmpcslavno: slave node ... is connected als dependent node in a MPC` |
  | Misspelt keyword (`*STEPP`) | **0** | nothing; the card is ignored |
  | No supports (singular stiffness) | **0** | nothing; displacements of 1.702e+11 mm |

  So the adapter's `validate` must check what ccx does not: every body constrained against rigid-body motion, and `collect` must reject non-finite or absurd results. The adapter writes every keyword itself, so misspelling is a test matter.

**Interface study.**

- **PrePoMax** (University of Maribor; manuals 1.x to 2.4.0): three tabs, Geometry → FE Model → Results. Mesh first; then Materials (elastic, density, plastic ...), Sections (solid section = material on a part), Steps (static, frequency, buckle, steady-state dynamics ...), and inside each step Boundary conditions and Loads on node sets and surfaces, which the manual asks to define first. This is the Abaqus/ccx order: material → section → step → load and BC.
- **FreeCAD FEM workbench**: an Analysis container holding a solver object (CalculiX), materials, constraints (fixed, force, pressure, displacement, contact, temperature, heat flux ...) attached to CAD faces, and a mesh made last (Gmsh by default) "due to association to a geometry". FreeCAD writes the `.inp`, starts ccx and reads the `.frd`.
- **CalculiX GraphiX (cgx)**: the author's pre- and post-processor; sets are built interactively and written as `*NSET`/`*ELSET` files that the deck includes. Not tried.
- **What maps to Ithax.** Ithax's named regions are the sets and surfaces all three build by hand; a physics option bound to a region is a section (material + element type on an element set); loads and constraints on regions become step cards. Ithax does not need to impose the material → section → step order on the user, because the model file holds regions, materials and physics declaratively and the adapter writes the cards in ccx's order. FreeCAD's lesson applies: regions are attached to geometry, the mesh is derived last.

**Spec 7 rows assigned to CalculiX.**

Manual sections are from the ccx 2.21 HTML manual (dhondt.de, read 2026-12-03); 2.24 adds `*DAMAGE INITIATION`.

| Spec 7 row | ccx means | Status |
| --- | --- | --- |
| Gravity, inertia, centrifugal force | `*DLOAD` labels `GRAV`, `CENTRIF`, `NEWTON` ("Gravity distributed loading", "Centrifugal distributed loading"); inertia in `*DYNAMIC` | Confirmed by docs |
| Point force, moment, pressure | `*CLOAD`; `*COUPLING` + `*DISTRIBUTING` (moments: dof 4–6); `*DLOAD Pn` | Force on a region and pressure **confirmed by test** (cantilever, plate); moment by docs |
| Hydrostatic pressure, surface traction | `PxNU` + user `dload.f` only; no tangential traction label | **Partial**: hydrostatic needs a compiled user routine (or per-face constant pressures written by the adapter); uniform traction only through a distributing coupling |
| Bolt pre-tension | `*PRE-TENSION SECTION` (SURFACE or ELEMENT, NODE) | Confirmed by docs |
| Springs and dampers | `*SPRING` (linear or NONLINEAR; SPRINGA, SPRING1, SPRING2), `*DASHPOT` | Confirmed by docs |
| Thermal expansion | `*EXPANSION`, `*INITIAL CONDITIONS, TYPE=TEMPERATURE`, `*TEMPERATURE` | **Confirmed by test** |
| Trusses, beams and frames | B31, B31R, B32, B32R, T3D2, T3D3, `*BEAM SECTION`; expanded internally to 3D bricks ("Expansion of the one-dimensional and two-dimensional elements"), section forces by integrating stresses | Confirmed by docs; results come on an expanded mesh |
| Natural frequencies | `*FREQUENCY` | **Confirmed by test** |
| Buckling load | `*BUCKLE` ("A buckling step always removes all previous loads") | **Confirmed by test** |
| Response at a set frequency | `*STEADY STATE DYNAMICS` after `*FREQUENCY, STORAGE=YES` (modal), `*MODAL DAMPING`, `*DAMPING` | Confirmed by docs (modal superposition only) |
| Response to a time-varying load | `*DYNAMIC` (direct, implicit or explicit), `*MODAL DYNAMIC` | Confirmed by docs |
| Contact between bodies | `*CONTACT PAIR, TYPE=` NODE TO SURFACE, SURFACE TO SURFACE (penalty), MORTAR, LINMORTAR, PGLINMORTAR, MASSLESS; one type per deck | Face-to-face penalty **confirmed by test** (Hertz); mortar fails on 2D plane-strain elements; 3D mortar not tried |
| Sliding friction (Coulomb) | `*FRICTION` (μ, stick slope) | Confirmed by docs |
| Friction at high pressure (Tresca, shear factor) | none; `*FRICTION` is Coulomb only | **Not supported** |
| Heat from friction | `*GAP HEAT GENERATION` (face-to-face penalty contact, coupled or uncoupled temperature-displacement steps; user `fricheat.f`) | Confirmed by docs: spec 7's "To confirm" can name CalculiX |
| Heat from plastic work (Taylor–Quinney) | not in the manual (no hit for "inelastic heat" or "Quinney") | **Not supported** natively |
| Elastic, isotropic or directional | `*ELASTIC, TYPE=ISO, ORTHO, ENGINEERING CONSTANTS, ANISO`; `*ORIENTATION` | Isotropic **confirmed by test**; directional by docs |
| Von Mises plasticity with hardening | `*PLASTIC, HARDENING=ISOTROPIC, KINEMATIC, COMBINED, USER, JOHNSON COOK`; `*CYCLIC HARDENING` | Confirmed by docs |
| Johnson-Cook flow stress | `*PLASTIC, HARDENING=JOHNSON COOK` ("Plasticity with Johnson-Cook hardening", `umat_johnson_cook.f`) | Confirmed by docs: implicit, so for slow forming (annex D), not impact; Hensel-Spittel only as `HARDENING=USER` |
| Norton creep | `*CREEP, LAW=NORTON` (or USER) with a `*VISCO` step | Confirmed by docs |
| Hyperelastic | `*HYPERELASTIC`: Arruda-Boyce, Mooney-Rivlin, Neo-Hooke, Ogden, polynomial, reduced polynomial, Yeoh; `*HYPERFOAM` | Confirmed by docs |
| Viscoelastic | no viscoelastic model in the 2.21 manual (no hit for "viscoelastic" or "Prony"); only `*USER MATERIAL` (a compiled umat) or the MFront interface (`Makefile_MFront` in the source) | **Not supported** without a custom build; spec 7's "CalculiX (partial)" should move to code_aster (`VISC_MAXWELL`, `ELAS_HYPER_VISC`) |
| Layered shells | `*SHELL SECTION, COMPOSITE` (S8R and S6 only), `*ORIENTATION` | Confirmed by docs |
| Conduction | `*HEAT TRANSFER`, `*CONDUCTIVITY` | **Confirmed by test** (fin) |
| Convection, radiation, heat flux | `*FILM`, `*RADIATE`, `*DFLUX`, `*CFLUX` | Convection **confirmed by test**; others by docs |
| Radiation between surfaces | `*RADIATE` labels `RxCR` (cavity radiation, view factors computed; `*VIEWFACTOR`; example "Thermal calculation of a furnace") | Confirmed by docs: "(to confirm)" can be dropped |

**Resources (feeding the estimator research).**

Single thread, peak resident memory from `/usr/bin/time -v`, ccx 2.21, final run. The machine was shared with other research trials (load average 15.58 at the end of the final run), so times are upper bounds.

| Case | Elements | Nodes | Wall | Peak RSS |
| --- | --- | --- | --- | --- |
| Cantilever C3D20R | 80 | 621 | 0.14 s | 16.1 MiB |
| Cantilever C3D20R | 640 | 3,665 | 1.11 s | 70.7 MiB |
| Cantilever C3D10 | 433 | 998 | 0.16 s | 17.6 MiB |
| Cantilever C3D10 | 3,582 | 6,598 | 1.11 s | 78.1 MiB |
| Cantilever C3D10 | 14,660 | 24,133 | 8.27 s | 370.0 MiB |
| Plate CPS8 (expanded to 3D inside ccx) | 1,543 | 4,818 | 1.02 s | 103.7 MiB |
| Frequency, 6 modes, C3D20R | 1,280 | 7,265 | 3.11 s | 143.5 MiB |
| Buckling, 4 modes, C3D20R | 1,280 | 7,265 | 4.66 s | 147.8 MiB |
| Hertz contact, CPE8, 10 increments requested | 3,305 | 10,209 | 55.04 s | 226.8 MiB |

Memory grows roughly linearly with nodes here (about 15.7 KiB per node for C3D10 at 24,133 nodes). 2D elements cost about three times their node count, because ccx expands them into 3D bricks. With 2 and 4 threads the 24,133-node case took 9.56 s and 14.81 s and 588.7 and 605.5 MiB, slower than one thread on this loaded machine; thread scaling must be measured on an idle machine before the estimator uses it. The manual states SPOOLES's limit: "With 32GB of RAM you can solve up to 1,000,000 equations", no out-of-core.

## Sources

- CalculiX source: <http://www.dhondt.de/ccx_2.21.src.tar.bz2> (SHA-256 `52a20ef7216c6e2de75eae460539915640e3140ec4a2f631a9301e01eda605ad`) and `ccx_2.24.src.tar.bz2`, headers of `ccx_2.21.c`, `ccx_2.24.c`, `CalculiX.h`, `cubtri.f`, `dgmres.f`, `umat_johnson_cook.f`, `pcgsolver.c`, `src/gpl-2.0.txt`, read 2026-12-03.
- CalculiX CrunchiX User's Manual 2.21 and 2.24, HTML, <http://www.dhondt.de/ccx_2.21.htm.tar.bz2>, `ccx_2.24.htm.tar.bz2`, read 2026-12-03: sections `*COUPLING`, `*DISTRIBUTING`, `*DLOAD`, "Facial distributed loading", `*BUCKLE`, `*FREQUENCY`, `*CONTACT PAIR`, `*SURFACE BEHAVIOR`, `*FRICTION`, `*CONTACT FILE`, `*GAP HEAT GENERATION`, `*VISCO`, `*CREEP`, `*PLASTIC`, "Plasticity with Johnson-Cook hardening", `*HYPERELASTIC`, `*ELASTIC`, `*SPRING`, `*PRE-TENSION SECTION`, `*SHELL SECTION`, `*RADIATE`, `*STEADY STATE DYNAMICS`, `*MODAL DYNAMIC`, `*DYNAMIC`, `*DSLOAD`, "Element Types".
- Debian packages (Ubuntu 24.04): `/usr/share/doc/calculix-ccx/copyright`, `libspooles2.2t64` and `libarpack2t64` copyright files; `ldd` and `readelf -d /usr/bin/ccx`.
- conda-forge API, <https://api.anaconda.org/package/conda-forge/calculix>, read 2026-12-03.
- PyPI JSON for `ccx2paraview` and `pycalculix`, read 2026-12-03.
- PrePoMax manuals, <https://prepomax.fs.um.si/wp-content/uploads/2024/10/PrePoMax-v2.2.0-manual.pdf>, <https://prepomax.fs.um.si/wp-content/uploads/2025/10/PrePoMax-v2.4.0-manual.pdf> (search summaries, 2026-12-03); FreeCAD wiki, <https://wiki.freecad.org/FEM_Workbench>, <https://wiki.freecad.org/FEM_CalculiX> (search summaries, 2026-12-03).
- Known answers: Cowper, "The shear coefficient in Timoshenko's beam theory", J. Appl. Mech. 33(2), 1966, doi:10.1115/1.3625046; Pilkey and Pilkey, Peterson's Stress Concentration Factors, 3rd ed., Wiley 2008, chart 4.1 (Heywood's formula); Timoshenko and Gere, Theory of Elastic Stability, 2nd ed., 1961, sections 2.1 and 2.16; Timoshenko, Young and Weaver, Vibration Problems in Engineering, 4th ed., 1974, section 5.12; Blevins, Formulas for Natural Frequency and Mode Shape, 1979, table 8-1; Incropera, DeWitt, Bergman and Lavine, Fundamentals of Heat and Mass Transfer, 6th ed., 2007, table 3.4; Johnson, Contact Mechanics, Cambridge 1985, section 4.2.

## Decision

Proposed (owner to confirm with the annex A spec):

- **Licence settled: CalculiX is GPL-2.0-only.** `Capabilities.licence` `GPL-2.0-only`, `invocation` `process`, `distribution` empty. Spec 6's licence column changes to "CalculiX GPL-2.0-only (source headers read 2026-12-03)".
- **Engine: ccx 2.24 from conda-forge**, pinned by build and SHA-256 as above, installed by the environment manager; the Ubuntu 2.21 package is acceptable for development.
- **Adapter shape**: Gmsh physical groups → `*NSET`/`*ELSET`/`*SURFACE`; quadratic elements by default (C3D10 for imported parts, C3D20R for parametric blocks, CPS8/CPE8/CAX8 in 2D); forces and moments on regions through distributing couplings; `ccx -i job` in the run folder; results from `.dat` tables and `.frd` fields.
- **Validation before a run**: every connected body constrained against rigid-body motion; every region referenced exists and is non-empty. After a run: exit code 0, no `*ERROR` line, finite results below a sanity bound.
- **Benchmark tolerances** (from the trials, the finer mesh): cantilever within 1 % of Timoshenko; Kt within 1 % of Heywood; first frequency and Euler load within 1 % of the shear-corrected values (within 1.1 % of Euler–Bernoulli); thermal stress within 0.01 %; fin tip temperature within 0.1 %; Hertz peak pressure within 3 % and half-width within one element.
- **Spec 7 corrections**: viscoelastic → code_aster (CalculiX has none); heat from friction → CalculiX (`*GAP HEAT GENERATION`); cavity radiation confirmed; Tresca friction not CalculiX; Johnson-Cook also available in CalculiX (implicit); hydrostatic pressure and tangential traction partial.

Open questions:

- **Blocking (licence acceptance):** shipping the ccx binary inside Ithax's Linux package (spec 3) instead of installing it at first use. Options: (a) the environment manager installs conda-forge `calculix` on first use, Ithax ships no ccx code (recommended default; keeps F4's "never copied or linked"); (b) bundle the binary with its source offer and licence texts. Default (a) from the annex A spec date.
- **Reversible:** whether hydrostatic pressure is written as per-face constant pressures (approximation) or left out until a compiled `dload.f` is accepted.
- **Reversible:** whether `cubtri.f` (ACM Algorithm 584) needs a note on the licences page; for the lawyer review deferred by F4.
- **Reversible:** thread count. Measure 1, 2 and 4 threads on an idle machine before the estimator uses parallel time.

## Tested

`docs/research/spec-6-trials/calculix/`: `ccxlib.py` (shared helpers), six `trial_*.py` scripts, output in `output_<case>.txt` (ccx 2.21, apt) and `output_<case>_ccx224.txt` (ccx 2.24, conda-forge). Gmsh 4.15.2 wheel, Python 3.13. Units mm, N, MPa; steel E = 210000 MPa, ν = 0.3.

| Trial | Model | Known answer | CalculiX (finest mesh) | Error |
| --- | --- | --- | --- | --- |
| (a) Cantilever, 100 × 10 × 10, 100 N; geometry written to STEP and re-imported | C3D20R 640 el.; C3D10 3,582 el. | Euler–Bernoulli 0.190476 mm, Timoshenko 0.191933 mm | 0.190467 mm; 0.190432 mm | −0.76 %, −0.78 % vs Timoshenko |
| (b) Plate with hole, d/W = 0.2, quarter model, plane stress | CPS8, 1,543 el. | Kt_gross 3.1488 (Heywood) | 3.1610 (3.1681 at the coarsest) | +0.39 % |
| (c) Simply supported beam, 200 × 10 × 10 | C3D20R 1,280 el. | f1 586.333 Hz (EB), 583.885 Hz with shear | 583.659 and 583.838 Hz (two planes) | −0.46 % vs EB, −0.04 % vs corrected |
| (d) Pinned column, same beam | C3D20R 1,280 el. | P_cr 43179.5 N (Euler), 42909.5 N with shear | 42820.4 N | −0.83 % vs Euler, −0.21 % vs corrected |
| (e1) Heated bar, ends held axially, ΔT = 100 K, α = 12e-6 | C3D20R 640 el. | −252.000 MPa | −251.990 MPa everywhere, other stresses ≤ 3.37e-10 MPa | −0.004 % |
| (e2) Fin, h = 25 W/(m² K), k = 50 W/(m K), mL = 1.4142 | DC3D20 640 el. | tip 45.9098 K | 45.9213 K (45.9092 K coarse) | +0.025 % |
| (f) Hertz, R = 10 mm cylinder on a block, plane strain, prescribed approach 0.01 mm | CPE8, face-to-face penalty 1e7 N/mm³ | at F' = 384.42 N/mm: b = 0.2060 mm, p0 = 1188.2 MPa | peak 1168.5 MPa (`CPRESS` 1170.9); pressure ends between x = 0.2108 mm and the next node | −1.66 % (peak) |

- The cantilever was meshed at 5 and 2.5 mm with both element types; the coarse results were within 1 % of Timoshenko too (−0.94 %, −0.91 %). Euler–Bernoulli is matched more closely than Timoshenko because the fully clamped end face is stiffer than a beam-theory clamp.
- The beam supports are node lines at mid-height, picked by coordinates (a box has no edge there); u_x held at one node. A first attempt held u_x along the whole line and clamped bending about the other axis (mode 2 at 837 Hz); recorded because a region-based adapter must make the same choice explicitly.
- The bar's −251.990 MPa against −252.000 MPa (4e-5 relative) was not explained; it is the same in 2.21 and 2.24.
- Hertz: the line load comes from the summed reaction at the end of the step (doubled for symmetry); the peak pressure stays 1.5 % to 1.7 % low at both meshes (penalty contact and a finite block). Mortar contact refused the plane-strain model (table above). The pressure exceeds steel's yield stress: the test is elastic only.
- Not tried: beams and shells, pre-tension, friction, plasticity, creep, dynamics, cavity radiation, 3D contact, `*RESTART`, and runs above about 25,000 nodes.

Rerun on 2026-12-04 after every engine launch moved to `run_supervised` in `docs/research/trial_children.py` (review of #303, fourth finding): the six CalculiX 2.21 trials gave the same results to every printed digit, and peak memory, where printed, within 2.1 MB. Wall times differ because the machine ran the full check suite at the same time, so the times above are kept from the earlier run.

The CalculiX 2.24 runs were not rerun after the launch change of 2026-12-04 (review of #303, fourth finding): the engine is no longer installed in this session's container, and the change touches only how the process is started.
