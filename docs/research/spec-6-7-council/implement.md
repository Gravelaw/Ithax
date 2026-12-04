# Specs 6 and 7 v0.3 council: implementability review

- **Lens:** could a Phase 3 coding session build each section as written, without guessing, against spec 1, spec 3, spec 5 v0.3 and the code in `src/ithax/`?
- **Commit reviewed:** `0c7ced9` (branch `specs/spec-6-7-v0.3`), read with `git show 0c7ced9:docs/specs/6-physics-platform.md` and `...:7-physics-catalogue.md`. Line numbers below are those files' lines at that commit.
- **How I checked:** read both drafts in full; spec 1 "Validation", "Top-level keys", "Metric names", "Validation issues", "Engine adapter interface", "Division of labour", "Run folder and results"; spec 3 "Hardware tiers", "Run queue" and the settings routes; spec 5 v0.3 "New engine adapters", "Model file for the new domains" and its issue codes; the build guide's rules 5 and 7, "Known gaps" and the milestone table; `src/ithax/engines/adapter.py`, `src/ithax/runs/manager.py`, `src/ithax/model/loading.py`, `src/ithax/service/run_settings.py`; the research notes `spec-6-gmsh.md`, `spec-6-geometry.md`, `spec-6-mesh-result-formats.md`, `spec-6-estimation.md`, `spec-6-annex-a-calculix.md` and the Hertz trial deck. Issue codes in the code were listed with `grep -rnoE "\b[EW][0-9]{3}\b" src/ithax` (no `.pyc`). Not legal advice; licences are outside this lens.
- No repository file other than this report was changed.

Short answer: the five adapter methods can stay, and the issue-code numbers do not collide. But the draft never says **where meshing happens** relative to spec 1's run sequence, and four codes (E450 to E452, E455, E456) and the mesh's place in the run folder all depend on that answer. The model-file table reuses the key `constraints` for two things, names spec 7 entries by ids that do not exist, and has no per-domain table. These would make a build session guess. The draft's marks are mostly right to say Proposed, but no section is buildable as Specified even after the owner defaults apply on 2026-12-06. Seven blocking findings, eleven should-fix, six notes.

## What checks out

- **Issue codes do not collide.** The code uses E100 to E196, E300/E399 and W200 to W220 only. Spec 5 uses E401 to E431 inside its E400 to E449 range (`5-systems-and-design.md:67-83`). No spec or source file uses E450 to E499 or W460.
- **The five methods are enough** for a process-invoked engine: `translate` writes the deck into `engine/`, `run` starts the engine as a child process and polls `cancel`, `collect` reads its output. Spec 1 already says a worker "is not a daemon, so an adapter may start its own processes", and a terminated worker is ended with every process it started, found through `/proc` (`1-model-format.md:442`, `:448`). An engine that ignores cancel is therefore still stopped within spec 1's 5 s plus 2 s.
- **E173 for physics fidelities** is the right code, and spec 1 already leaves the ladder to spec 6 (`1-model-format.md:170`).
- **The memory limit already covers engine children.** Spec 1's E192 compares the resident memory "of the worker and every process it started" (`1-model-format.md:447`). So a CalculiX child that exceeds the limit is caught even if the estimator is wrong.
- **`run_memory_limit_bytes` exists** as spec 3 and the code name it (`3-desktop-app.md:106`, `:140`; `src/ithax/service/run_settings.py:8`), so E456's comparison has a real setting to read.
- **"Data only, no deck text"** (`6:74`) matches spec 5's rule and lets adapter tests check every keyword against the engine's manual.
- **Capabilities additions are additive** to the frozen dataclass, with defaults, except `parallel_modes` (F10).
- **Remesh keeps names** is backed by a trial, and its acceptance row (`6:270`) can be tested as written.

## Findings

### F1. Where meshing happens is not stated, and three spec 1 rules make every placement conflict

- **Severity:** blocking
- **Location:** spec 6 "Meshing" (`6:51-52`), "Resource estimator / Use" (`6:114`), "Fidelity ladder" (`6:133`), issue codes E455 and E456 (`6:89-90`).
- **Problem:** the estimator needs the mesh size n before a run is created ("Before a run, ... the run is not started (E456)"). E455 needs a mesh. But the mesh is "kept in the run folder" (`6:52`), and a run folder exists only after every pre-run check has passed. Each of the three possible places for meshing breaks a rule:
  1. **Before the run, in the service process (in `validate` or the loader).** Spec 1's pre-run checks run in the driving process, which is the service (`1:439`, `1:442`). But Gmsh "keeps one global model per process" and must run in a meshing worker (`spec-6-gmsh.md:15`, `:33`), while `max_concurrent_runs` allows up to 64 runs at once (`3-desktop-app.md`, "Run queue"). There is also no run folder yet to keep the mesh in.
  2. **In `translate`.** `translate` runs in the driving process too, and spec 1 has no cancel and no time limit for it (the limit counts from `started`, `1:447`). A slow mesh would block the service thread and could not be cancelled. The run folder already exists here, so E455 and E456 would fail a created run instead of refusing it. That contradicts "never starts a run it expects to fail" (`6:133`) and the acceptance row "is not started (E456)" (`6:273`).
  3. **In `run` (the worker).** Cancel and limits work there. But E456 then comes after `started`, and the estimate cannot refuse anything.
- **Evidence:** `1-model-format.md:439` ("Any error refuses the run: no `run_id` is issued and no folder is created"), `:442`, `:447`; `src/ithax/runs/manager.py:7-8` (step 1 is `validate` plus E173, then `translate`); `spec-6-gmsh.md:15`, `:33`.
- **Fix:** add a named pre-run step to spec 1's sequence, for example "prepare". It builds the geometry, evaluates the regions, meshes and estimates, in a spawned meshing worker with spec 1's cancel and a time limit of its own. It runs after `validate` and E173 and before the run folder is created. It writes the mesh to a project-level cache keyed by the SHA-256 of the geometry, region and mesh inputs, and the manager copies the mesh into the run folder when it creates the folder. Make E450 to E452, E455 and E456 that step's codes, refused like E172 (no run created; `POST .../runs` 422). Then state the extra spec 1 edits ("Where each method runs", "Before a run exists") in spec 6's "Changes".

### F2. The geometry, mesh, estimate and results "passes" are not spec 1 passes, and nothing says when each runs

- **Severity:** blocking
- **Location:** spec 6 issue-code table, "Pass" column (`6:82-92`).
- **Problem:** spec 1's passes are `schema`, `meaning`, `run`, `service`, `mcp` and `template`. Spec 5 added `calculator`, `study` and `load`. Spec 6 adds `geometry`, `mesh`, `estimate` and `results` but does not say:
  - which component raises each code;
  - whether `POST .../validate` (the interface's live check) returns geometry codes, which would mean spawning a Gmsh worker on every edit;
  - whether a geometry error stops the meaning pass;
  - whether E454 and E457 can be `meaning` codes at all. E454 needs to know which bodies each constrained face belongs to, which is geometry (F6). E457 needs the chosen adapter's `Capabilities`, but the model layer reaches the engines only through the lazy registry used for E102 (`src/ithax/model/loading.py:30-36`).

  `geometry` codes are also called "model-layer codes" (`6:80`), yet they need Gmsh, which cannot live in `ithax.model` under "model < engines".
- **Evidence:** `1-model-format.md` "Validation issues" (the pass column); `5-systems-and-design.md:79-83`; `6:80`.
- **Fix:** add a short "When each pass runs" list:
  - `geometry` and `mesh` run in the F1 prepare step, and in `POST .../validate` only on request (a new flag, or a separate route);
  - `estimate` runs in the prepare step;
  - `results` is `collect`'s;
  - E457 runs in the loader through the same `engines` argument as E102, or moves to the adapter's `validate` as an E3xx code;
  - E454 moves to `geometry`.

  Name the package that holds geometry, regions and meshing (for example `ithax.geometry`, a peer of `ithax.engines` above `model`). Add it to the layer row of `CLAUDE.md`'s rule table and to M17's import-linter contract.

### F3. The model file uses `constraints` for two different things

- **Severity:** blocking
- **Location:** "Model file for physics domains" table, rows `loads`, `constraints` (`6:69`) and `experiments`, `objectives`, `constraints` (`6:72`).
- **Problem:** row 69 makes `constraints` the supports bound to regions (a fixed face). Row 72 keeps spec 5's `constraints`, `{id, metric, op, value}` on a metric. One top-level key cannot hold both. The schema, `load_document` and spec 3's edit operations all address it by that name.
- **Evidence:** `6:69`, `6:72`; spec 1 "Top-level keys" (`constraints` is `{id, metric, op, value}` for `process`); spec 5 `5-systems-and-design.md:52` (as `process`).
- **Fix:** rename the supports. Use `supports`, or `boundary_conditions` holding both loads and supports with a `kind`. Keep `constraints` as spec 5 has it.

### F4. Spec 7 entries have no ids, so `physics`, E457, `Capabilities.catalogue` and spec 7's first acceptance row have nothing to name

- **Severity:** blocking
- **Location:** spec 6 `physics` (`6:68`), `Capabilities.catalogue` (`6:139`), E457 (`6:91`); spec 7, every table, and its acceptance row 1 (`7:222`).
- **Problem:** spec 6 says `physics` is "a list of spec 7 catalogue entries by id", and that the adapter lists "the spec 7 entry ids". Spec 7's rows have only an "Effect" text, such as "Gravity, inertia, centrifugal force". Some rows bundle three effects, and some rows name two engines.
- **Evidence:** `7:19-171`: no id column; `6:68`, `6:139`.
- **Fix:** give spec 7 an `Id` column of identifiers that follow spec 1's pattern (for example `gravity`, `point_load`, `pressure`, `bolt_pretension`), one effect per id where an engine supports them separately. Say that an id never changes once a model file can name it, since a model that loads keeps loading (`tests/compat/`). Then E457 and `Capabilities.catalogue` can be built.

### F5. No per-domain key table, and `analysis` covers annex A only

- **Severity:** blocking
- **Location:** "Model file for physics domains" (`6:60-72`).
- **Problem:**
  - Spec 5 gives a required, allowed or not-allowed table per domain (`5-systems-and-design.md:46-52`). Spec 6 gives one list for nine domains. `materials` (pycalphad equilibria) and `flowsheet` (DWSIM) have no geometry, regions or mesh. `fluid` has no `static`, `frequency` or `buckling` step.
  - `analysis` lists annex A steps only, and "`heat` (steady or transient)" has no key for which one.
  - Transient `length` and `record_interval` are put in `analysis`, while row 72 also keeps spec 5's `experiments`, which hold `length` and `record_interval`. The draft does not say which of the two holds them.
  - `loads` and `physics` settings have no vocabulary at all.
  - The draft does not say whether a model holds one `analysis` or a list (the heated bar needs a temperature field, and the roll model needs heat, then stress).
- **Evidence:** `6:64`, `6:71-72`; `5-systems-and-design.md:46-60`.
- **Fix:** state the framework only:
  - a per-domain table of the keys that are required, allowed and not allowed;
  - `analysis` as a list of steps, run in order;
  - `length` and `record_interval` in the experiment, as in spec 5, not in `analysis`;
  - load kinds, physics settings and analysis kinds "defined by each annex spec; Open here".

  Mark the section's framework Proposed (Q8) and its vocabulary Open. Today the whole section reads as buildable after Q8's default.

### F6. Region rules are underspecified for edges, volumes, points, parameters and units

- **Severity:** blocking (for the region milestone)
- **Location:** "Geometry and named regions" rule table (`6:39-46`); E451 and E452 (`6:85-86`).
- **Problem:**
  - `plane` and `cylinder` are defined for faces only. The draft does not say what makes an edge, a point or a volume match them.
  - `cylinder`'s "axis (point and direction)" gives no key names.
  - `pick`'s fingerprint gives no key names and no tolerance per field (area against centroid).
  - Rules whose position depends on a shape parameter ("loaded end at x = L") need `$param` inside a three-vector. A plane at L/2 needs arithmetic, which spec 1 does not have.
  - E451's "several where the binding needs one" and E452's "constraint pair" refer to bindings that the draft never lists.
  - STEP units are not stated. OpenCASCADE reads STEP in mm by default, and the trial's volumes are in mm³, while spec 1 converts every value to SI at load. A missed factor of 1,000 here changes the geometry's size silently.
- **Evidence:** `6:41-46`; `spec-6-geometry.md:39` (a face centre is not the axis, so rules must test axis and radius); `spec-6-geometry.md:45` (5129.386 mm³).
- **Fix:**
  - define match rules per dimension, for example "an edge matches `plane` when it lies in the plane";
  - give key names for `axis` and the fingerprint;
  - allow `$param` in rule fields and say that there are no expressions, with a hint to add a parameter;
  - list the bindings that need exactly one entity (a point load, a point probe) and the pairs that must not overlap (a support and a load on the same component of motion);
  - say that STEP is read in its own unit and converted to metres at load.

### F7. The adapter is told to write the manifest, and `Results` has no way to return fields or manifest values

- **Severity:** blocking
- **Location:** "Field-solver adapter contract" (`6:152`), "Results and viewer" (`6:102`).
- **Problem:**
  - The adapter "records in the manifest the engine's version and package build, the mesh's SHA-256, and each material record's source". Spec 1 says the manager owns everything outside `engine/` and an adapter never writes outside `workdir` (`1:377`, `1:382`, `1:451`).
  - `results/fields/<n>.vtu`, `results/fields.pvd` and `results/regions.json` sit in a `results/` folder that spec 1's run-folder layout does not have (`1:392-400`). The draft does not say whether `collect` writes them inside `engine/` and the manager moves them, or the manager converts them.
  - `Results` holds `tables`, `warnings` and `solution` only (`src/ithax/engines/adapter.py:146-157`).
  - The manifest field list in spec 1 has no place for the engine build, the mesh hash or the material sources.
- **Evidence:** as cited.
- **Fix:** follow spec 5's pattern of additive `Results` fields:
  - `Results.fields`, a path relative to `workdir` holding the `.pvd` and `.vtu` files, which the manager copies to `fields/` in the run folder;
  - `Results.provenance`, a dict for the engine build and the material sources, which the manager writes to new manifest keys `engine.build` and `materials`;
  - the mesh hash recorded by the manager itself, since under F1 it owns the mesh.

  Add the new folder and keys to spec 1's run-folder block and manifest field list, each with a compat test, and list these as spec 1 edits.

### F8. One integer cell array cannot carry face, edge or overlapping regions

- **Severity:** should-fix
- **Location:** `6:102` ("an integer cell array `region` and `results/regions.json`").
- **Problem:** a face region on a volume mesh has no cells of its own in a volume `.vtu`. Two box rules can also select the same cell. So one integer per cell cannot represent face regions or overlaps. Yet the viewer's probes and the metric statistics over a face (`loaded_end.displacement_z.min`, `6:78`) need face membership.
- **Evidence:** `6:37-46` (regions of any dimension; box rules may overlap); `spec-6-mesh-result-formats.md:70`.
- **Fix:** write the boundary faces as their own `.vtu` (or blocks of a `.vtm`) per face region. Alternatively, use one 0/1 array per region named `region_<name>`, which needs no sidecar. Say which statistic weights are used on a face (area).

### F9. Metric names: the statistic list does not cover the examples, and region and time statistics collide

- **Severity:** should-fix
- **Location:** "Metric names" (`6:78`).
- **Problem:**
  - `body.mode_1.frequency` ends in `frequency`, which is not one of the listed statistics (`max`, `min`, `mean`, `integral`).
  - A transient run needs two statistics, one over the region and one over time, for example the maximum over time of the maximum over the face. The three-part name has room for one.
  - The draft does not say whether a region may be named `model`, which spec 1 reserves as a metric prefix, or whether region ids share the namespace with component ids for E110.
  - `summary.json` for a deterministic run is not stated. Spec 1's metric entry is `{mean, half_width, unit, n}`, and spec 5 settled only "one replication, numbered 0".
- **Evidence:** `6:78`; `1-model-format.md:266`, "Identifiers" (`model` reserved); `5-systems-and-design.md:60`.
- **Fix:**
  - define `<region>.<measure>.<region statistic>[.<time statistic>]`, or require a time statistic only when `analysis` is transient;
  - make mode measures `mode_<k>_frequency` with statistic `value`;
  - reserve `model` as a region id (E112);
  - state that a deterministic metric is `{mean: v, half_width: null, unit, n: 1}`, or point to the layout spec 5 chose.

### F10. `Capabilities` additions: one changes an existing field's type, two are missing

- **Severity:** should-fix
- **Location:** "Field-solver adapter contract" (`6:137-144`).
- **Problem:**
  - "`parallel_modes`: from spec 1's list, plus thread and process counts the engine was calibrated at" would change `parallel_modes` from `tuple[ParallelMode, ...]`, which is validated against four words (`adapter.py:106-119`). That is not additive.
  - E173 is checked today against a module constant, `OFFERED_FIDELITIES = ("standard",)` (`src/ithax/runs/manager.py:63`), not against the adapter. "Fidelity not offered by this engine" needs a `Capabilities.fidelities` field.
  - `estimator` "constants" cannot predict anything by themselves. n ("equations", "cells", "elements × steps") must be computed from the mesh and the analysis by each engine's rule. The draft says nothing of which solver option is in use: the model has no key for it, and the direct and iterative solvers have different constants (`6:112`).
  - "For forming adapters ..." lists the content of the new fields but not their names or types.
- **Fix:**
  - keep `parallel_modes` as it is and add `calibrated_workers: tuple[int, ...]`;
  - add `fidelities: tuple[str, ...]` (default `("standard",)`), and have the manager read it for E173;
  - define `estimator` as data `{option: {threads: (m0, a, b, t0, c, d)}}`, plus an adapter function `problem_size(mesh_summary, analysis) -> int`, and state how the adapter chooses the solver option;
  - name the forming fields (`friction_laws`, `hardening_laws`, `kinematics`, `formulations`) with their word lists.

### F11. Region names are written verbatim into engine files, contrary to spec 5's rule

- **Severity:** should-fix
- **Location:** "Names" (`6:47`).
- **Problem:** "a user sees the same name in every engine's own files". Spec 5 forbids writing a user id as an engine name, because ids can collide with names the engine gives a meaning (`5-systems-and-design.md:32`). The same risk applies here:
  - CalculiX predefines the sets `NALL` and `EALL` and reads names without regard to case, so a region `nall` collides;
  - OpenFOAM has `defaultFaces` and `walls`-type patch semantics;
  - Elmer has reserved section words.

  The same paragraph names regions "clamped end" and "die surface" (`6:24`), which break spec 1's identifier pattern.
- **Fix:** either prefix every engine name (`r_<name>`) and map it back in `collect`, as spec 5 does, or list the reserved names per engine as E112 cases. Require adapter tests with regions named after those words. Change the examples to `clamped_end` and `die_surface`.

### F12. E454 (rigid-body motion) has no rule a session can implement

- **Severity:** should-fix
- **Location:** E454 (`6:88`); acceptance row `6:274`.
- **Problem:** "no constraint removes all six motions" does not cover:
  - plane strain, which has three rigid motions, and axisymmetric models, which have one;
  - which constraint kinds count: symmetry, a prescribed displacement (the Hertz trial holds the cylinder only by symmetry and a prescribed `cyl_top` displacement, `spec-6-trials/calculix/trial_hertz.py:104-106`), springs to ground, contact;
  - whether several bodies are checked one by one or as an assembly joined by contact or ties.

  A rule that counts only `fixed` supports would refuse annex A's own Hertz benchmark.
- **Fix:** define the check as a rank test. Each support contributes the rigid motions it removes, from its kind and its region's geometry. A body passes when the supports on it, or on bodies tied or bonded to it, remove every rigid motion of the analysis's kinematics. Contact does not count, but a model whose bodies are held only through contact gets a warning instead of E454. Name the counted support kinds in annex A.

### F13. Sketch is "calculators", but nothing in spec 1 or spec 5 runs a calculator as a fidelity

- **Severity:** should-fix
- **Location:** "Fidelity ladder" (`6:125-133`); "Reference case" (`6:204`).
- **Problem:**
  - `run.fidelity` selects a level of the same adapter. Sketch, per the draft, is a different kind of program (calculators, lumped models, 1D beams, a 2D section), which may need a different engine and a different geometry. For example, "the app offers a lower level" for a 3D model would mean building a 2D model the user never drew.
  - Where calculators live and how they are invoked is still spec 5's open item 6 (`5-systems-and-design.md:176`, `:216`).
  - M18 already plans a process `sketch` preview with another meaning (build guide M18 row).
  - The label example "Standard: CalculiX 2.24, static, C3D10, 48,211 equations" has no formatting rule (thousands separator, mixed element types, cells for CFD), while spec 5 already adds `Results.method` for exactly this purpose.
- **Fix:**
  - define fidelity for physics as a change of mesh preset and element order within one model and one adapter;
  - make Sketch calculators a separate entry point that waits on spec 5 item 6;
  - say that "offer a lower level" means offering the coarser preset, and never building another geometry;
  - give the label as "<Fidelity>: <engine> <version>, <Results.method>", with the method text supplied by the adapter, and say how numbers are formatted.

### F14. Run time limit: long engine runs meet a 10-minute default with no warning

- **Severity:** should-fix
- **Location:** "Resource estimator / Use" (`6:114`); "Fidelity ladder" ("Detailed": High or remote).
- **Problem:** `run_time_limit_s` defaults to 600 s (`src/ithax/service/run_settings.py:7`). "Predicted time is shown as a range, never used to refuse a run", so a Detailed run predicted at two hours starts and is killed with E192 at ten minutes. The estimator's time range is also the only thing spec 3's Experiment screen could use to suggest a lower level.
- **Fix:** add a warning code, in the free W46x range, for "predicted time above `run_time_limit_s`", shown before the run. Say whether a physics run may raise its own limit or the user must change Settings. Also state what E456 does for a `remote` target, whose memory the local estimator does not know.

### F15. Material library references and E453 lack the data they check against

- **Severity:** should-fix
- **Location:** spec 6 `materials` (`6:67`), E453 (`6:87`); spec 7 rule 1 (`7:200`), "Material data" (`7:176`), acceptance rows 2 and 5 (`7:223`, `7:226`).
- **Problem:**
  - E453 and "prompts for its required material properties and nothing else" need a property list per catalogue entry. Spec 7's rows do not list properties, and there is no property-name vocabulary (`youngs_modulus`? `E`?).
  - `{library, id, version}` does not say where a library lives or what its version means.
  - Spec 7's row "A library value without a source is refused with an issue code" has no code. E450 to E457 do not cover it.
  - The temperature range of a record has no rule for a model temperature outside it: an error, a warning, or extrapolation.
- **Fix:**
  - add a `Properties` column to spec 7, or state that each annex spec adds it, keyed by a property vocabulary in spec 7 "Material data";
  - assign a code for a record without a source or licence (for example E458) and one for use outside the temperature range (W461);
  - define the library as a versioned file in the package (`materials/<library>.json`), with `version` its semantic version.

### F16. Acceptance rows: two are not tests, several codes have none, and none names a milestone

- **Severity:** should-fix
- **Location:** spec 6 "Acceptance tests" (`6:267-277`).
- **Problem:** row by row:
  - 1 (STEP to viewer): testable only after the Q9 routes exist (F17). It belongs to a viewer milestone.
  - 2 (remesh keeps names) and 3 (E450 and E451): testable at the geometry and meshing milestone.
  - 4 (estimator 0.5 to 2 × measured, "every annex A benchmark with at least 10,000 equations"): testable, but the draft does not say which benchmarks reach 10,000 equations. If few or none do, the row passes vacuously.
  - 5 (E456) and 6 (E454): testable, with a low `run_memory_limit_bytes` and a model with no supports.
  - 7 ("every Sketch-level template runs on the low tier"): spec 3 settles the tier table only after the Phase 3 engine work (`3-desktop-app.md:63`). M10's proxy, 4 cores in an 8 GiB control group, should be named.
  - 8 ("each annex passes its benchmarks before the next annex's work starts"): a rule of order, not a test. It belongs in the guide.
  - 9 (licences page): testable.

  There are no rows for E452, E453, E455, E457 and W460, for the `.frd` reader's six-digit check (`6:103`), for the 200,000-triangle and 16 MB response limits (`6:104`), or for cancelling a running engine (child process gone within spec 1's deadline, no fields written). CLAUDE.md rule 3 gates on rows tagged with a milestone, and no Phase 3 milestone exists in the build guide yet (its table ends at M29).
- **Fix:** move row 8 to the guide. Name the proxy machine in row 7. List the benchmarks that row 4 covers, with their equation counts. Add the missing rows. Tag each row with a placeholder milestone (`P3-geometry`, `P3-annex-A`, `P3-viewer`) until the Phase 3 milestone table exists.

### F17. Viewer `/v1` routes are named but not given

- **Severity:** should-fix
- **Location:** "Results and viewer" (`6:104`); Q9.
- **Problem:** "The routes are new `/v1` routes (Q9)", but the draft gives no paths, query parameters (time index, field name, slice plane, probe point), or error codes (a run not `done` is E188, as for tables). It also does not say who decimates and when: at `collect`, or on request. Spec 3's `GET .../tables/{name}` "accepts only these names", so fields cannot reuse that route. Under C6 every route also needs an MCP tool with a parity test.
- **Fix:** list the routes as Proposed (Q9), for example:
  - `GET /v1/runs/{rid}/fields` (index: times, arrays, regions);
  - `GET .../fields/surface` (binary VTP);
  - `GET .../fields/{array}?time=<i>` (Float32);
  - `POST .../fields/probe` (JSON).

  Give their status codes, and say that decimation runs once, after `collect`, in the manager's child process.

### F18. Spec 6 changes spec 1 without listing the edits

- **Severity:** should-fix
- **Location:** spec 6 "Changes in this version" (`6:281-286`).
- **Problem:** the draft changes spec 1 in many places:
  - the run-folder layout (`results/`), the manifest fields and the `Capabilities` fields;
  - the pass list, the `run.fidelity` values, the metric name grammar and new top-level keys;
  - the format version ("the next free minor after spec 5's").

  None of these is listed as a spec 1 edit. CLAUDE.md rule 5 says a departure from a spec changes that spec in the same PR. The spec 5 council asked the same of spec 5 (its B1 fix). `spec-6-mesh-result-formats.md:76` itself says the result format "is part of spec 1's run folder and of what `collect` returns".
- **Fix:** add a "Spec 1 edits when this lands" list. Each item names a spec 1 section and its compat test.

### F19. Spec 7's first acceptance row cannot pass for whole groups of rows

- **Severity:** should-fix
- **Location:** spec 7 acceptance row 1 (`7:222`); rule 2 (`7:201`).
- **Problem:** "Each catalogue entry maps to a schema option, an engine adapter and a benchmark" fails for:
  - every "Product code (calculator)" row, which has no adapter (about 25 rows, for example `7:52`, `7:62-64`, `7:142-149`, `7:163-170`);
  - every "None" row (`7:50`, `7:103`, `7:113`, `7:150`), and rows like "None adopted" (`7:156`);
  - rows served by spec 5 engines ("Phase 2", MuJoCo, OpenModelica: `7:25-26`, `7:148`);
  - rows naming two engines, where "an engine adapter" does not say which one counts.

  Read literally, the row also requires every planned entry to be built, which no Phase 3 milestone can close.
- **Fix:** reword it: "Each entry whose status is `adapter built` or `verified` maps to a schema option (its id, F4), the adapter or calculator that provides it, and at least one benchmark. A test checks this over the catalogue file." Make the catalogue a data file the test can read (for example `src/ithax/physics/catalogue.json`, generated from or checked against the spec table), as `tests/test_phase_2_milestones.py` does for the milestone table.

### F20. "Evidence" should not be shown to users; status and benchmark should

- **Severity:** should-fix
- **Location:** spec 7 acceptance row 3 (`7:224`); the "Evidence" column (`7:7-11`).
- **Problem:** Evidence records how the research session checked an assignment ("Docs", "Ran", "Test" against a research note). It goes stale the moment the annex is built, since rule 4 requires every assignment to be confirmed by test then. It names research notes, not anything in the product. And by rule 2 an entry without a benchmark is not offered, so a user would never see "Docs" or "None" on an offered entry. "Status" mixes the same two audiences: "adapter built" without a benchmark is not offerable under rule 2.
- **Fix:** show the user the status (`verified` only for an offered entry, or `adapter built` labelled "not yet verified" if the owner wants previews), plus the benchmark name and its result against the known answer, as spec 1 principle 4's label does. Keep Evidence in the spec as research provenance, and let the annex spec replace it with the benchmark. Change row 3 to "The app shows each offered entry's status and its benchmark result".

### N1. The Specified, Proposed and Open marks

- **Severity:** note
- **Location:** `6:7-12` and every section heading.
- **Problem:** no section is marked Specified. "Proposed" means waiting on an owner decision, but "Resource estimator" and "Field-solver adapter contract" name no Q. "Fidelity ladder", "Annexes", "Annex D" and "Benchmarks" carry no mark, although the warning says each section has one. When the defaults apply on 2026-12-06, the marks will read as Specified, yet F1 to F7 remain.
- **Fix:** mark the estimator and the adapter contract "Proposed (F1, F10 to settle)". Mark the fidelity ladder Proposed and annex D Open. Mark the benchmarks "Proposed per annex". Say that defaults applied on 2026-12-06 move a section to Specified only after this council's blocking findings are fixed.

### N2. W460's number and pass

- **Severity:** note
- **Location:** `6:80`, `6:92`.
- **Problem:** "E450 to E499 are the spec 6 model-layer codes" says nothing of W codes. W460 comes from `collect` (pass `results`), not from the model layer. Spec 1's W codes run W200 to W220, grouped by pass.
- **Fix:** say "E450 to E499 and W450 to W499 are spec 6's". State that W460 is a `collect` warning, so it lands in `summary.json`'s `warnings` after the `validate` warnings (spec 1 "Warnings" order).

### N3. The estimator's constants are for CalculiX 2.21, the pinned engine is 2.24

- **Severity:** note
- **Location:** `6:112`, `6:160`.
- **Problem:** the constants were fitted on Ubuntu's 2.21 (`spec-6-estimation.md:22-24`). Annex A pins conda-forge 2.24, whose SPOOLES is compiled in (`spec-6-annex-a-calculix.md:17`). The draft itself says constants change with the engine version (`6:113`).
- **Fix:** label them "2.21 starting constants, refitted for 2.24 by the calibration job before annex A closes".

### N4. Two adapters for one domain need `run.engine`

- **Severity:** note
- **Location:** domains (`6:64`); annex A has CalculiX and code\_aster.
- **Problem:** spec 1's E102 refuses a model when several installed adapters handle its domain and `run.engine` is absent. With both annex A engines installed, every `solid` model would need `run.engine`.
- **Fix:** say that the first engine of an annex is the default for its domain (a `default` flag in `Capabilities`, or an order in the annex spec), or that templates always set `run.engine`.

### N5. STEP import hashing reuses the wrong manifest field

- **Severity:** note
- **Location:** `6:65` ("hashed in the manifest as `empirical` data is").
- **Problem:** spec 1's `data_files` entries are `{component, setting, file, column, sha256}`. A STEP file has no component, setting or column.
- **Fix:** add a manifest key `geometry_files` (`{file, sha256}`) and copy the file into the run folder's `data/`, as spec 1 does for columns.

### N6. Cancelling meshing and engine start-up

- **Severity:** note
- **Location:** `6:150`.
- **Problem:** "checking `cancel` at least once a second" is met by polling the engine's child process. Gmsh's own `mesh.generate` cannot be interrupted, and neither can an OpenFOAM `blockMesh` or `decomposePar` run inside `translate`.
- **Fix:** say that every engine and Gmsh call runs in a child process that the adapter, or the F1 prepare step, kills on cancel, and that `translate` starts no engine program.
