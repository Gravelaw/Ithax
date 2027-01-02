# Spec 6: Physics Platform

> Version 0.5 · detailed from the spec 6 and 7 research session and its council (#121) · working copy in the repository (source of truth) · changes are listed under "Changes in this version".

Phase 3 builds the shared services every physics solver needs once, then adds solver families one annex at a time.
The shared services are the larger half of the work.

> **Warning: proposed, not yet specified.** This version is detailed from the research notes `docs/research/spec-6-*.md`, their trial runs (`docs/research/spec-6-trials/`) and the council's review (`docs/research/spec-6-7-council.md`).
> Each section says its state:
> - **Specified:** ready to build once its milestone starts.
>   No section of this version is Specified.
> - **Proposed:** detailed, with the defaults the research supports, but waiting on the owner decision it names ("Owner decisions" below).
>   A default that applies unanswered makes a section Specified only once its Phase 3 milestone exists and the session starting that milestone has checked it against the code.
> - **Open:** not yet detailed, because an engine has not run, a source has not been read, or an annex spec must define it.
>
> Engines named here were installed and run on a case with a known answer unless the annex table says otherwise.
> Every engine is wrapped, never written (guide rule 7).
> Open material data is scarce and limits annexes D and E (spec 7).
> See "Known gaps" in the Build guide.

## Scope

- **In:**
  - Shared services: geometry, named regions, meshing, material data, the results service and the 3D viewer, resource estimation, and solver coupling.
  - The prepare step before a run, and the field-solver adapter contract.
  - The annex structure.
- **Out:**
  - The list of physical effects and which engine provides each (spec 7).
  - Any field computed by Ithax's own code: no Ithax code integrates a field, solves a linear system, or transfers a field between meshes (guide rule 7, #310).
  - Acoustics and vibro-acoustics, deferred ("Deferred domains", #311).
  - Spec 5's Phase 3 items.
    These are the multibody 3D preview, contacts and vehicles, pedestrians, biomechanics, co-simulation and agent spaces (#231, #237).
    They stay in spec 5, in Phase 3's backlog (#315); spec 0's phase table points to that list.
    The multibody 3D preview will use this spec's viewer, in the backlog, not in the viewer milestone.

## Shared services

| Service | Does | Basis (version tried) | Licence (as read) | Invocation | State |
| --- | --- | --- | --- | --- | --- |
| Geometry | Builds parametric shapes; imports STEP; 2D sketches for plane and axisymmetric models | Gmsh's OpenCASCADE kernel, `gmsh.model.occ` (Gmsh 4.15.2, OCCT 7.8.1); build123d 0.13 only if a template needs lofts, sweeps or shells | Gmsh GPL-2.0-or-later with a linking exception | Prepare worker process (#307) | Proposed (#307, #313) |
| Named regions | The user names faces, edges and volumes (`inlet`, `clamped_end`, `die_surface`). Names carry through to every solver | Product code: geometric rules re-evaluated after every rebuild | — | Prepare worker | Proposed (#313) |
| Meshing | Mesh from geometry and a size preset; quality check; remesh keeping names | Gmsh 4.15.2 Python API | As geometry | Prepare worker | Proposed (#307, #313) |
| Material data | A library of materials with the properties each physics option needs, each value with its source and licence; import of user data | Product code; open data (spec 7 "Material data") | Per record | — | Proposed (#312) |
| Results | Converts each engine's output to one result format; extracts scalars, profiles, probes and spectra | VTK 9.7 through PyVista 0.49 | BSD-3-Clause, MIT | Manager's child process | Proposed (#314) |
| Viewer | Fields on the 3D model, slices, probes, animation; profiles and spectra as plots | vtk.js 38 in the interface | BSD-3-Clause | Interface | Proposed (#314) |
| Resource estimator | Predicts peak memory and time from the mesh before a run is created | Product code, a power law per engine, element order, analysis kind and thread count, calibrated in CI | — | Prepare worker | Proposed (#313) |
| Coupling | Runs two solvers together across a shared surface | preCICE 3.5 | LGPL-3.0-only (upstream does not say "only" or "or later"; the conservative reading) | Each solver its own process | Open (#306) |

Sources: `spec-6-geometry.md`, `spec-6-gmsh.md`, `spec-6-mesh-result-formats.md`, `spec-6-viewer.md`, `spec-6-estimation.md`, `spec-6-coupling-precice.md`, `spec-6-transitive-licences.md`.

## The prepare step (Proposed, #313)

Decided by #313 (2026-12-04, option A with conditions).
Spec 1 creates a run folder only after every pre-run check has passed, and an estimate needs a mesh.
So a physics run gains one step between spec 1's checks and the run's creation.
The five adapter methods are unchanged; the manager and the meshing service own the step.

1. **Validate.** The model layer runs spec 1's schema and meaning passes, with E102, E173 and E457 against the installed adapters, as for every domain.
   `POST .../validate`, the interface's live check, never meshes.
2. **Prepare.** A job in a spawned prepare worker process, never in the service process (Gmsh keeps one global model per process; `spec-6-gmsh.md`):
   - build the geometry;
   - evaluate the region rules (E450 to E452);
   - check supports against rigid-body motion (E454);
   - mesh and check quality (E455, W463);
   - count the engine's problem size and estimate memory and time (E456, W461).

   The job has progress and cancel, and falls under spec 1's run limits (E192 for time and memory) and process-group cleanup.
   Its output goes to a manager-owned project cache, as FMUs are cached (spec 5), so an unchanged model is not meshed again.
   The key is the SHA-256 of one canonical document, defined by what it covers rather than by a list of inputs: the model's `geometry`, `regions` and `mesh` sections after parameter resolution and unit conversion, encoded canonically through `strict_json` (sorted keys, the effective mesh overrides included); the preset and element order that `run.fidelity` resolves to; the content hash of every external file those sections name (each imported STEP file); and the versions of the mesher (Gmsh) and of the engine the mesh is written for.
   Anything outside those sections is not in the key, so a probe, a metric or a parameter they do not use leaves it unchanged (review of #319, two findings).
   One new route starts it ahead of a run, with an MCP tool and a parity test: `POST /v1/projects/{pid}/prepare`, answering with its issues and the estimate.
3. **Create.** On no error, the manager creates the run folder, copies the cached mesh to `runs/<rid>/mesh/model.msh`, and records its SHA-256 in the manifest.
   Adapters still write only in `engine/`.
4. **Run.** `translate`, `run` and `collect` as in spec 1.
   `translate` starts no engine program.
   Every engine and pre-processing program (`blockMesh`, `decomposePar`) runs inside `run`, in a child process group the adapter stops and reaps on cancel.

A prepare error refuses the run as E172 does: no run is created and `POST .../runs` answers 422 with the issues.

**Packages.** Geometry, regions, meshing and the estimator live in a new package `ithax.geometry`, a peer of `ithax.engines` above `ithax.model` in the layer order (model < geometry, engines < runs, templates, findings < service < mcp, launcher).
It is added to `CLAUDE.md`'s layer row and to M17's import-linter contract when it is built.
The Gmsh import in the worker rests on #307.

## Geometry and named regions (Proposed, #313)

- **Kernel.** Parametric shapes and STEP import go through `gmsh.model.occ`:
  - shapes: box, cylinder, sphere, cone, torus, extrusion and revolution of a 2D sketch;
  - operations: booleans, chamfers and fillets.

  Gmsh is needed for meshing, so this adds no package and no second OpenCASCADE.
  In the trial a plate with a hole and a chamfered roll matched their closed-form volumes at two parameter sets each.
  NIST's FTC-11 STEP part (free to use) imported as one solid of six faces, 5129.386 mm³, in Gmsh and in build123d alike (`spec-6-geometry.md`).
- **Units.** A STEP file is read in the unit it declares and converted to metres at load.
  The trial's volumes are in mm³ because FTC-11 is in millimetres.
- **A region is a rule, never a face number.** OCCT renumbers faces when a parameter changes.
  STEP files did not carry face names through either build123d or OCP's XCAF in the trial.
  A region is `{dimension, rule}`, where `dimension` is `volume`, `face`, `edge` or `point`, and `rule` is one of:

  | Rule | Keys | A face matches when | An edge or point matches when | A volume matches when |
  | --- | --- | --- | --- | --- |
  | `plane` | `normal` (three numbers), `point` (three lengths), `tolerance` (a length) | it is planar, its normal is parallel to `normal`, and every vertex lies within `tolerance` of the plane | it lies in the plane within `tolerance` | — (not allowed: E451) |
  | `cylinder` | `axis_point` (three lengths), `axis_direction` (three numbers), `radius` (a length), `tolerance` | it is cylindrical with that axis and radius within `tolerance` | it lies on that cylinder within `tolerance` | — (E451) |
  | `box` | `min`, `max` (three lengths each) | its bounding box lies inside the box | its bounding box lies inside the box | its bounding box lies inside the box |
  | `pick` | `surface_type`, `area`, `centroid` (three lengths), `bbox_min`, `bbox_max`, `tolerance` (relative, applied to area and lengths) | exactly one face of the imported part has that fingerprint | — (E451) | — (E451) |

  A length in a rule may be a `$param` (spec 1).
  Rules hold no expressions: a plane at L/2 needs its own parameter, and the issue's hint says so.
  The rule is re-evaluated after every geometry rebuild.
  In the trial the names survived a STEP round trip and a change of the hole diameter.
- **Bindings.** A point load and a point probe need exactly one entity; every other binding takes one or more.
  A support and a load on the same component of motion of the same entity overlap (E452).
- **Names.** Region ids follow spec 1's identifier rules and share the model's id space with materials, loads and supports (E110).
  `model` is reserved (E112).
  Each region becomes a Gmsh physical group named `r_<id>`, and then an engine set named `r_<id>`: `*NSET`/`*ELSET`/`*SURFACE` in CalculiX, `GROUP_MA` in code\_aster's MED file, a patch in OpenFOAM, a body or boundary in Elmer.
  Each adapter maps `r_<id>` back to the id when it collects.
  The prefix keeps a user's id from meeting an engine's own name (CalculiX's `NALL` and `EALL`, read without regard to case; OpenFOAM's `defaultFaces`), as spec 5's `c_<id>` does.
  Each adapter's tests use regions named after those words.


### Generated names

A reading of 2026-12-04 (review of #319), not an owner decision.
A spec 1 identifier is at most 64 characters (`^[a-z][a-z0-9_]{0,63}$`, E111).
A name that Ithax builds from one, with a prefix, is therefore longer and is not itself an identifier.
Each such name has its own grammar and limit, derived from spec 1's, and one helper in the manager builds and checks them all:

| Name | Built as | Grammar | At most | Used in |
| --- | --- | --- | --- | --- |
| Region group | `r_` + region id | `^r_[a-z][a-z0-9_]{0,63}$` | 66 characters | Gmsh physical groups and engine sets |
| Region array | `region_` + region id | `^region_[a-z][a-z0-9_]{0,63}$` | 71 characters | `.vtu` files, the field index, the array route |
| Field array | the field's name (`displacement`, `von_mises`) | a spec 1 identifier | 64 characters | the same |
| Metric | `<region>.<measure>.<statistic>`, then `.<time statistic>` if transient | spec 1 "Metric names" | no limit in spec 1 | tables and `summary.json` |

- Every generated name is derived from ids alone, never from a position in a list, so reordering regions or arrays renames nothing.
- The array route's `{array}` accepts exactly the field-array and region-array grammars.
  Anything else is 404, as an unknown array is, since the writer writes no other name.
- An engine whose names are shorter than 66 characters declares its limit in `Capabilities` (`max_name_length`).
  A region group that would exceed it is written as `r_`, then the id cut to fit, then `_` and the first 8 hex digits of the id's SHA-256.
  It is still derived from the id alone, and the adapter maps it back when it collects.
  If two regions would get the same name, the run is refused before it starts (E457).
  code\_aster's limit for `GROUP_MA` names is read from its documentation at annex A (M45); CalculiX's and OpenFOAM's are recorded with their adapters.
- Other names in the run folder (`model.msh`, the cache entry, one `.vtu` per output time) are fixed words or hashes, not built from ids.

## Meshing (Proposed, #307, #313)

- **Engine.** Gmsh 4.15.2 from PyPI, imported only in the prepare worker.
  The trial found one 92.6 MB library holding OCCT 7.8.1, FLTK, PETSc, MED, Netgen, Mmg and Blossom.
  `import gmsh` needs the system OpenGL and X11 libraries even without a display, which the Linux package must depend on (`spec-6-gmsh.md`).
- **Master mesh.** Gmsh's `.msh` 4.1, with one physical group per named region.
  Each adapter writes its engine's input from the mesh through Gmsh's API itself.
  meshio is not used: in the trial it wrote wrong CalculiX element types (C3D10MH, CPE6) and no node sets, and called `sys.exit` on a failed read (`spec-6-mesh-result-formats.md`).
- **Size presets.** `coarse`, `standard` and `fine`, each a characteristic length as a fraction of the model's bounding-box diagonal, with local sizes on named regions.
  The fractions are set per annex from its benchmarks.
- **Quality.** After meshing, the minimum scaled Jacobian (Gmsh's SICN) is checked.
  At or below 0 (an inverted element) is E455; below 0.1, or below the engine's own `Capabilities.mesh_min_quality` if that is higher, is W463 (#313).
  Netgen optimisation runs by default: in the trial it raised the minimum SICN from 0.296 to 0.445.
- **Element order and shape.**
  - Quadratic elements by default.
    CalculiX met the 1 % rules below with them on six of seven annex A benchmarks; Hertz contact, at −1.66 %, has a 3 % rule.
  - Hexahedra where the geometry allows (transfinite or recombined).
    In the annex B duct trial, OpenFOAM on tetrahedra was 13.7 % off a known pressure drop and on hexahedra 1.3 % off.
    CalculiX's C3D10 and C3D20R agreed on the cantilever, so the preference is per engine.
  - Quad recombination uses `Mesh.RecombinationAlgorithm = 0` (simple), not the default Blossom, until a lawyer has read Blossom's terms (#307).
- **Remesh keeps names.** In the trial, physical group names, group tags and entity tags were identical at sizes 4, 2 and 1 mm and after a change of the hole diameter.

## Model file for physics domains (Proposed framework, #313; vocabulary Open)

Decided by #313 for its framework.
A minor format version by spec 1's rule ("Versioning"), additive: a file of an older version loads unchanged.
A physics key in a file of an older minor is E100, with the hint to set `format_version`.
Each physics domain gets fixtures under `tests/compat/models/<minor>/`, and a test shows every 0.1 and 0.2 fixture loads unchanged.
Every rule of spec 1 holds unless this section says otherwise: identifiers, parameters and `$param`, quantities, unknown keys, `ui`, `run`.
This section fixes the framework.
Each annex spec fills in its vocabulary: load kinds, support kinds, physics settings, analysis kinds and measures.

| Key | `solid`, `fluid`, `explicit`, `forming`, `electromagnetic`, `manufacturing` (annexes A to D, G, I) | `particles` (F) | `materials` (E) | `flowsheet` (H) |
| --- | --- | --- | --- | --- |
| `geometry` | required | required | not allowed | not allowed |
| `regions` | required | required | not allowed | not allowed |
| `mesh` | optional overrides | not allowed (particles) | not allowed | not allowed |
| `materials` | required | required | required | not allowed |
| `physics` | required | required | required | not allowed |
| `loads`, `supports` | allowed where the annex declares them, else E100 | allowed where the annex declares them, else E100 | not allowed | not allowed |
| `analysis` | required | required | required | required |
| `components`, `connections` | not allowed | not allowed | not allowed | required (an annex H spec) |
| `experiments`, `objectives`, `constraints` | as spec 5 | as spec 5 | as spec 5 | as spec 5 |

- **`geometry`:** `shapes` (parametric primitives and operations, quantities with units) or `import` (a STEP file in the project's `data/`, hashed in the manifest under `geometry_files`, `{file, sha256}`, and copied to the run folder's `data/`).
- **`regions`:** id to `{dimension, rule}`, as "Geometry and named regions".
- **`materials`:** id to a library reference `{library, id}` or a user record in spec 7's record format; and `assign`, region id to material id.
  A library is a versioned file in the package, `materials/<library>.json`.
  The run's manifest records the library's version and each record's source.
- **`physics`:** a list of spec 7 entry ids (spec 7 "Ids"), each bound to regions, with the entry's settings.
- **`loads`, `supports`:** each `{id, kind, region, ...}`, bound to a region by id, never to a mesh number, so it survives remeshing.
  Supports are not called `constraints`, which keeps spec 5's metric limits.
- **`mesh`:** optional overrides only: local sizes by region, `order` (1 or 2).
  The preset comes from `run.fidelity`; there is no second fidelity key.
- **`analysis`:** solver steps only, never a second experiment list: a list of steps run in order, each `{kind, ...}` (annex A: `static`, `frequency` with `modes`, `buckling` with `modes`, `harmonic` with frequencies, `transient`, `heat` with `steady` true or false).
  A transient step's `length` and `record_interval` come from the experiment, as in spec 5's stepped domains, never from `analysis`.
- **Experiments:** what a run starts from, deterministic as spec 5: `replications` and `warmup` are E100; `seed` is allowed for studies.
  `constraints` and `objectives` keep their process meaning.
- **Quantities.** Every length, tolerance, offset and radius in `geometry`, `regions`, `mesh`, `loads` and `supports` is a quantity, converted to SI at load.
  Each region rule carries its own tolerance.

A model holds data only: no key takes engine input text (an `.inp` deck, an OpenFOAM dictionary, a Radioss block), as spec 5 holds for Modelica and MJCF.

**Units.** The physical units of spec 5, plus `Pa`, `MPa`, `GPa`, `kg/m^3`, `W/(m*K)`, `J/(kg*K)`, `W/(m^2*K)`, `1/K`, `Pa*s`, `m^3/s`, `T`, `A/m`, `S/m`, converted to SI at load.
Temperatures are in `K` only, as spec 5.

**Metric names** follow spec 1: `<region>.<measure>.<statistic>` for a steady step, and `<region>.<measure>.<statistic>.<time statistic>` for a transient step.
Examples: `loaded_end.displacement_y.min`, and `body.von_mises.max.final` for the maximum over the region at the last time.
Statistics over a region are `max`, `min`, `mean` (volume-weighted on a volume region, area-weighted on a face) and `integral`.
Time statistics are spec 5's `final`, `max`, `min`, `time_of_max` and `mean`.
A frequency step reports `model.mode_<k>_frequency.value` and a buckling step `model.mode_<k>_factor.value`.
A deterministic metric in `summary.json` is `{mean: v, half_width: null, unit, n: 1}`.
The measures each annex reports are in its annex spec.

**Issue codes.** E450 to E499 and W450 to W499 are reserved for spec 6, each with its pass; codes that need the geometry are pass `prepare`, never schema or meaning (#313).
E300 to E399 stay engine-specific (spec 1).
The complete-issue-code fixture is extended with them.

| Code | Pass | Meaning |
| --- | --- | --- |
| E450 | prepare | A region's rule matches no entity |
| E451 | prepare | A region's rule does not suit its dimension, matches entities of another dimension, or matches several where its binding needs one |
| E452 | prepare | A support and a load act on the same component of motion of the same entity |
| E453 | meaning | A material lacks a property its physics entry needs (spec 7 rule 1); the issue names the property |
| E454 | prepare | A static or buckling step leaves a body free to move as a rigid body |
| E455 | prepare | The mesh has an inverted element: minimum SICN at or below 0 |
| E456 | prepare | The predicted peak memory, times 1.5, exceeds `run_memory_limit_bytes`. Applied from 10,000 equations, on memory only, never on predicted time. Its hint offers a lower fidelity or a remote target |
| E457 | meaning | A physics entry, load, support or analysis kind is not supported by the chosen engine (`Capabilities.catalogue`), or two region groups would share a name shortened to the engine's `max_name_length` |
| E458 | load | A material library record has no source or no licence |
| W460 | results | A result passes the sanity bound: a displacement larger than the model's bounding-box diagonal in a small-strain step, or a non-finite value. A `collect` warning, listed after the `validate` warnings |
| W461 | prepare | The predicted time is above `run_time_limit_s`; the run will be stopped at the limit (E192) unless the user raises it in Settings |
| W462 | meaning | A model temperature lies outside a material record's temperature range |
| W463 | prepare | The mesh's minimum SICN is below 0.1, or below the engine's stated limit |

**E454, the rigid-body check.**
- Each support kind removes stated rigid motions, as read from the support's kind and its region's geometry.
  A `fixed` face removes all of them; a symmetry plane removes the translation along its normal and the two rotations about axes in the plane.
  Annex A lists each support kind's motions.
- A body passes when the supports on it, together with those on bodies tied or bonded to it, remove every rigid motion of the step's kinematics: six in 3D, three in plane strain or plane stress, one in an axisymmetric model.
- A prescribed displacement removes the motions it fixes.
  A spring to ground removes its own.
- Contact removes none.
  A body held only through contact gets W-level advice in the annex spec instead of E454, so annex A's Hertz benchmark, held by symmetry and a prescribed displacement, passes.

The check comes from the CalculiX trial: a model with no supports ran to exit 0 and returned displacements of 1.7e11 mm.
A misspelt keyword was also ignored with exit 0 (`spec-6-annex-a-calculix.md`).
The model holds no deck text, so a misspelt keyword can only come from an adapter defect; adapter tests check every keyword the adapter writes against the engine's manual.

## Spec 1 edits when this lands (Proposed, #313, #314)

Each edit lands with its milestone, with a compat test (`tests/compat/`):

- "Top-level keys": the physics keys and domains above, in a minor format version by spec 1's rule ("Versioning").
- "Validation issues": the `prepare` pass and E450 to E458, W460 to W463; the passes list gains `prepare` and `results`.
- "Before a run exists" and "Where each method runs": the prepare job, its worker, cache and refusal as E172 is refused.
- `run.fidelity`: `sketch`, `standard` and `detailed` for physics domains; E173 reads the chosen adapter's `Capabilities.fidelities` instead of a constant.
- "Metric names": the region and time statistics above; `model` reserved as a region id.
- "Run folder and results" and "Files": `mesh/model.msh` and `fields/` (`.vtu`, `.pvd`, `.vtm`), both the manager's; raw engine output stays in `engine/`.
  The manifest only gains fields: `mesh_sha256`, `geometry_files`, `engine.build`, `materials`.
- "Identical runs": fields compare array-equal.
- `Results` and `Capabilities`: the fields of "Field-solver adapter contract", each with a default.
  `GET /v1/engines` only gains fields; `tests/compat/api/v1` is re-recorded with additions only.

## Material data (Proposed, #312)

Spec 7 "Material data" defines the record and the property names.
The starter library ships only records whose licence allows redistribution (#312).
A thermodynamic database for annex E is a file of its own with its licence and notice; the Fe–C database is ODbL 1.0 (spec 7).

## Results and viewer (Proposed, #314)

Decided by #314 (2026-12-04, a variant of option A).

- **Fields in the run folder.** `collect` returns `Results.fields`, file references under `engine/`, never arrays in memory.
  The manager converts and copies them to `runs/<rid>/fields/`:
  - one `.vtu` per output time;
  - a `.pvd` time index;
  - faces and edges as their own blocks of a `.vtm`;
  - for each named region, a 0/1 array `region_<id>` on the cells of its dimension, so face regions and overlapping regions are both represented.
    The name is at most 71 characters ("Generated names").

  `region_<id>` names result arrays.
  The `r_<id>` names of "Geometry and named regions" are a different layer: names inside an engine's own files.
- **Units.** Coordinates and fields are stored in SI, with each array's unit named in the index.
  The interface chooses display units.
- **Provenance.** `Results.provenance` (the engine's package build, each material record's source) is optional; the manager writes it to the manifest.
  The adapter never writes outside `engine/` (spec 1).
- **Scalars, profiles and spectra.** Scalar outputs go through the existing `replications` table and the `summary.json` metrics, so objectives, constraints, findings and studies work unchanged.
  Profiles (a field along a line, such as roll crown across the width) and spectra are tables with their own layouts, defined with the first milestone that needs them (P3-5 on #941; `spec-6-rolling-mill-case.md`).
- **Readers per engine.**
  - CalculiX: Ithax's own `.frd` reader, still to be written.
    It is checked against the `.dat` values to six significant digits, the agreement ccx2paraview 3.2.0 reached on displacements before it crashed on stresses with numpy 2.5.
  - OpenFOAM: VTK's own reader, which keeps patch names.
  - Others: in their annexes.

  Neither ccx2paraview (GPL-3.0, broken with current numpy) nor meshio is a dependency.
  Reading a file format is not a solver.
  VTKHDF is revisited for large transient results.
- **Routes**, under `/v1/runs/{rid}/`:

  | Route | Returns | MCP tool |
  | --- | --- | --- |
  | `GET /v1/runs/{rid}/fields` | The index, through `strict_json`: times, and arrays each with unit, components, location, and min and max per time | Yes, with a parity test |
  | `GET /v1/runs/{rid}/fields/surface` | The outer surface as binary VTP, with an id (ETag or hash) | No |
  | `GET /v1/runs/{rid}/fields/arrays/{array}?time=<i>` | One array at one time, as little-endian Float32 in the surface's point order; the request names the surface's id; components and count in headers or the index | No |
  | `POST /v1/runs/{rid}/fields/probe` | Values at points, as float64 from the full-resolution result, through `strict_json`; `null` outside the mesh; a per-request point cap, with 400 above it | Yes, with a parity test |

  - Array names follow "Generated names": a spec 1 identifier for a field, `region_<id>` (at most 71 characters) for a region.
  - An unknown run, array or time is 404.
    A finished run without fields answers 200 with empty lists.
    A run not `done` is E188, as for tables.
    No new issue codes.
  - Over the size limit the service decimates instead of erroring.
    The limits, 200,000 triangles and 16 MB per response, are reversible defaults; they go into spec 3's tier table once measured.
  - The surface is decimated once, after `collect`, in the manager's child process.
  - The index and probe shapes are recorded in `tests/compat/api/v1/`, with one test fixing the binary routes' content types and headers.
  - The VTP and Float32 routes are not MCP tools, as `/v1/licences` is not.
- **Not covered yet:**
  - slices;
  - spec 5's multibody preview (per-body surfaces, seven numbers per body per frame), which stays in the backlog with its own routes or a mapping onto these.
- **Before this text binds:** one transient result with two overlapping regions (per-region arrays, `.pvd` and `.vtm`) is round-tripped through PyVista, checking member counts and summed cell volume.
  `spec-6-trials/formats` does not yet exercise this.
- **Interface.** vtk.js draws the surface and fields.
  - In the trial, vtk.js 38.1.1 and three.js 0.187.0 both rendered with WebGL2, in software, in headless Chromium and in Playwright's WebKit.
  - WebGL was not tried in Tauri's WebKitGTK window or under WSL 2.
    A desktop-shell check runs before the viewer milestone.
  - Trame is not used, because it needs a second server and a Vue page (`spec-6-viewer.md`).
  - Picking a face to define a `pick` region was not tried.
- **Report images.** PyVista renders off screen, in a child process.
  In the trial EGL and Xvfb both rendered; OSMesa ended in a segmentation fault where its library was missing.
  The Linux package depends on Mesa's EGL libraries.
- **Signals and spectra.** A time series from a transient run, or a measured signal, can be turned into a spectrum (numpy FFT, windowed), with a rotating machine's order frequencies drawn on it.
  This is a calculator under spec 7 rule 6.

## Resource estimator (Proposed, #313)

- **Model.** For each engine, element order, analysis kind, solver option and thread count, the adapter carries data `(m0, a, b, t0, c, d)`.
  Memory is `max(m0, a·nᵇ)` and CPU time is `max(t0, c·nᵈ)`.
  - n is the engine's problem size, computed by an adapter function `problem_size(mesh summary, analysis)`: equations for implicit finite elements, cells × iterations for CFD, elements × steps for explicit dynamics, particles × steps for DEM.
  - The adapter states which solver option it chooses for a model.
  - m0 and t0 cover program start-up, which dominated below 10,000 equations in the trial.
- **CalculiX 2.21 starting constants** (`spec-6-estimation.md`).
  These are for one thread, static analysis on C3D10, fitted on the cantilever from 19,503 to 300,114 equations:
  - direct solver (SPOOLES): memory 0.0002694·n^1.268 MB and CPU time 4.172e-8·n^1.694 s;
  - iterative solver: memory 0.001889·n^0.962 MB;
  - m0 is 15 MB.

  The memory exponent is close to the 4/3 that nested dissection predicts for 3D meshes (Lipton, Rose and Tarjan 1979; George 1973 is the 2D result).
  On the plate with a hole the model predicted memory within 0.98 to 1.17 of measured for both solvers, including a 443,000-equation run outside the fitted range.
  Direct-solver time was within 1.36, iterative time within 2.95.
  The same constants predicted only 0.51 to 0.59 of measured memory for C3D20R static, frequency and buckling runs, so constants are per element order and analysis kind.
  Two threads used 1.59 times the memory of one, so constants are per thread count.
  The calibration job refits them for CalculiX 2.24 before annex A closes.
- **Calibration.** For each engine version and constant set:
  - run one benchmark at five or more sizes, from 10⁴ to at least 3 × 10⁵ unknowns, on an idle machine;
  - record peak RSS and CPU time from `/usr/bin/time -v`;
  - fit in log-log space;
  - check the fit on a second benchmark of another shape.

  Calibration is a non-gating CI job (`.github/workflows/spec6-trials.yml`, job `estimator`).
  The constants are data in the adapter, changed with the engine version.
- **Use** (in the prepare step).
  - If the predicted memory, times 1.5, exceeds `run_memory_limit_bytes` (spec 3), the run is not created (E456, #313).
    The check applies from 10,000 equations, where the estimator's accuracy was measured.
  - If the predicted time exceeds `run_time_limit_s`, W461 warns.
    Time never refuses a run.
  - The app offers the coarser mesh preset or a remote target.
  - For a `remote` target, the estimate is compared with the memory the target reports; until it reports one, E456 is not applied there.

## Coupling (Open, #306)

preCICE 3.5.0 moved data between two solver processes correctly in the trial: radial-basis mapping reproduced a linear field to 8.9e-16 (`spec-6-coupling-precice.md`).
Each coupled solver runs as its own process.
Ithax writes `precice-config.xml` and each solver's adapter configuration, and records the coupling settings and preCICE's iteration logs in the manifest.
Two findings keep coupling Open:

- preCICE's OpenFOAM adapter supports only the ESI line (as the research note quotes it; precice.org was not reachable to the judge), while annex I needs the Foundation line.
  #306 keeps Foundation 14 only; when the coupling milestone is scheduled, preCICE's adapter support is read again, and adding ESI then is a new owner decision.
- Its CalculiX adapter is a patched GPL-3.0 build of CalculiX 2.20 (`ccx_preCICE`).
  Its Ubuntu 24.04 package lists dependencies that cannot be installed there.

Coupling follows spec 5's conditions for stepping engines together, plus two of its own: a published FSI or conjugate-heat benchmark with a known answer, and no nearest-neighbour mapping in benchmarks.

## Fidelity ladder (Proposed, #313)

For a physics model, the fidelity is a choice of mesh preset and element order within one model and one adapter.
It never means another geometry:

| Level | Meaning | Typical tier |
| --- | --- | --- |
| `sketch` | `coarse` preset; first-order elements where the engine allows them, but never first-order tetrahedra for a solid; seconds | Low |
| `standard` | `standard` preset, quadratic elements; minutes | Mid |
| `detailed` | `fine` preset, quadratic elements, full physics | High or a remote target |

- **No linear tetrahedra for solids.** In the council's CalculiX trial they gave a beam's deflection 52 % too low and passed every gate planned here; quadratic ones were within 1.3 %.
- **A mesh check before `standard`** (Proposed).
  A result is called Standard only after three meshes at one constant refinement ratio, so that the observed order has a closed form (rule 7), with the grid convergence index beside the value.
  A stress that keeps rising at a sharp corner is named as one: in the trial it went from 19 to 38 MPa over four meshes and did not settle.
- `Capabilities.fidelities` lists the levels an adapter offers.
  A model asking for another is E173.
- "The app offers a lower level" means the coarser preset of the same model.
- The label is `<Level>: <engine> <version>, <Results.method>`.
  The method text comes from the adapter (spec 5): for example "Standard: CalculiX 2.24, static, C3D10, 300114 equations".
  Numbers are written without separators.
- Spec 7's calculators (the Sketch rolling formulas, machine elements) are a separate kind of program.
  They wait on spec 5's decision on where calculators live (#234, item 6) and are not a fidelity of a field model.

## Field-solver adapter contract (Proposed, #313)

Physics adapters implement the spec 1 contract (`capabilities`, `validate`, `translate`, `run`, `collect`) unchanged.
`Capabilities` gains additive fields:

| Field | Type | Holds |
| --- | --- | --- |
| `catalogue` | `dict[str, tuple[str, ...]]` | Spec 7 entry id to the analysis kinds the adapter supports it in |
| `mesh_elements` | `tuple[str, ...]` | Gmsh element types and orders accepted |
| `mesh_min_quality` | `float` | The minimum SICN below which it warns (W463), if above 0.1 |
| `max_name_length` | `int` | The longest region group name its input files hold, if under 66 ("Generated names") |
| `fidelities` | `tuple[str, ...]` | Levels offered (default `("standard",)`) |
| `calibrated_workers` | `tuple[int, ...]` | Thread counts the estimator constants exist for; `parallel_modes` is unchanged |
| `estimator` | data | The constants of "Resource estimator", keyed by element order, analysis kind, solver option and threads |
| `build_tools` | as spec 5 | Engines built on the user's machine (Elmer, AdditiveFOAM) |
| `default_for` | `tuple[str, ...]` | Domains for which this adapter is chosen when `run.engine` is absent, so CalculiX and code\_aster can be installed together without E102 |
| `friction_laws`, `hardening_laws`, `kinematics`, `formulations` | `tuple[str, ...]` each | Forming adapters (annexes C, D): from `coulomb`, `coulomb_shear_cap`, `shear_factor`; `hollomon`, `ludwik`, `voce`, `johnson_cook`, `hensel_spittel`; `steady`, `through_pass`; `plane_strain`, `axisymmetric`, `3d` |

`Results` gains `fields` (a path inside `engine/`) and `provenance` (a dict); the manager writes both out, as "Results and viewer" says.

Every annex engine runs as a separate process (`invocation` `process`), as spec 1's engine licence rule defines one (#307): either the engine's own program, driven through its files or command line; or a driver that lives in its own directory with its own licence file, is licensed apart from Ithax's AGPL under permissive terms compatible with every licence loaded in its process, imports nothing from `ithax`, talks to Ithax only through files, pipes or sockets, and loads no module whose licence conflicts with the engine's.
One check enforces the driver's form: no `ithax` import, a licence file present, imports limited to a recorded list.
The session that lands the check applies it to the #291 SCIP worker and the planned OpenSim worker, or files an issue for each that fails.

The libraries #307 allows are imported only in worker processes: Gmsh in the prepare worker; pycalphad, kawin, Cantera and pyroomacoustics in the run worker; VTK and PyVista in the manager's child process.
Each needs a decision record naming the licence file read (never metadata alone), "-only" or "-or-later", and its bundled code.
When pycalphad is bundled, its `pycalphad/tests/databases/` folder (55 `.tdb` and 7 `.dat` files, some ODbL, some without a licence) is removed and a package test fails if one is present, and the LGPL and GPL texts and source pointers of GMP, MPFR, MPC and FLINT, with the LLVM and zstd notices, go into `packaging/linux/licences.json` and `python-licences`.
When VTK and Cantera are bundled, the third-party notices their wheels omit are added (VTK's 36 libraries; SUNDIALS, HDF5, OpenBLAS).
The adapter:

- sets up the engine's environment in a child shell, never in the service's own environment (OpenFOAM's `etc/bashrc`);
- writes every input file from the model, inside `engine/`;
- runs every engine program in a child process of its own process group, with `workers` threads, checking `cancel` at least once a second (spec 1).
  On cancel, failure or deadline it stops the group (SIGTERM, then SIGKILL after a grace period) and reaps it.
  The research trials' helper `docs/research/trial_children.py` shows the pattern; it is not product code.
- treats a run as failed on any of these, quoting the engine's message in the run issue:
  - a non-zero exit;
  - an error line in the engine's log (CalculiX `*ERROR`, OpenFOAM `FOAM FATAL`, OpenCourant `**ERROR`);
  - a missing final time;
  - non-finite results.

  In the trials OpenCourant printed "NORMAL TERMINATION" and exited 0 after errors and infinite coordinates, so the exit code alone is never trusted.

## Engine installation (Proposed, #308)

Decided by #308 (2026-12-04, option A with conditions).
The environment manager installs an engine on demand, when a model first needs it, never when Ithax is installed; Ithax ships no engine binary.
Work on it may start before the Phase 2 release when release 1.0 does not need the place (#942).
Spec 9 says how an add-on is installed, checked and removed, and M51 builds it.

| Route | Engines | How pinned | Run in this research |
| --- | --- | --- | --- |
| conda-forge through micromamba, user-level | CalculiX 2.24; code\_aster 18.1, the `nompi` build only | Build string and SHA-256 from `repodata.json` | Yes, both |
| PyPI wheel, user-level, on request | Gmsh 4.15.2, SHA-256 pinned, never in the Linux package or the AppImage until a lawyer has read the Blossom terms and the missing third-party texts (#307) | Version and wheel SHA-256 | Yes |
| PyPI wheel in its own environment, user-level | LAMMPS (it needs the mpich wheel and `LD_LIBRARY_PATH` set to its library), Kratos (annex D, only through a separate driver under spec 1's rule, #307), PyRolL and ROSS (spec 7) | Version and wheel SHA-256 | Yes, all four |
| A vendor's signed Ubuntu repository, needs root | OpenFOAM 14 (Foundation) from the Foundation's signed apt repository (signed index, or SHA-256 checked against it); never bundled (#306) | Package version and build; the line and release ("Foundation", "14") and the build recorded in each run's manifest | Yes |
| A pinned `.deb` from the project's GitHub release, needs root | preCICE 3.5 | `.deb` SHA-256 | Yes |
| Source build from a pinned tag, on the user's machine | Elmer 26.2 (878 s in the trial); AdditiveFOAM 2.0 with ExaCA (no prebuilt binary shipped, no tutorial dictionary copied: the adapter writes every dictionary, #306) | Tag, commit and archive SHA-256 | Elmer yes; AdditiveFOAM not run (refused in the research container; the trials workflow's manual job builds it) |
| None yet | SU2 and DAMASK (no route without ParMETIS); `ccx_preCICE` (its Ubuntu 24.04 package lists dependencies that cannot be installed); Yade (until annex F settles its open TCP ports 9000 and 21000) | — | SU2 and Yade ran in the research only through routes not adopted here |
| Not adopted | DWSIM (annex H): neither adopted nor downloaded until the lawyer has read its bundled parts (#307); if then adopted, Ithax detects it at the user's path and only links to its download (#308) | — | Yes, in the research only |

- **A route is confirmed** only once it has run in a trial or a non-gating CI job; any other route is marked "not run", as in the table.
- **No silent root installs.** For a route that needs root (OpenFOAM 14, preCICE), the environment manager shows the exact commands, pins and checksums, and the user runs or approves them.
  User-level routes (conda-forge, PyPI) are preferred where one exists.
- **Source builds** show an estimate of their time and disk space before they start.
- **No ParMETIS**, refused mechanically.
  Its licence allows only non-profit and evaluation use.
  The environment manager refuses any solved environment that contains a `parmetis` package or a binary carrying ParMETIS symbols.
  This covers every PETSc-based install, preCICE's `petsc-dev` and any DAMASK build among them.
  - The MPI build of code\_aster on conda-forge links ParMETIS; its `nompi` build does not, so code\_aster runs on one process.
  - Every conda-forge SU2 8.x build compiles ParMETIS in (`docs/research/spec-6-7-council/licences.md`, F1), so SU2 waits for a ParMETIS-free build.
  - DAMASK waits because it has no verified route; the council found conda-forge's PETSc 3.26 builds depending on `parmetis` (F2).
- **Never installed:** OpenCourant's released package, or any build linking `libhm_reader`, `libh3dwriter` or `libh3dreader`; CI installs none of them either (#309).
  Their Siemens licence grants use only and is silent on redistribution.
- **The licences page** names OpenFOAM, the OpenFOAM Foundation, Scotch and AdditiveFOAM (ORNL), and carries the OPENFOAM trademark acknowledgement, whose wording is verified first; Ithax claims no endorsement (#306).
  It also carries "This product includes Kratos Multi-Physics technology", in any advertising of a Kratos-backed feature too (#307).
- **WSL 2.** Every route is a Linux route, so on Windows these engines run under WSL 2 as on Linux, although Ithax itself runs natively there (#848); a native route is looked at engine by engine when Phase 3 starts.
  None was tried under WSL 2.
  An acceptance row below covers it.
- Option C of #308 (ParMETIS builds after a lawyer's reading) may reopen after the legal review.
  Publishing an Elmer build artefact is a separate annex G question.

## Annexes

Each annex is its own short spec, written when its turn comes, from the notes below.
"Run" means installed and compared with a known answer in this research; licences were read from the engine's own files on the date in its note.

| Annex | Covers | First engine | Then | Licence (as read) | Run | Note |
| --- | --- | --- | --- | --- | --- | --- |
| A | Structural and thermal, with contact and friction; bearing and EHL calculators (#311) | CalculiX 2.24 | code\_aster 18.1 (sequential build) as a cross-check (F18, #122) and for viscoelasticity and metallurgy; ROSS 3.2 for fluid-film bearings and Elmer ReynoldsSolver for films, planned with no milestone (#311) | CalculiX **GPL-2.0-only** (about 1,110 source headers say "version 2"; conda-forge's or-later is wrong); code\_aster GPL-3.0-or-later; ROSS Apache-2.0 | Yes: seven benchmarks; code\_aster equal to CalculiX on one mesh to six digits | `spec-6-annex-a-calculix.md`, `spec-6-annex-a-code-aster.md` |
| B | Fluid flow and coupled heat transfer | OpenFOAM 14, Foundation line only (#306); never bundled | SU2 8.5 for compressible flow and adjoint shape optimisation; it waits for a build without ParMETIS (#308) | OpenFOAM GPL-3.0-or-later; SU2 LGPL-2.1-or-later (the conda recipe's GPL is wrong) | Yes: Poiseuille second order, cavity within 0.0048 of Ghia's u, duct 1.3 % | `spec-6-annex-b-openfoam.md` |
| C | Explicit dynamics and sheet forming | OpenCourant, the maintained fork of OpenRadioss, once both gates of #309 hold: a formal release (v2026.1 or later, pinned by URL and SHA-256) and an open-reader starter that reads Ithax's decks | None adopted; Kratos or MOOSE if OpenCourant stalls | AGPL-3.0-or-later; its released starter needs Siemens's proprietary deck reader, never installed; the open reader built from source crashed on every deck (#309) | Yes: elastic bar on a wall within 0.11 %; copper rod shortening +2.6 % against a code-to-code reference, on one coarse mesh | `spec-6-annex-c-explicit.md` |
| D | Bulk forming with automatic remeshing | Orchestration over annex A or C engines, with Mmg as remesher and field transfer by Kratos (rule 7); PyRolL 3.1, planned for hot groove rolling, not the rolling template's engine (#311) | code\_aster `PROJ_CHAMP` for transfer | Mmg LGPL-3.0-or-later; Kratos BSD-4-Clause, with an advertising clause and no licence file in its wheels, bundling Mmg 5.5.1 (#307: through a driver only); PyRolL BSD-3-Clause | Transfer only: nodal field exact (1.8e-15), closest-point integration-point transfer 0.12 on a field of range 3 | `spec-6-annex-d-remeshing.md`, `spec-7-forming-friction.md` |
| E | Materials and metallurgy | pycalphad 0.12 for equilibria; code\_aster for transformations and hardness | DAMASK 3.1 for crystal plasticity, once it has a verified route without ParMETIS (#308); kawin 0.5 for precipitation, after the annex E benchmarks (#315) | pycalphad MIT (symengine bundles LGPL-3.0-or-later libraries); DAMASK **AGPL-3.0-or-later** | Yes: Fe–C eutectoid 999.69 K at 0.762 wt% C, eutectic 1421.31 K, against 999.68 K and 1421.31 K published | `spec-6-annex-e-materials.md` |
| F | Particles and bulk solids | LAMMPS with its GRANULAR package (#308) | Yade, once its open TCP ports are settled; LIGGGHTS-PUBLIC not adopted (last code commit 2023-04) | LAMMPS **GPL-2.0-only**; Yade, LIGGGHTS GPL-2.0-or-later | Yes: Hertz contact time within 1.8e-8 in all three | `spec-6-annex-f-particles.md` |
| G | Electromagnetics | Elmer 26.2 (source build) | GetDP 3.2 for 2D; openEMS for radio frequency (not run) | Elmer library and its EM, Helmholtz and acoustics modules LGPL-2.1-or-later, nine modules GPL-2.0-or-later; GetDP GPL-2.0-or-later; openEMS GPL-3.0-or-later | Yes: coaxial line capacitance and inductance, Elmer equal to GetDP | `spec-6-annex-g-electromagnetics.md` |
| H | Chemical process flowsheets | None adopted: DWSIM 9.0 waits for the lawyer's reading of its bundled parts (#307) | IDAES 2.13 (to try); Cantera 3.2 for reacting-gas calculations | DWSIM GPL-3.0-or-later, bundling EPL, Artistic-2.0 and unlicensed parts; IDAES BSD-3-Clause-LBNL; Cantera BSD-3-Clause | Yes: DWSIM headless on Linux; Cantera flame temperature 2224.6 K against a computed 2224.25 K | `spec-6-annex-h-flowsheets.md` |
| I | Casting, welding and additive manufacturing; injection-moulding calculators, each once a published worked example is found (#311) | AdditiveFOAM 2.0 with ExaCA 2.0 on OpenFOAM 14 | OpenFOAM 14's `solidificationMelting` model for casting | AdditiveFOAM GPL-3.0-or-later; ExaCA MIT | No: building it was outside this session's permissions; the trials workflow's manual job `additivefoam` builds it | `spec-6-annex-i-manufacturing.md` |

Not adopted, with the reason in the note named:

- MFiX: no licence file, registration-gated, and no licence grants redistribution (`spec-6-annex-f-particles.md`).
- xfemm: the Aladdin licence carried over from FEMM.
- beamWeldFoam, laserbeamFoam and directChillFoam: they need OpenFOAM 6, 10 and 9 (`spec-6-annex-i-manufacturing.md`).
- openInjMoldSim: it needs OpenFOAM 7 and has had no commits since 2021; it waits for annex B's OpenFOAM line and a maintained port (#311).
- Code\_Saturne: source build only.
- CFDEMcoupling-PUBLIC: it is held at OpenFOAM 6.

Shared services: Gmsh GPL-2.0-or-later with a linking exception, recorded as a `LicenseRef` (`LICENSE.txt` of the 4.15.2 wheel; Blossom and TetGen/BR, compiled in with "for use in Gmsh" terms, are for the lawyer, #307; Gmsh's exception covers Netgen, METIS, OpenCASCADE and ParaView only, not MED, PETSc or Blossom, and TetGen/BR is relicensed under Gmsh's terms in `CREDITS.txt`, a lower-risk confirmation); preCICE LGPL-3.0-only; VTK BSD-3-Clause; vtk.js BSD-3-Clause (its `spark-md5` taken under MIT).

## Deferred domains (#311)

| Domain | Candidates | Benchmark to use | Note |
| --- | --- | --- | --- |
| Acoustics and vibro-acoustics | pyroomacoustics 0.10 (MIT), Elmer HelmholtzSolve (LGPL-2.1-or-later module), openCFS (MIT; not run) | Rigid cavity modes against the closed form (FreeFEM reproduced them within 6.4e-7 as a research reference). pyroomacoustics has no known-answer benchmark yet: it was 17.5 % to 46.9 % off Sabine and Eyring, whose diffuse-field assumption its rectangular room does not meet | `spec-7-unresearched-domains.md` |

No licence is accepted by this list; each is recorded when an annex adopts its engine.

## Annex D: what is built (Open)

Annex D's build is the orchestration, not a solver (rule 7):

1. Detect distortion from engine output (quality, the stable time step, negative volumes).
2. Rebuild the boundary, keeping region names.
3. Remesh with Mmg.
4. Transfer state through an engine.
5. Restart the forming engine from initial-state cards (CalculiX `*INITIAL CONDITIONS`, OpenCourant `/INIBRI`).
6. Check mass, volume and the force jump at restart.

Field transfer changes the answer: in the trial, two transfer methods of one engine differed by a factor of 28.8 in maximum error (3.460 against 0.1203), with means of 0.0895 and 0.0405; the least-squares run printed 52 warnings, so it was a failed default configuration as much as a different method, and nodal transfer was exact in both.
So Ithax code never transfers a field itself (rule 7): each method is gated by the annex's transfer benchmark (a linear nodal field to round-off, a linear integration-point field within a stated bound, the upset force within 1 % across a remesh), and a method that fails is refused.
The loop has been stable since Cheng (1988, doi:10.1002/nme.1620260102); Perić et al. (1996, doi:10.1016/S0045-7825(96)01070-5) show what transfer loses.

## Reference case: the rolling mill (Proposed, #315)

The owner's prototype, PhysicRollModel (commit `b531427`, Apache-2.0), screens stress marks on a four-high cold mill (`spec-6-rolling-mill-case.md`).
It is reference material: its code is not copied, and most of its numerical parts are solvers Ithax may not write.

- **What it validates.**
  - Against Shao et al. (2015, AA5052, three passes), its roll force is within −8.8 % to +6.5 % of measured, and its forward slip +28 % to +54 %, with nothing fitted.
  - Its benchmark harness records 211 values in 34 cases.
    72 have no published value; of the 139 that can be compared, 11 are within 0.9 to 1.1.
  - Its smoke run and literature rerun reproduce its committed results.
    120 core physics tests passed; the full suite did not finish within an hour (`spec-6-trials/rolling-mill/output.txt`).
  - It has no plant data.
    Its own status is "screening result, not plant validated".
- **What it does not validate:**
  - steel, tandem mills and six-high mills;
  - heat partition, spray coefficients and contact conductance, all of which are supplied;
  - the friction–speed closure, a placeholder;
  - the foil bites, which are order of magnitude only.
- **In Ithax:** a "single-stand cold rolling pass" template for engineers, modelled on the prototype's case (#315).
  It states its scope: cold flat rolling, Coulomb friction, one stand, no coil winding.
  Until #312 is decided it ships no third-party flow-stress table, and the user enters the values.
  - Its first form (M37) is spec 7's Rolling calculators: force, torque, slip, contact length, the flattened roll, and the margins to the mill's limits.
    Each cites a formula and a published worked example.
    The roll-bite inlet film waits for an example that reproduces (`m37-machine-parts.md`).
  - Its Standard form (P3-5) is a 2D plane-strain bite and an axisymmetric roll heat model with spray convection on named regions, both on annex A, and the roll stack as beams with contact (annex A).
  - Stand chatter and stand dynamics are a spec 5 physical system.
    The prototype's 6 × 6 chatter matrix is not a calculator: dense linear algebra goes to an engine (rule 7).
  - Scenarios vary reduction, speed, tension and friction.
  - Studies run spec 5's sweeps and Sobol sensitivity.
  - Optimisation chooses intermediate gauges to minimise peak force, or trades throughput against the chatter margin with NSGA-II.
- **For students and the outside testers (#126):** annex A's first template is a part from STEP (a bracket or the plate with a hole), not the mill.
- **What spec 6 takes from it:**
  - profiles across the width and spectra as results;
  - the forming fields of the adapter contract;
  - region names such as `bite_arc`, `strip_entry` and `spray_zone_<n>`.

  Two of its product ideas, measured observations kept beside a run and separate assessment axes (applicability, numerical verification, qualification), would touch `/v1`.
  They are a follow-up for the owner, not proposed here.

## Service, MCP and interface (Proposed, #314)

Every Phase 3 feature has a thin `/v1` route, and an MCP tool with a parity test where #314 allows one (C6): geometry rebuild, regions (list, evaluate), the prepare job (`POST /v1/projects/{pid}/prepare`), materials, the estimate, and the field index and probe.
The interface's screens are left to each milestone's design step.
Picking a face in the viewer to create a `pick` region needs a trial before the geometry milestone.

## Benchmarks (Proposed per annex)

Pass rules come from the trials.
Each value was produced by the engine named, as its note records it.
"Known answer" is the value the rule compares with.

| Annex | Case | Known answer | Pass rule (proposed) | Trial |
| --- | --- | --- | --- | --- |
| A | Cantilever beam under end load, from STEP | Timoshenko deflection 0.191933 mm | Within 1.5 % (the converged mesh is −0.68 %, from the model's form; code\_aster's hex20 5 mm mesh was −1.04 %) | −0.76 % |
| A | Plate with a circular hole in tension | Heywood Kt 3.1488 | Within 1 % | +0.39 % |
| A | Simply supported beam, first natural frequency | Shear-corrected 583.885 Hz (Euler–Bernoulli 586.333 Hz) | Within 1 % | −0.04 % |
| A | Pinned column under axial load | Shear-corrected Euler load 42,909.5 N (Euler 43,179.5 N) | Within 1 % | −0.21 % |
| A | Heated bar with fixed ends | E·α·ΔT = −252 MPa | Within 0.01 % | −0.004 % (the offset is not explained) |
| A | Cooling fin | Closed-form tip temperature 45.9098 K above ambient | Within 0.1 % | +0.025 % |
| A | Cylinder on a flat, plane strain | Hertz peak pressure and half-width for the reaction force the run reports | Peak pressure within 3 %, half-width within 10 % | −1.66 %; half-width within 4.8 % |
| B | Plane Poiseuille flow | Pressure drop 12μŪL/h² | Within 1 % on 20 cells across | −0.50 % |
| B | Lid-driven cavity, Re = 100 | Ghia, Ghia and Shin (1982) Table I, u on the vertical centreline, from a public transcription until the paper is read | Within 0.01 of the lid speed at the 15 interior points on 64 × 64; an agreement check, not a convergence check | 0.0048 |
| B | Square duct, OpenFOAM, Gmsh hexahedral mesh | f·Re = 56.91 (Shah and London) | Within 2 % | 1.3 % |
| C | Elastic bar on a rigid wall | ρcVA force, contact time 2L/c | Within 1 % | +0.02 %, +0.11 % |
| C | Perfectly plastic copper rod at 227 m/s | 13.11 mm shortening (a code-to-code reference, Abaqus benchmark 1.3.10) | Within 5 %, on a mesh that also passes at twice the density | +2.56 % on one coarse mesh; the finer mesh failed (negative volumes) |
| D | Field transfer after a remesh | A linear nodal field | To round-off | 1.8e-15 |
| D | Frictionless upsetting of a cylinder | Exact force | The same force before and after a remesh, within 1 % | Not run |
| E | Fe–C metastable eutectoid and eutectic | Hallstedt (2010) 999.68 K at 0.76 wt% C, 1421.31 K; measured eutectoid 1000.8 ± 0.4 K | Within 0.5 K of the assessment and 2 K of the measurement | 999.69 K at 0.762 wt% C, 1421.31 K |
| E | End-quench test | A published hardness profile for a steel whose composition and curve may be reproduced | Open: no openly licensed curve found yet | — |
| F | Hertz normal impact, sphere on sphere and on a wall | Hertz contact time, exact form with gamma functions (not the 2.87 approximation, which is 6e-4 off) | Relative 1e-6 at a time step of t_c/5000 | −1.80e-8, −1.04e-8 |
| G | Coaxial line, 2D, first-order triangles, h = 0.125 mm | Closed-form C′ and L′ | C′ within 1e-4, L′ within 1e-3 | +9.69e-6, −3.86e-4 |
| H | Water at 1 atm, flash | Boiling point 373.124 K | Within 0.01 K | 373.1243 K |
| H | Heater, water | Outlet temperature 323.924 K for the heat input (IAPWS-95, through CoolProp) | Within 0.01 K | 323.9281 K |

Spec 6 0.2's annex C benchmark, a Taylor test with a published final length, stays the aim.
The copper rod is its stand-in until the paper's numbers are read.
The end-quench row stays open until spec 7's data research finds a curve.
Published engineering benchmark sets, such as NAFEMS's, are added per annex where their licence allows.

## Research before building

Done in this research (notes `docs/research/spec-6-*.md`):
- the geometry layer, meshing, mesh and result formats, the viewer and estimation;
- for every annex, the install, input format, benchmarks, licence and bundled code.

Still to do, each before its own annex spec:

- **#122, structures end to end.** code\_aster from a STEP file; a CalculiX result through the Ithax `.frd` reader into VTU and vtk.js in the Tauri shell.
- **Interface study per annex.** How PrePoMax, FreeCAD FEM and others guide setup.
  Annex A's is in its note; the others are not done.
- **Annex C:**
  - the gates of #309, checked when annex C starts: a formal OpenCourant release pinned by URL and SHA-256 (AGPL-3.0-or-later, `process`), its upkeep re-read; a starter built with the open deck reader that reads the decks Ithax writes; `readelf -d` on starter and engine shows no Siemens library; H3D output off, results through `anim_to_vtk` and `th_to_csv`; every `extlib` component the build fetches with its licence read, any Siemens-licensed one stopping the build.
    Ithax does not repair the open reader.
    If the gates do not hold when annex C would be scheduled, a new owner decision chooses a fallback (MOOSE, or Kratos through a driver);
  - a Taylor test with a measured final length, from the paper's numbers.
- **Annex D:**
  - a forming run with a remesh in the loop;
  - code\_aster `PROJ_CHAMP`.
- **Annex E:**
  - an end-quench curve that may be reproduced;
  - Fe–C with the Naraghi (2014) database once its magnetic model reads as published.
- **Annex G:** openEMS on a waveguide cut-off case.
- **Annex H:** IDAES on a flash or heater case.
- **Annex I:** AdditiveFOAM and ExaCA in the trials workflow.
- **Thread scaling** of every engine on an idle machine, and the estimator on tier-capped machines (B3, Phase 3a).
- **WebGL** in Tauri's WebKitGTK window and under WSL 2; engines installed under WSL 2.
- **Face picking** in the viewer.

## Owner decisions

Ten blocking questions, each filed as an "Owner decision" GitHub issue on 2026-12-03 with its options, a recommended default and the date the default applies (2026-12-05).
The options are in each issue; the default is the first.
The owner delegated these decisions to a judge; every row gives its verdict, which the owner may overrule.
The verdicts are not legal advice; each stays subject to the lawyer's review before the first public release (F4).
Each verdict is recorded in `docs/research/spec-6-7-owner-decisions.md` until the decision records of #244 exist.

| # | Question | Recommended default | Blocks | Issue |
| --- | --- | --- | --- | --- |
| Q1 | One OpenFOAM line or two | **Decided 2026-12-04 (A with conditions):** Foundation 14 only, never bundled, from the Foundation's signed apt repository; coupling with OpenFOAM stays Open; AdditiveFOAM built on the user's machine; the licences page names OpenFOAM, the Foundation, Scotch and AdditiveFOAM, with the trademark acknowledgement | Annexes B and I; coupling | #306 |
| Q2 | Where engine code may run, and which libraries are imported | **Decided 2026-12-04 (A with changes):** spec 1's rule defines a separate process (the engine's own program, or a separately licensed driver) with a check; Gmsh, pycalphad, kawin, VTK, PyVista, Cantera and pyroomacoustics in worker processes, each with a decision record; Gmsh on request from PyPI, never bundled until the lawyer reads Blossom; Kratos through a driver; DWSIM not adopted | Geometry, meshing, results; annexes D, E, H | #307 |
| Q3 | Engine choices and installation | **Decided 2026-12-04 (A with conditions):** the "Engine installation" section as revised; no ParMETIS, refused mechanically; no silent root installs; engines on demand; a route is confirmed only once it has run | Environment manager; annexes A, B, F, G, H | #308 |
| Q4 | Annex C on OpenCourant, whose released starter needs a proprietary reader | **Decided 2026-12-04 (A):** no released OpenCourant package through Ithax; annex C starts only when a formal release and an open-reader starter that reads Ithax's decks both exist | Annex C | #309 |
| Q5 | Guide rule 7 for physics: field transfer, scalar root finding in calculators, weak-form engines | **Decided 2026-12-04 (A, stricter text):** rule 7 rewritten in the build guide: one bracketing SciPy root finder through one helper for an implicit formula in one unknown; field transfer only by an engine or one named library routine, gated by a transfer benchmark; weak-form engines research only | Annex D; rolling calculators | #310 |
| Q6 | New domains placed in annexes | **Decided 2026-12-04 (a variant of C):** no annex J; acoustics deferred ("Deferred domains"); bearing and EHL calculators in annex A; the roll-bite film in spec 7's Rolling group; ROSS and Elmer ReynoldsSolver planned with no milestone; PyRolL a planned hot-rolling engine under annex D, not the rolling template's; injection moulding in annex I, calculators only, each once a worked example is found | Spec 0's annex list stays A to I | #311 |
| Q7 | Licences for material data and standards | **Decided 2026-12-04 (A, narrowed):** CC0, CC BY 4.0, ODbL 1.0 with DbCL 1.0, NIST non-SRD; CC BY-SA not admitted until a template needs it; NIST SRD, self-use, unread terms and paywalled tables refused; calculators re-derive formulas, copy no table, and claim no compliance with a standard | Material library; annex E; machine-element calculators | #312 |
| Q8 | The physics model file, the prepare step and the adapter contract | **Decided 2026-12-04 (A with conditions):** prepare runs before the run as a manager-owned job; no sixth adapter method; fidelity stays `run.fidelity`; the conditions are in the sections named | Every physics milestone | #313 |
| Q9 | Result format and the viewer's `/v1` routes | **Decided 2026-12-04 (a variant of A):** VTU in SI; fields in `runs/<rid>/fields/`; the array route under `fields/arrays/`; MCP tools for the index and probe only | Results and viewer | #314 |
| Q10 | Phase 3 milestones and order | **Decided 2026-12-04 (a variant of A):** placeholders P3-1 rolling calculators and the Sketch rolling template (after #234 item 6 and M26); P3-2 geometry, regions, meshing and the prepare step; P3-3 annex A with a student template; P3-4 results and viewer, with profiles, signals and spectra; P3-5 rolling at Standard; then an unordered backlog: annexes B to I, spec 5's Phase 3 items (the multibody preview among them), precipitation after annex E, the deferred domains. No Phase 3 milestone starts before M29 closes. **Changed 2026-12-25 (#942):** the guide's M37 and M45 to M47 replace P3-1 to P3-4, and they may start before M29 closes | Phase 3's milestone table | #315 |

## Acceptance tests

The milestones are the build guide's, approved by the owner (#942).
M37 was P3-1, M45 holds P3-2 and the first of annex A's benchmarks from P3-3 (M47 and M48 hold the rest), M46 holds the STEP import and the viewer of P3-4, and P3-5 waits on #941 with the profiles and spectra of P3-4 (`docs/decisions/2026-12-25-every-domain-planned.md`).

- [x] (M37) Each rolling calculator reproduces a published worked example.
  An implicit one names its unknown and its bracket, and reports no sign change as an issue (rule 7).
  Evidence, in `tests/calculators/test_rolling.py`: `test_the_cold_pass_of_the_course`, `test_the_flattened_rolls_of_the_paper` and `test_the_neutral_point_of_the_lecture`.
  None is implicit: the flattened radius is a closed form.
- [ ] (#993, after M26) The Sketch rolling template runs a single-stand cold flat pass, its what-ifs and a pass-schedule optimisation, and states its scope: cold flat rolling, Coulomb friction, one stand, no coil winding.
  It ships no third-party flow-stress table until #312 is decided; the user enters the values.

- [ ] (M46) A STEP part is imported, regions named, meshed and viewed without leaving the app.
- [ ] (M45) Region names survive a remesh at a different size and a change of a shape parameter.
- [ ] (M45) A region rule that matches nothing, the wrong dimension, or several entities where one is needed is E450 or E451.
  A support and a load on the same motion is E452.
- [ ] (M45) The cache key covers what it says: a test mutates every leaf of `geometry`, `regions` and `mesh` after resolution in turn (a literal dimension, a region rule, a local size override), and each changes the key; so do the fidelity level, a referenced parameter, an imported file's content and the Gmsh version.
  A change outside those sections (a probe, a metric, an unreferenced parameter) leaves it unchanged.
  The same model prepared at Sketch, then Standard, gives two cache entries.
- [ ] (M45) The prepare step runs in a worker process.
  A cancel during meshing leaves no process behind, and no run is created.
- [ ] (M45) A region whose id is 64 characters long meshes and keeps its region group through CalculiX and code\_aster, shortened by the hashed rule where the engine's limit is lower, and its results map back to the id.
  Two such regions that would share a shortened name are refused (E457).
- [ ] (M45) A mesh with an inverted element is E455; a minimum SICN below 0.1 gives W463.
- [ ] (M45) The estimator's predicted peak memory is between 0.5 and 2 times the measured value for each annex A benchmark run of at least 10,000 equations: the cantilever and the plate at their two finest meshes, with each constant set fitted on the other benchmark.
  Measured on 4 cores in an 8 GiB control group, M10's proxy for the low tier.
- [ ] (M45) A run whose predicted memory, times 1.5, exceeds `run_memory_limit_bytes` is not created (E456), from 10,000 equations; predicted time only warns (W461).
- [ ] (M45) A static model with no supports is refused before the run (E454).
- [ ] (M48) The Hertz benchmark, held by symmetry and a prescribed displacement, passes the check of supports.
- [ ] (M45) A material missing a required property is E453.
  A physics entry the engine does not support is E457.
- [ ] (M45) A displacement beyond the sanity bound gives W460.
- [ ] (M45) Cancelling a running engine stops and reaps its process group within spec 1's deadline, and writes no fields.
- [ ] (M45) The `.frd` reader agrees with the `.dat` values to six significant digits on the milestone's annex A benchmarks, and again in M47 and M48 on theirs.
- [ ] (M45) Annex A's cantilever, built from its dimensions, and its plate with a hole pass their rules.
- [ ] (M46) The cantilever passes its rule again from a STEP file.
- [ ] (M47) Annex A's first frequency, column, heated bar and cooling fin pass their rules.
- [ ] (M48) Annex A's cylinder on a flat passes its rule.
- [ ] (M45) The licences page lists every engine the environment manager installed, with the licence of its decision record (which names the file read, since a package's own files may hold only its recipe's licence), and the third-party notices the wheels omit (Gmsh's contrib code, VTK's third parties).
- [ ] (M45) An environment containing ParMETIS is refused, and the package check finds no ParMETIS symbol in an installed library.
- [ ] (M46) The field routes return the index, the surface (decimated to 200,000 triangles and 16 MB), an array at one time in the surface's point order, and a probe; an unknown run, array or time is 404; a run not `done` is E188; the index and probe have MCP tools with parity tests, and their shapes are in `tests/compat/api/v1/`.
- [ ] (M46) A region whose id is 64 characters long has its 71-character `region_<id>` array written, listed in the index and served by the array route.
  A 72-character array name, or any name outside both array grammars, is 404.
- [ ] (M46) A transient result with two overlapping regions round-trips through PyVista with the right member counts and summed cell volume.
- [ ] (M46) WebGL renders the viewer in the Tauri shell on Linux and under WSL 2.
- [ ] (M45, owner) The Linux package, or the AppImage, installs annex A's engine and runs a Sketch template under WSL 2 on Windows.
- [ ] (P3-5) Width profiles, time signals and spectra are served and plotted as well as 3D fields.
- [ ] (P3-5) The rolling template's Standard level runs: a 2D bite and roll heat on annex A, chatter and stand dynamics on spec 5's physical adapter.
- [ ] (each annex) The annex's benchmarks pass, and every Sketch-level template runs on the low-tier proxy.

The order "each annex passes its benchmarks before the next annex's work starts" is a milestone rule in the build guide (#315), not a test here.

## Changes in this version

2026-12-27, version 0.5, M35 closed (#901):

- 2026-12-25, owner decision (#848; `docs/decisions/2026-12-25-native-windows.md`): "WSL 2" says that the physics engines stay on WSL 2 on Windows for now, while Ithax itself runs natively.
- 2026-12-25 (expert council, `docs/research/council-2026-12-25/README.md`, PHY-1, PHY-2): "Fidelity ladder" refuses linear tetrahedra for solids and proposes a mesh check before a result is called Standard.
  The council's other physics points are on #322, for the owner's order of Phase 3 (#315).
- 2026-12-25, owner decision (#942; `docs/decisions/2026-12-25-new-domains-start-now.md`): the guide's milestones replace #315's placeholders, and M51 may start before the Phase 2 release.
- 2026-12-25, the expert council's second round (`docs/decisions/2026-12-25-every-domain-planned.md`): the acceptance rows name the build guide's milestones in place of #315's placeholders; "Engine installation" points to spec 9.

2026-12-26, version 0.4, M37 closed (#992):

- 2026-12-26, M37 closed (#992): the acceptance row of the rolling calculators names its tests.
- 2026-12-25, M37 (#987; `docs/decisions/2026-12-25-m37-calculators.md`): the first form of the rolling case has the flattened roll and not the inlet film; the Sketch rolling template's row is #993's, after M26.

2026-12-04, review of #319, a reading (not an owner decision): "Generated names" gives each name built from a spec 1 identifier (`r_<id>`, `region_<id>`) its own grammar and limit, at most 66 and 71 characters.
The array route accepts exactly those grammars, an engine with a shorter limit gets a hashed name derived from the id, and two acceptance rows use a 64-character region id.

2026-12-04, owner decisions by the owner's delegated judge, applied in version 0.3 (#121); each has its decision record under `docs/decisions/`, and `docs/research/spec-6-7-owner-decisions.md` keeps the research record:

- #306: Foundation 14 only, never bundled; the line, release and build in each manifest; the licences page's names and trademark acknowledgement; `docs/decisions/2026-12-04-openfoam-line.md`.
- #307: spec 1's rule defines a separate process and a driver; the libraries imported in worker processes with their records; Gmsh on request, never bundled until the lawyer reads Blossom; pycalphad's bundled databases removed; Kratos through a driver; DWSIM not adopted; `docs/decisions/2026-12-04-physics-library-imports.md`.
- #309: annex C's two gates; no OpenCourant package or Siemens library installed; `docs/decisions/2026-12-04-annex-c-opencourant.md`.
- #312: material data's licence classes narrowed; spec 7's record and attribution rules; `docs/decisions/2026-12-04-material-data-licences.md`.
- #313: the prepare step as a manager-owned job with one route; its cache keyed by one canonical document of the resolved `geometry`, `regions` and `mesh` sections with the fidelity preset, external file hashes and mesher and engine versions, defined on review of this PR as a correction to the judge's condition, with an acceptance row that mutates every leaf; `mesh` holds overrides only; E455 for inverted elements and W463 below 0.1; E456 on memory times 1.5 from 10,000 equations; W459 removed; compat fixtures; `docs/decisions/2026-12-04-physics-model-file-prepare.md`.
- #314: fields in SI under `runs/<rid>/fields/`; routes under `/v1/runs/{rid}/`, the array route at `fields/arrays/`; the binary and JSON contracts; MCP tools for the index and probe only; a round-trip test before the text binds; `docs/decisions/2026-12-04-physics-result-format.md`.

- #308: engine installation on demand, no silent root installs, ParMETIS refused mechanically, routes marked run or not run, Yade and DWSIM conditions; corrections to the SU2, DAMASK, MFiX, preCICE, LAMMPS and Kratos lines; `docs/decisions/2026-12-04-physics-engine-installation.md`.
- #310: rule 7 rewritten in the build guide; annex D's build is the orchestration, with a transfer benchmark gate per method; the factor between the trial's transfer methods corrected to 28.8; `docs/decisions/2026-12-04-rule-7-physics.md`.
- #311: no annex J; a "Deferred domains" list for acoustics; bearing and EHL calculators in annex A; PyRolL a planned hot-rolling engine under annex D; injection moulding as calculators in annex I; `docs/decisions/2026-12-04-physics-new-domains.md`.
- #315: placeholder milestones P3-1 to P3-5 and a backlog; the rolling template's scope and data conditions; spec 5's Phase 3 items in the backlog; `docs/decisions/2026-12-04-phase-3-milestones.md`.

2026-12-03, version 0.3, spec 6 and 7 research session and council (#121):

- Detailed sections from the research notes `docs/research/spec-6-*.md` and their trials, each Proposed or Open:
  - the shared services with versions, licences and invocation;
  - the prepare step, with its worker, cache and the `ithax.geometry` package;
  - geometry and named regions as rules with the `r_<id>` prefix;
  - meshing on Gmsh;
  - the model file framework for physics domains, with E450 to E458 and W460 to W463 and the rigid-body check;
  - the list of spec 1 edits;
  - results and viewer, with `Results.fields` and `provenance` and the field routes;
  - the resource estimator with CalculiX constants;
  - coupling, kept Open;
  - the fidelity ladder as mesh presets;
  - the adapter contract's fields;
  - engine installation, with no ParMETIS builds;
  - annex D as orchestration;
  - service, MCP and interface.
- Annex table revised from the trials:
  - CalculiX GPL-2.0-only (was "only vs or-later unverified"); code\_aster sequential build;
  - OpenFOAM Foundation 14; SU2 LGPL-2.1-or-later;
  - OpenCourant for annex C, with its proprietary reader;
  - LAMMPS first for annex F; MFiX and LIGGGHTS-PUBLIC not adopted;
  - no ParMETIS: code\_aster `nompi` only, and SU2 and DAMASK without an install route until built without it;
  - Elmer and GetDP for annex G; DWSIM installed by the user;
  - DAMASK AGPL-3.0-or-later (was AGPL-3.0);
  - AdditiveFOAM on OpenFOAM 14;
  - lubrication, rolling and injection moulding placed, and acoustics deferred (#311).
- Benchmarks with pass rules from the trials.
  New rows: the fin, Hertz contact, duct, elastic bar, copper rod, field transfer, particles, coaxial line and flowsheets.
  Frequency and buckling now gate on the shear-corrected values.
  Annex C keeps a Taylor test as its aim.
- The rolling-mill reference case (`spec-6-rolling-mill-case.md`), with a student-facing first template in annex A.
- Spec 5's Phase 3 items stay in spec 5; only the multibody preview uses this viewer.
- Ten owner decisions with what each blocks; acceptance rows tagged with placeholder milestones.
- The council's findings and their disposition: `docs/research/spec-6-7-council.md`.
