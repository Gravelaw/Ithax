# Spec 6: Physics Platform

> Version 0.3 · detailed from the spec 6 and 7 research session and its council (#121) · working copy in the repository (source of truth) · changes are listed under "Changes in this version".

Phase 3 builds the shared services every physics solver needs once, then adds solver families one annex at a time. The shared services are the larger half of the work.

> **Warning: partly specified.** Version 0.3 is detailed from the research notes `docs/research/spec-6-*.md`, their trial runs (`docs/research/spec-6-trials/`) and the council's review (`docs/research/spec-6-7-council.md`). Each section says its state:
> - **Specified:** ready to build once its milestone starts.
> - **Proposed:** detailed, with the defaults the research supports, but waiting on an owner decision ("Owner decisions" below). Do not build it until that decision is recorded.
> - **Open:** not yet detailed, because an engine has not run or a source has not been read.
>
> Engines named here were installed and run on a case with a known answer unless the annex table says otherwise. Every engine is wrapped, never written (guide rule 7). Open material data is scarce and limits annexes D and E (spec 7). See "Known gaps" in the Build guide.

## Scope

- **In:** geometry, named regions, meshing, material data, the results service and 3D viewer, resource estimation, solver coupling, the field-solver adapter contract, and the annex structure.
- **Out:** the list of physical effects and which engine provides each (spec 7). Fields inside Ithax's own code: no Ithax code integrates a field, solves a linear system or transfers a field between meshes (guide rule 7; "Annex D" below).

## Shared services

| Service | Does | Basis (version tried) | Licence (as read) | Invocation | State |
| --- | --- | --- | --- | --- | --- |
| Geometry | Builds parametric shapes; imports STEP; 2D sketches for plane and axisymmetric models | Gmsh's OpenCASCADE kernel, `gmsh.model.occ` (Gmsh 4.15.2, OCCT 7.8.1); build123d 0.13 only if a template needs lofts, sweeps or shells | Gmsh GPL-2.0-or-later with a linking exception | Meshing worker process (Q2) | Proposed |
| Named regions | The user names faces, edges and volumes: "inlet", "clamped end", "die surface". Names carry through to every solver | Product code: geometric rules re-evaluated after every rebuild | — | — | Proposed (Q8) |
| Meshing | Mesh from geometry and a size preset; quality check; remesh keeping names | Gmsh 4.15.2 Python API | As geometry | Meshing worker process (Q2) | Proposed |
| Material data | A library of materials with the properties each physics option needs, each value with its source and licence; import of user data | Product code; open data (spec 7 "Material data") | Per record | — | Proposed (Q7) |
| Results | Converts each engine's output to one result format; extracts scalars, profiles, probes and spectra | VTK 9.7 through PyVista 0.49 | BSD-3-Clause, MIT | In-process (rendering of images in a child process) | Proposed (Q9) |
| Viewer | Fields on the 3D model, slices, probes, animation; profiles and spectra as plots | vtk.js 38 in the interface | BSD-3-Clause | Interface | Proposed (Q9) |
| Resource estimator | Predicts peak memory and time from the mesh before a run starts | Product code, a power law per engine and solver option, calibrated in CI | — | — | Proposed |
| Coupling | Runs two solvers together across a shared surface | preCICE 3.5 | LGPL-3.0 (upstream does not say "only" or "or later") | Each solver its own process | Open (Q1) |

Sources: `spec-6-geometry.md`, `spec-6-gmsh.md`, `spec-6-mesh-result-formats.md`, `spec-6-viewer.md`, `spec-6-estimation.md`, `spec-6-coupling-precice.md`, `spec-6-transitive-licences.md`.

## Geometry and named regions (Proposed, Q8)

- **Kernel.** Parametric shapes (box, cylinder, sphere, cone, torus, extrusion and revolution of a 2D sketch, booleans, chamfers and fillets) and STEP import go through `gmsh.model.occ`. Gmsh is needed for meshing, so this adds no package and no second OpenCASCADE. In the trial, a plate with a hole and a chamfered roll matched their closed-form volumes at two parameter sets each, and NIST's FTC-11 STEP part (free to use) imported as one solid of six faces, 5129.386 mm³, in Gmsh and in build123d alike (`spec-6-geometry.md`).
- **A region is a rule, never a face number.** OCCT renumbers faces when a parameter changes, and STEP files did not carry face names through either build123d or OCP's XCAF in the trial. A region is stored as one of:

  | Rule | Fields | Matches a face when |
  | --- | --- | --- |
  | `plane` | `normal` (three numbers), `point` (three lengths), `tolerance` (a length) | it is planar, its normal is parallel to `normal`, and it lies in the plane within `tolerance` |
  | `cylinder` | `axis` (point and direction), `radius`, `tolerance` | it is cylindrical about that axis with that radius |
  | `box` | `min`, `max` (three lengths each) | its bounding box lies inside the box |
  | `pick` | a fingerprint of a face picked in the viewer: surface type, area, centroid, bounding box, `tolerance` | one face of the imported part has that fingerprint |

  A region also names its dimension (`volume`, `face`, `edge`, `point`). The rule is re-evaluated after every geometry rebuild. No match, a match of the wrong dimension, or several matches where one is required, is an issue with a code (E450 to E452 below), never a guess. In the trial the names survived a STEP round trip and a change of the hole diameter.
- **Names.** Region names follow spec 1's identifier rules. Each becomes a Gmsh physical group of that name, then an engine set of that name (`*NSET`/`*ELSET`/`*SURFACE` in CalculiX, `GROUP_MA` in Code\_Aster's MED file, a patch in OpenFOAM, a body or boundary name in Elmer), so a user sees the same name in every engine's own files.

## Meshing (Proposed, Q2)

- **Engine.** Gmsh 4.15.2 from PyPI, imported in a meshing worker process. The trial found one 92.6 MB library holding OCCT 7.8.1, FLTK, PETSc, MED, Netgen, Mmg and Blossom; `import gmsh` needs the system OpenGL and X11 libraries even without a display, which the Linux package must depend on (`spec-6-gmsh.md`).
- **Master mesh.** Gmsh's `.msh` 4.1, kept in the run folder, with one physical group per named region. Each adapter writes its engine's input from Gmsh's API itself. meshio is not used: in the trial it wrote wrong CalculiX element types (C3D10MH, CPE6), no node sets, and called `sys.exit` on a failed read (`spec-6-mesh-result-formats.md`).
- **Size presets.** `coarse`, `standard`, `fine`, each a characteristic length as a fraction of the model's bounding-box diagonal, with local sizes on named regions. The fractions are set per annex from its benchmarks.
- **Quality.** After meshing, the minimum scaled Jacobian (Gmsh's SICN) is checked against the engine's limit from `Capabilities.mesh`. Netgen optimisation runs by default: in the trial it raised the minimum SICN from 0.296 to 0.445. A mesh below the limit is E455.
- **Element order and shape.** Quadratic elements by default (CalculiX converged within 1 % on every annex A benchmark with them). Hexahedra where the geometry allows (transfinite or recombined meshes): in the annex B duct trial tetrahedra were 13.7 % off a known pressure drop where hexahedra were 1.3 % off. Quad recombination uses `Mesh.RecombinationAlgorithm = 0` (simple), not the default Blossom, until the lawyer's reading of Blossom's terms (Q2).
- **Remesh keeps names.** In the trial, physical group names, group tags and entity tags were identical at sizes 4, 2 and 1 mm and after a change of the hole diameter. This is the acceptance row "Region names survive a remesh".

## Model file for physics domains (Proposed, Q8)

The next free minor format version after spec 5's, additive: a file of an older version loads unchanged. Every rule of spec 1 holds unless this section says otherwise: identifiers, parameters and `$param`, quantities, unknown keys, `ui`, `run`.

| Key | Holds |
| --- | --- |
| `domain` | One value per annex family: `solid` (A), `fluid` (B), `explicit` (C), `forming` (D), `materials` (E), `particles` (F), `electromagnetic` (G), `flowsheet` (H), `manufacturing` (I) |
| `geometry` | `shapes` (parametric primitives and operations, quantities with units) or `import` (a STEP file in the project's `data/`, hashed in the manifest as `empirical` data is) |
| `regions` | Name to `{dimension, rule}`, as "Geometry and named regions" |
| `materials` | Name to a library reference (`library`, `id`, `version`) or a user record in the format of spec 7 "Material data"; and `assign`: region to material |
| `physics` | A list of spec 7 catalogue entries by id, each bound to regions, with the entry's settings |
| `loads`, `constraints` | Each bound to a region by name, never to a mesh number, so they survive remeshing |
| `mesh` | `preset`, optional local sizes by region, `order` |
| `analysis` | The step: `static`, `frequency` (with `modes`), `buckling`, `harmonic` (frequencies), `transient` (with `length` and `record_interval` as spec 5's stepped domains), `heat` (steady or transient) |
| `experiments`, `objectives`, `constraints` | As spec 5: deterministic; `replications` and `warmup` not allowed; `seed` allowed for studies |

A model holds data only: no key takes engine input text (an `.inp` deck, an OpenFOAM dictionary, a Radioss block), as spec 5 holds for Modelica and MJCF.

**Units.** The physical units of spec 5, plus `Pa`, `MPa`, `GPa`, `kg/m^3`, `W/(m*K)`, `J/(kg*K)`, `W/(m^2*K)`, `1/K`, `Pa*s`, `m^3/s`, `T`, `A/m`, `S/m`, converted to SI at load. Temperatures in `K` only, as spec 5.

**Metric names** follow spec 1: `<region>.<measure>.<statistic>`, for example `loaded_end.displacement_z.min`, `body.von_mises.max`, `body.mode_1.frequency`. The measures each annex reports are in its annex spec. Statistics over a region: `max`, `min`, `mean` (area- or volume-weighted), `integral`; over time, spec 5's `final`, `max`, `min`, `time_of_max`, `mean`.

**Issue codes.** E450 to E499 are the spec 6 model-layer codes; E300 to E399 stay engine-specific (spec 1).

| Code | Pass | Meaning |
| --- | --- | --- |
| E450 | geometry | A region's rule matches no entity |
| E451 | geometry | A region's rule matches entities of another dimension, or several where the binding needs one |
| E452 | geometry | Two regions that must not overlap (a fixed and a loaded face of one constraint pair) share an entity |
| E453 | meaning | A material lacks a property its physics entry needs (spec 7 rule 1); the issue names the property |
| E454 | meaning | A static analysis leaves a body free to move as a rigid body (no constraint removes all six motions) |
| E455 | mesh | The mesh's minimum quality is below the engine's limit |
| E456 | estimate | The estimated peak memory, times 1.5, exceeds `run_memory_limit_bytes` |
| E457 | meaning | A physics entry, load or analysis is not supported by the chosen engine (from `Capabilities.catalogue`) |
| W460 | results | A result passes the sanity bound: a displacement larger than the model's bounding-box diagonal in a small-strain analysis, or a non-finite value |

E454 and W460 come from the CalculiX trial: a model with no supports ran to exit 0 and returned displacements of 1.7e11 mm, and a misspelt keyword was ignored with exit 0 (`spec-6-annex-a-calculix.md`). Since the model holds no deck text, a misspelt keyword can only come from an adapter defect; adapter tests check every keyword against the engine's manual list.

## Material data (Proposed, Q7)

Spec 7 "Material data" defines the record. Each value carries property, value, unit, temperature range, source (DOI or URL), licence, date read and a check (a value it reproduces from the source). The starter library ships only records whose licence allows redistribution (Q7). A thermodynamic database for annex E is a file in the library with its own licence and notice (the Fe–C database is ODbL 1.0; spec 7).

## Results and viewer (Proposed, Q9)

- **Result format in the run folder:** `results/fields/<n>.vtu`, one per output time, with `results/fields.pvd` as the time index; an integer cell array `region` and `results/regions.json` mapping region names to those integers (VTU cannot hold names). Fields are converted to SI. Scalars go to the spec 1 tables by metric name; profiles (a field along a line, such as roll crown across the width) and spectra are tables with their own layouts, defined with the first annex that needs them (`spec-6-rolling-mill-case.md`).
- **Readers per engine:** CalculiX, an Ithax `.frd` reader checked against `.dat` values to six significant digits (ccx2paraview 3.2.0, GPL-3.0, crashed on stresses with numpy 2.5); OpenFOAM, VTK's own reader, which keeps patch names; others in their annexes. Reading a file format is not a solver.
- **What the service sends to the viewer:** a decimated outer surface as binary VTP, then per-time field arrays as Float32, slices and probe values as JSON. Proposed limits: 200,000 triangles and 16 MB per response. The routes are new `/v1` routes (Q9).
- **Interface:** vtk.js draws the surface and fields. In the trial vtk.js 38.1.1 and three.js 0.187.0 both rendered with WebGL2 in headless Chromium and Playwright's WebKit, in software. WebGL in Tauri's WebKitGTK window and under WSL 2 was not tried; a desktop-shell check runs before the viewer milestone starts. Trame is not used: it needs a second server and a Vue page (`spec-6-viewer.md`).
- **Report images:** PyVista off screen, in a child process. In the trial EGL and Xvfb rendered, and OSMesa ended in a segmentation fault where its library was missing. The Linux package depends on Mesa's EGL libraries.
- **Signals and spectra:** a time series from a transient run or a measured signal can be turned into a spectrum (numpy FFT, windowed), and a rotating machine's order frequencies drawn on it. This is a calculator under spec 7 rule 6.

## Resource estimator (Proposed)

- **Model.** Each field adapter declares, per solver option and thread count: `memory = m0 + a·nᵇ` and `cpu_time = t0 + c·nᵈ`, n being the engine's natural size: equations for implicit finite elements, cells for CFD, elements × steps for explicit dynamics, particles × steps for DEM. m0 and t0 cover program start-up.
- **CalculiX 2.21 starting constants**, one thread, fitted on the cantilever from 2,883 to 300,114 equations (`spec-6-estimation.md`): direct solver (SPOOLES) memory 0.0002694·n^1.268 MB and CPU time 4.172e-8·n^1.694 s; iterative solver memory 0.001889·n^0.962 MB; m0 = 15 MB. The memory exponent is close to the 4/3 that nested dissection predicts in 3D (George 1973). Fitted on the cantilever, the model predicted the plate with a hole within 0.98 to 1.17 of measured memory for both solvers, including a 443,000-equation run outside the fitted range; direct-solver time within 1.36, iterative time within 2.95.
- **Calibration.** For each engine version and solver option: one benchmark at five or more sizes from 10⁴ to at least 3 × 10⁵ unknowns, on an idle machine, one thread and the tier's thread count, peak RSS and CPU time from `/usr/bin/time -v`, fitted in log-log space, checked on a second benchmark of another shape. Calibration is a non-gating CI job; the constants are data in the adapter, changed with the engine version.
- **Use.** Before a run, if the predicted memory times 1.5 exceeds `run_memory_limit_bytes` (spec 3), the run is not started (E456); the app offers a lower fidelity level or a remote target. Predicted time is shown as a range, never used to refuse a run.

## Coupling (Open, Q1)

preCICE 3.5.0 moved data between two solver processes correctly in the trial (radial-basis mapping of a linear field to 8.9e-16; `spec-6-coupling-precice.md`). Each coupled solver runs as its own process; Ithax writes `precice-config.xml` and each solver's adapter configuration, and records the coupling settings and preCICE's iteration logs in the manifest. Two findings keep coupling Open:

- preCICE's OpenFOAM adapter supports only the ESI line, while annex I needs the Foundation line (Q1).
- Its CalculiX adapter is a patched GPL-3.0 build of CalculiX 2.20 (`ccx_preCICE`) whose Ubuntu 24.04 package lists dependencies that cannot be installed there.

Coupling follows spec 5's conditions for stepping engines together, plus a published FSI or conjugate-heat benchmark with a known answer, and no nearest-neighbour mapping in benchmarks.

## Fidelity ladder

| Level | Meaning | Typical tier |
| --- | --- | --- |
| Sketch | Calculators (spec 7 rule 6) and lumped models; 1D beams and trusses; 2D or axisymmetric with a coarse mesh; seconds | Low |
| Standard | 3D, or 2D with a moderate mesh; minutes | Mid |
| Detailed | 3D, fine mesh, full physics | High or a remote target |

Before each run the estimator compares the need with the machine. If the run will not fit, the app offers a lower level or a remote target, and never starts a run it expects to fail. `run.fidelity` takes `sketch`, `standard` and `detailed` for the physics domains (spec 1 E173 for another value). The label states the level, the engine and its method: "Standard: CalculiX 2.24, static, C3D10, 48,211 equations". A reference rolling case shows the ladder: Sketch is the rolling calculators of spec 7, Standard a 2D plane-strain bite and an axisymmetric roll in CalculiX, Detailed a 3D bite with width spread ("Reference case" below).

## Field-solver adapter contract (Proposed)

Physics adapters implement the spec 1 contract (`capabilities`, `validate`, `translate`, `run`, `collect`) unchanged, and `Capabilities` gains additive fields:

- **`catalogue`**: the spec 7 entry ids the adapter supports, with the analysis kinds for each.
- **`mesh`**: element types and orders accepted, and the minimum quality (SICN) below which it refuses a mesh.
- **`parallel_modes`**: from spec 1's list, plus thread and process counts the engine was calibrated at.
- **`estimator`**: the constants of "Resource estimator".
- **`build_tools`**: as spec 5, for engines built on the user's machine (Elmer, AdditiveFOAM).
- **For forming adapters** (annexes C and D, from the rolling case): friction laws supported (Coulomb, Coulomb with a shear cap, shear factor), hardening laws and whether rate and temperature terms are accepted, steady or through-pass analysis, and plane strain, axisymmetric or 3D.

Every annex engine runs as a separate process through its own files (`invocation` `process`), whatever its licence, unless a later licence record allows import. The adapter:

- sets up the engine's environment in a child shell, never in the service's own environment (OpenFOAM's `etc/bashrc`);
- writes every input file from the model, inside `engine/`;
- runs the engine with `workers` threads, checking `cancel` at least once a second (spec 1);
- treats a run as failed on a non-zero exit, an error line in the engine's log (CalculiX `*ERROR`, OpenFOAM `FOAM FATAL`, OpenCourant `**ERROR`), a missing final time, or non-finite results, and quotes the engine's message in the run issue;
- records in the manifest the engine's version and package build (OpenFOAM's build within a release changes results), the mesh's SHA-256, and each material record's source.

## Engine installation (Proposed, Q3)

The environment manager installs engines on request; Ithax ships no engine binary.

| Route | Engines | How pinned |
| --- | --- | --- |
| conda-forge through micromamba, no root | CalculiX 2.24, code\_aster 18.1 (sequential build), SU2 8.5 (serial build), DAMASK | Build string and SHA-256 from `repodata.json` |
| A vendor's signed Ubuntu repository | OpenFOAM 14 (Foundation), preCICE 3.5 (`.deb` from its release) | Package version and build; `.deb` SHA-256 |
| PyPI wheel in its own environment | LAMMPS, Kratos (annex D), PyRolL (spec 7) | Version and wheel SHA-256 |
| Source build from a pinned tag | Elmer 26.2 (878 s in the trial), AdditiveFOAM 2.0 with ExaCA | Tag, commit and archive SHA-256 |
| The user installs it from its vendor | DWSIM (annex H) | Ithax checks the version it finds |

No build that links ParMETIS is installed: its licence allows only non-profit and evaluation use. The MPI builds of code\_aster and SU2 on conda-forge link it; the sequential ones do not (`spec-6-annex-a-code-aster.md`, `spec-6-annex-b-openfoam.md`).

## Annexes

Each annex is its own short spec, written when its turn comes, from the notes below. "Run" means installed and compared with a known answer in this research; licences were read from the engine's own files on the date in its note.

| Annex | Covers | First engine | Then | Licence (as read) | Run | Note |
| --- | --- | --- | --- | --- | --- | --- |
| A | Structural and thermal, with contact and friction | CalculiX 2.24 | code\_aster 18.1 (sequential build) as a cross-check and for viscoelasticity and metallurgy | CalculiX **GPL-2.0-only** (about 1,110 source headers say "version 2"; conda-forge's or-later is wrong); code\_aster GPL-3.0-or-later | Yes: seven benchmarks within 1.7 %; code\_aster equal to CalculiX on one mesh to six digits | `spec-6-annex-a-calculix.md`, `spec-6-annex-a-code-aster.md` |
| B | Fluid flow and coupled heat transfer | OpenFOAM 14, Foundation line (Q1) | SU2 8.5 (serial build) for compressible flow and adjoint shape optimisation | OpenFOAM GPL-3.0-or-later; SU2 LGPL-2.1-or-later (the conda recipe's GPL is wrong) | Yes: Poiseuille second order, cavity within 0.0048 of Ghia, duct 1.3 % | `spec-6-annex-b-openfoam.md` |
| C | Explicit dynamics and sheet forming | OpenCourant, the maintained fork of OpenRadioss, after its first formal release (Q4) | None adopted; Kratos or MOOSE if OpenCourant stalls | AGPL-3.0-or-later; its released starter needs Siemens's proprietary deck reader (Q4) | Yes: elastic bar on a wall within 0.11 %; copper rod shortening +2.6 % against a code-to-code reference | `spec-6-annex-c-explicit.md` |
| D | Bulk forming with automatic remeshing | Orchestration over annex A or C engines, with Mmg as remesher and Kratos for field transfer (Q5) | code\_aster `PROJ_CHAMP` for transfer | Mmg LGPL-3.0-or-later; Kratos BSD-4-Clause | Transfer only: nodal field exact (1.8e-15), closest-point integration-point transfer 0.12 on a field of range 3 | `spec-6-annex-d-remeshing.md`, `spec-7-forming-friction.md` |
| E | Materials and metallurgy | pycalphad 0.12 for equilibria; code\_aster for transformations and hardness | DAMASK 3.1 for crystal plasticity; kawin 0.5 for precipitation (later, spec 7) | pycalphad MIT (symengine bundles LGPL-3.0-or-later libraries); DAMASK **AGPL-3.0-or-later** | Yes: Fe–C eutectoid 999.69 K and eutectic 1421.31 K against 999.68 K and 1421.31 K published | `spec-6-annex-e-materials.md` |
| F | Particles and bulk solids | LAMMPS with its GRANULAR package (Q6) | Yade; LIGGGHTS-PUBLIC not adopted (last code commit 2023-04) | LAMMPS **GPL-2.0-only**; Yade, LIGGGHTS GPL-2.0-or-later | Yes: Hertz contact time within 1.8e-8 in all three | `spec-6-annex-f-particles.md` |
| G | Electromagnetics | Elmer 26.2 (source build) | GetDP 3.2 for 2D; openEMS for radio frequency (not run) | Elmer library and its EM, Helmholtz and acoustics modules LGPL-2.1-or-later, nine modules GPL-2.0-or-later; GetDP GPL-2.0-or-later; openEMS GPL-3.0-or-later | Yes: coaxial line capacitance and inductance, Elmer equal to GetDP | `spec-6-annex-g-electromagnetics.md` |
| H | Chemical process flowsheets | DWSIM 9.0, installed by the user (Q6) | IDAES 2.13 (to try); Cantera 3.2 for reacting-gas calculations | DWSIM GPL-3.0-or-later, bundling EPL, Artistic-2.0 and unlicensed parts; IDAES BSD-3-Clause-LBNL; Cantera BSD-3-Clause | Yes: DWSIM headless on Linux; Cantera flame temperature 2224.6 K against 2224.25 K | `spec-6-annex-h-flowsheets.md` |
| I | Casting, welding and additive manufacturing | AdditiveFOAM 2.0 with ExaCA 2.0 on OpenFOAM 14 | OpenFOAM 14's `solidificationMelting` model for casting | AdditiveFOAM GPL-3.0-or-later; ExaCA MIT | No: building it was outside this session's permissions; proposed for the trials workflow | `spec-6-annex-i-manufacturing.md` |

Not adopted, with the reason in the note named:

- MFiX: no licence file, registration-gated, NETL asks users not to redistribute it, export-restricted (`spec-6-annex-f-particles.md`).
- xfemm: the Aladdin licence carried over from FEMM.
- beamWeldFoam, laserbeamFoam and directChillFoam: they need OpenFOAM 6, 10 and 9 (`spec-6-annex-i-manufacturing.md`).
- Code\_Saturne: source build only.
- CFDEMcoupling-PUBLIC: it is held at OpenFOAM 6.

Shared services: Gmsh GPL-2.0-or-later with a linking exception (`LICENSE.txt` of the 4.15.2 wheel; its bundled Blossom is for the lawyer, Q2); preCICE LGPL-3.0; VTK BSD-3-Clause; vtk.js BSD-3-Clause.

## Annex D: what is built

Annex D builds an orchestration loop, not a solver: detect distortion from engine output (quality, stable time step, negative volumes), rebuild the boundary keeping region names, remesh with Mmg, transfer state through an engine, restart the forming engine from initial-state cards (CalculiX `*INITIAL CONDITIONS`, OpenCourant `/INIBRI`), and check mass, volume and the force jump at restart. Field transfer changes the answer: in the trial, two transfer methods of one engine differed thirtyfold in maximum error. So Ithax code never transfers a field itself (Q5). The loop has been stable since Cheng (1988, doi:10.1002/nme.1620260102); Perić et al. (1996, doi:10.1016/S0045-7825(96)01070-5) show what transfer loses.

## Reference case: the rolling mill (Proposed, Q10)

The owner's prototype, PhysicRollModel (commit `b531427`, Apache-2.0), screens stress marks on a four-high cold mill (`spec-6-rolling-mill-case.md`). It is reference material: its code is not copied, and most of its numerical parts are solvers Ithax may not write.

- **What it validates:** against Shao et al. (2015, AA5052, three passes) its roll force is within −8.8 % to +6.5 % of measured and forward slip +28 % to +54 %, with nothing fitted. Its benchmark harness records 211 values in 34 cases, 11 within 0.9 to 1.1 of a published value. It has no plant data; its own status is "screening result, not plant validated".
- **What it does not validate:** steel, tandem or six-high mills, heat partition, spray coefficients and contact conductance (all supplied), the friction–speed closure (a placeholder), and the foil bites (order of magnitude).
- **In Ithax:** a "single-stand cold rolling pass" template. At Sketch, the spec 7 rolling calculators give force, torque, slip, contact length and margins to the mill's limits. At Standard, a 2D plane-strain bite (annex C or D), an axisymmetric roll heat model with spray convection on named regions (annex A), the roll stack as beams with contact (annex A), and stand chatter as a spec 5 physical system. Scenarios vary reduction, speed, tension and friction. Studies run spec 5's sweeps and Sobol sensitivity. Optimisation chooses intermediate gauges to minimise peak force, or trades throughput against the chatter margin with NSGA-II.
- **What spec 6 takes from it:** profiles across the width and spectra as results; the forming fields of the adapter contract; region names such as `bite_arc`, `strip_entry`, `spray_zone_<n>`; and, as product ideas, measured observations kept beside a run and separate assessment axes (applicability, numerical verification, qualification). Those ideas would touch `/v1` and are not proposed here.

## Benchmarks

Pass rules come from the trials; each value was produced by the engine named, as the note records it.

| Annex | Case | Known answer | Pass rule (proposed) | Trial |
| --- | --- | --- | --- | --- |
| A | Cantilever beam under end load, from STEP | Timoshenko deflection 0.191933 mm | Within 1 % | −0.76 % |
| A | Plate with a circular hole in tension | Heywood Kt 3.1488 | Within 1 % | +0.39 % |
| A | Simply supported beam, first natural frequency | Euler–Bernoulli 586.33 Hz, shear-corrected | Within 1 % of the shear-corrected value | −0.04 % (−0.46 % against Euler–Bernoulli) |
| A | Pinned column under axial load | Euler load 43,179.5 N, shear-corrected | Within 1 % of the shear-corrected value | −0.21 % (−0.83 % against Euler) |
| A | Heated bar with fixed ends | E·α·ΔT = −252 MPa | Within 0.01 % | −0.004 % |
| A | Cooling fin | Closed-form tip temperature | Within 0.1 % | +0.025 % |
| A | Cylinder on a flat (plane strain) | Hertz peak pressure 1188.2 MPa | Within 3 %, half-width within one element | −1.66 % |
| B | Plane Poiseuille flow | Pressure drop 12μŪL/h² | Within 1 % on 20 cells across | −0.50 % |
| B | Lid-driven cavity, Re = 100 | Ghia, Ghia and Shin (1982) Table I, u on the vertical centreline | Within 0.01 of the lid speed at all 17 points on 64 × 64 | 0.0048 |
| B | Square duct from a Gmsh hexahedral mesh | f·Re = 56.91 (Shah and London) | Within 2 % | 1.3 % |
| C | Elastic bar on a rigid wall | ρcVA force, contact time 2L/c | Within 1 % | +0.02 %, +0.11 % |
| C | Perfectly plastic copper rod at 227 m/s | 13.11 mm shortening (code-to-code reference) | Within 5 % | +2.56 % |
| D | Field transfer after a remesh | A linear nodal field | To round-off | 1.8e-15 |
| D | Frictionless upsetting of a cylinder | Exact force | Same force before and after a remesh within 1 % | Not run |
| E | Fe–C metastable eutectoid and eutectic | Hallstedt (2010) 999.68 K, 1421.31 K; measured eutectoid 1000.8 ± 0.4 K | Within 0.5 K of the assessment and 2 K of the measurement | 999.69 K, 1421.31 K |
| E | End-quench test | A published hardness profile for a steel whose composition and curve may be reproduced | Open: no openly licensed curve found yet | — |
| F | Hertz normal impact, sphere on sphere and on a wall | Hertz contact time | Relative 1e-6 | −1.80e-8, −1.04e-8 |
| G | Coaxial line, 2D | Closed-form C′ and L′ | C′ within 1e-4, L′ within 1e-3 at h = 0.125 mm | +9.69e-6, −3.86e-4 |
| H | Water at 1 atm, flash | Boiling point 373.124 K | Within 0.01 K | 373.1243 K |
| H | Heater energy balance | h_out − h_in = Q/m = 100 kJ/kg | Within 1e-6 kJ/kg | 100.000000 kJ/kg |

Spec 6 0.2's benchmarks are kept: the upsetting row moves to "D, not run", and the end-quench row stays open until spec 7's data research finds a curve. Published engineering benchmark sets, such as NAFEMS's, are added per annex where their licence allows.

## Research before building

Done in this research (notes under `docs/research/spec-6-*.md`): the geometry layer, meshing, mesh and result formats, the viewer, estimation, and for every annex the install, input format, benchmarks, licence and bundled code. Still to do, each before its own annex spec:

- **Interface study** per annex: how PrePoMax, FreeCAD FEM and others guide setup. Annex A's is in its note; the others are not done.
- **Annex C:** a starter built from source with the open deck reader, reading the decks Ithax writes (Q4); a Taylor test with a measured final length, from the paper's numbers.
- **Annex D:** a forming run with a remesh in the loop; code\_aster `PROJ_CHAMP`.
- **Annex E:** an end-quench curve that may be reproduced; Fe–C with the Naraghi (2014) database once its magnetic model reads as published.
- **Annex G:** openEMS on a waveguide cut-off case.
- **Annex H:** IDAES on a flash or heater case.
- **Annex I:** AdditiveFOAM and ExaCA in the trials workflow.
- **Thread scaling** of every engine on an idle machine.
- **WebGL in Tauri's WebKitGTK window and under WSL 2.**

## Owner decisions

Ten blocking questions, filed as GitHub issues on 2026-12-04, each with a default that applies on 2026-12-06 if unanswered:

| # | Question | Recommended default | Issue |
| --- | --- | --- | --- |
| Q1 | One OpenFOAM line or two | Foundation 14 only; coupling with OpenFOAM deferred until preCICE's adapter supports it | #Q1 |
| Q2 | Libraries imported in-process: Gmsh (with Blossom and missing notices), pycalphad (with LGPL-3.0 libraries), kawin, VTK, PyVista | Accept, Gmsh in a meshing worker process, Blossom off until a lawyer reads it | #Q2 |
| Q3 | How engines are installed: conda-forge, vendor repositories, source builds; no ParMETIS builds; no engine bundled | As "Engine installation" | #Q3 |
| Q4 | Annex C: OpenCourant, whose released starter needs a proprietary reader | Only a starter built with the open reader; annex C starts after OpenCourant's first formal release | #Q4 |
| Q5 | Rule 7 in physics: field transfer, scalar root finding in calculators, weak-form engines | Transfer only through an engine; scalar root finding through SciPy allowed; FreeFEM-type engines for research only | #Q5 |
| Q6 | Engine changes in annexes F, G and H | LAMMPS first for F, MFiX dropped; Elmer built from a pinned tag; DWSIM installed by the user | #Q6 |
| Q7 | Licences for material data and standards | CC0, CC BY, ODbL (with notice) and NIST non-SRD data; no coefficients from paywalled papers until a lawyer reads the EU database right; calculators from paid standards in textbook form only | #Q7 |
| Q8 | The model file for physics domains: keys, domains, region rules | As "Model file for physics domains" | #Q8 |
| Q9 | Result format and the viewer's `/v1` routes | VTU, `.pvd` and a region file; binary VTP, Float32 arrays, JSON probes | #Q9 |
| Q10 | Phase 3 scope and order | Annex A first; the rolling template after annex A, Sketch first; annex J for acoustics; precipitation after the annex E benchmarks; hot forming friction as a labelled Coulomb approximation | #Q10 |

## Acceptance tests

- [ ] A STEP part is imported, regions named, meshed and viewed without leaving the app.
- [ ] Region names survive a remesh at a different size and a change of a shape parameter.
- [ ] A region rule that matches nothing, or the wrong dimension, is E450 or E451, never a guess.
- [ ] The estimator's predicted peak memory is between 0.5 and 2 times the measured value for every annex A benchmark run with at least 10,000 equations, the model fitted on a different benchmark.
- [ ] A run whose predicted memory times 1.5 exceeds `run_memory_limit_bytes` is not started (E456).
- [ ] A static model with no supports is refused before the run (E454).
- [ ] Every Sketch-level template runs on the low tier.
- [ ] Each annex passes its benchmarks before the next annex's work starts.
- [ ] The licences page lists every engine the environment manager installed, with the licence read from its files, and the third-party notices the wheels omit (Gmsh contrib code, VTK's third parties).

## Changes in this version

2026-12-04, version 0.3, spec 6 and 7 research session and council (#121):

- Detailed sections from the research notes `docs/research/spec-6-*.md` and their trials: shared services with versions, licences and invocation; geometry and named regions as rules; meshing on Gmsh; the model file for physics domains with E450 to E457 and W460; results and viewer; the resource estimator with CalculiX constants; coupling kept Open; fidelity ladder with Sketch as calculators; the adapter contract's fields; engine installation; annex D as orchestration.
- Annex table revised from trials: CalculiX GPL-2.0-only (was "only vs or-later unverified"); code\_aster sequential build; OpenFOAM Foundation 14; SU2 LGPL-2.1-or-later; OpenCourant for annex C; LAMMPS first for annex F, MFiX and LIGGGHTS-PUBLIC not adopted; Elmer and GetDP for annex G; DWSIM installed by the user; DAMASK AGPL-3.0-or-later (was AGPL-3.0); AdditiveFOAM needs OpenFOAM 14.
- Benchmarks with pass rules from the trials; new rows for the fin, Hertz contact, duct, elastic bar, field transfer, particles, coaxial line and flowsheets.
- The rolling-mill reference case (`spec-6-rolling-mill-case.md`); ten owner decisions; acceptance rows for region rules, the estimator's range and refusals, rigid-body checks and licences.
