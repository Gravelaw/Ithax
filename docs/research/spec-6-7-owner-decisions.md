# Specs 6 and 7: the owner decisions and their verdicts

## Question

Spec 6 version 0.3 raised ten blocking questions, filed as #306 to #315 on 2026-12-03 with defaults that apply on 2026-12-05. The owner delegated these decisions to a judge, run by the orchestrating session; the owner may overrule any verdict. What did the judge decide, and where is each verdict applied?

## Finding

Each verdict is recorded here as it arrived, until the decision records of #244 (`docs/decisions/YYYY-MM-DD-<slug>.md`, decided in #289) exist. Then each moves to its own record. The judge's evidence was the issue texts and the research notes of #303's head; spec 6 0.3 and the council's disposition were not in a ref it could read.

| Issue | Question | Verdict (2026-12-04) | Applied in |
| --- | --- | --- | --- |
| #308 | Engine choices and installation | A, with conditions (below) | Spec 6 "Engine installation" and the annex table; the notes corrected below |
| #310 | Guide rule 7 for physics | A in substance, with stricter text; B and C rejected. Rule 7 is replaced by the judge's text | Build guide rule 7; spec 6 "Annex D"; spec 7 rule 6 and the Rolling group |
| #311 | New domains | A variant of C (below) | Spec 6 annex table, "Deferred domains" and "Scope"; spec 7 Lubrication, Acoustics, Rolling and Injection moulding |
| #315 | Phase 3 milestones and order | A variant of A (below) | Build guide "Milestones"; spec 6 "Owner decisions", "Reference case" and "Acceptance tests" |
| #306 | One OpenFOAM line or two | A, with conditions | Spec 6 "Coupling", "Engine installation" and the annex table |
| #307 | Libraries imported, and what a separate process is | A, with changes | Spec 1 "Engine licence rule"; spec 6 "Field-solver adapter contract", "Engine installation" and the annex table |
| #309 | Annex C on OpenCourant | A | Spec 6 annex table, "Engine installation" and "Research before building" |
| #312 | Licences for material data and standards | A, narrowed | Spec 7 "Material data" and "Machine elements" |
| #313 | The physics model file, prepare step and adapter contract | A, with conditions | Spec 6 "The prepare step" to "Field-solver adapter contract" |
| #314 | Result format and the viewer's routes | A variant of A | Spec 6 "Results and viewer", "Spec 1 edits" and acceptance rows |

### #308, conditions

1. ParMETIS is excluded mechanically. The environment manager refuses any solved environment that contains a `parmetis` package or a binary carrying ParMETIS. This covers every PETSc-based install, preCICE's `petsc-dev` and any DAMASK build among them.
2. No silent root installs (OpenFOAM 14, the preCICE `.deb`, Yade). The exact commands, pins and checksums are shown; the user runs or approves them. User-level routes (conda-forge, PyPI) are preferred.
3. Engines are installed on demand, when a model first needs one, never at Ithax install. Source builds (Elmer, AdditiveFOAM) show a time and disk estimate first.
4. A route enters spec 6 as confirmed only after it has run in a trial or a non-gating CI job; otherwise it is marked "not run".
5. Yade is not installed until annex F settles its open TCP ports 9000 and 21000. DWSIM is detected at the user's path; Ithax only links to DWSIM's download.
6. This changes spec text only. No Phase 3 environment-manager work starts before the Phase 2 release.
7. Option C may reopen after the legal review. Publishing an Elmer build artefact is a separate annex G question.

The judge's corrections are applied:
- not every route was run: AdditiveFOAM was refused, DAMASK's PPA answered 503, and serial SU2 and `ccx_preCICE` had no working route;
- SU2 waits for a ParMETIS-free build;
- MFiX: no licence grants redistribution;
- preCICE is a pinned `.deb` from GitHub releases, not a vendor repository;
- the LAMMPS wheel needs the mpich wheel and `LD_LIBRARY_PATH`;
- Kratos runs as a process only (BSD-4-Clause);
- DWSIM is installed by the user, which replaces the annex H note's download proposal.

The judge also called the claim that DAMASK's PETSc links ParMETIS unsupported. The council's licence review (`spec-6-7-council/licences.md`, F2) found conda-forge's PETSc 3.26 builds depending on `parmetis`, which the judge could not read. Spec 6 says DAMASK waits because it has no verified route, and cites F2.

### #310, conditions

1. The guide change lands in the spec PR with a dated line. Spec 6 annex D, spec 7 rule 6 and the rolling rows change in the same PR, and "annex D is a build item, not a wrapper" becomes "the build is the orchestration".
2. When the first implicit calculator is built, ruff TID251 bans `scipy.optimize`, `scipy.interpolate`, `scipy.integrate` and `scipy.spatial` outside the one helper module and named exceptions (spec 5's design studies). `scipy.stats` in `model/fit.py` is unaffected.
3. Each implicit calculator's spec 7 row names the unknown, the bracket and its source, and a published worked example.
4. Annex D keeps a transfer benchmark gate per method:
   - a linear nodal field to round-off;
   - a linear integration-point field within a stated bound;
   - the upset force within 1 % across a remesh.

   A method that fails is refused.
5. A weak-form run is a cross-check only; the expected value needs a closed form or a published value.
6. Still forbidden until asked: quadrature or ODE integration in a calculator (Orowan, Tomé–Voce), and dense linear algebra in a calculator (the prototype's 6 × 6 chatter matrix). These go to engines.

Corrections applied:
- The factor between the two transfer methods is 28.8 (3.460 against 0.1203), not "thirtyfold". The least-squares run's 52 warnings make it a failed default configuration as much as a method difference.
- Whether Hitchcock with Bland–Ford–Hill reduces to a quadratic in √R′ is to be checked against a published derivation.

### #311, verdict

1. **Acoustics and vibro-acoustics are deferred.** There is no annex J, and spec 0's annex list stays A to I. Spec 6 gains a "Deferred domains" list naming the candidates (pyroomacoustics, Elmer HelmholtzSolve, openCFS), the benchmark to use (rigid cavity modes) and the note. Spec 7's acoustics rows stay, marked deferred.
2. **Lubrication.**
   - Journal-bearing and EHL calculators go to annex A.
   - The roll-bite inlet film and the Λ ratio go to spec 7's Rolling group, to ship with the rolling template.
   - ROSS and Elmer ReynoldsSolver are planned engines with no milestone until a case needs them.
3. **Rolling.** Spec 7 gains the Rolling calculator group. PyRolL is a planned hot-rolling engine under annex D, not the rolling template's engine.
4. **Injection moulding.** Annex I, calculators only, each once a published worked example is found. openInjMoldSim waits for annex B's OpenFOAM line and a maintained port.
5. **FreeFEM** stays a research instrument. No licence is accepted by this decision; each is recorded when an annex adopts its engine.

Corrections applied:
- Elmer, openCFS and openInjMoldSim were not run.
- PyRolL targets hot groove rolling, and its trial compared against the trial's own slab estimate.
- pyroomacoustics was 17.5 % to 46.9 % off Sabine and Eyring, so it has no known-answer benchmark yet.

### #315, verdict

The placeholders are approved, named P3-n with no M numbers until the owner confirms the table:

- **P3-1:** rolling calculators and the Sketch rolling template (a single-stand cold flat aluminium pass, what-ifs, pass-schedule optimisation). It starts after #234 item 6 (the calculator home, M24) and M26.
- **P3-2:** geometry, regions, meshing and the prepare step.
- **P3-3:** annex A (CalculiX), with its benchmarks and a student template from STEP.
- **P3-4:** results and viewer, with width profiles, time signals and spectra as well as 3D fields.
- **P3-5:** rolling at Standard level (a 2D bite and roll heat on annex A; chatter and stand dynamics on spec 5's physical adapter).
- **Backlog, unordered** until the owner sets it after P3-5:
  - annexes B to I;
  - spec 5's Phase 3 items, the multibody 3D preview among them (moved out of the viewer milestone);
  - precipitation, after annex E;
  - #311's deferred domains.

Conditions:
1. No Phase 3 milestone starts before M29 closes (v0.2.0), unless the owner says otherwise. Moving P3-1 earlier is the owner's call.
2. The prototype's code is not ported (rule 7). Each rolling calculator cites a formula and a published worked example. Lenard and Roberts were named from memory and are verified.
3. Before P3-1, two questions are decided:
   - Root finding: #310 now allows one bracketing SciPy call.
   - The flow-stress data's licence (#312): until it is decided, the template ships no third-party table and the user enters the values.
4. The rolling template states its scope: cold flat rolling, Coulomb friction, one stand, no coil winding.
5. "Each annex passes its benchmarks before the next starts" joins the guide's milestone rules.
6. A labelled Coulomb approximation is the default for hot-forming friction, applied only when annex D gets a milestone.
7. Spec 5's other Phase 3 items stay in spec 5; spec 0's phase table points to this list.

Corrections applied:
- The template is "modelled on the prototype's case", a screening tool on synthetic, uncalibrated models (force residual 6.74 %, forward-slip residual 41.96 % against Shao 2015).
- Shear-factor friction was not found in OpenCourant or CalculiX 2.22; code\_aster and Kratos were not checked.

### #306, #307, #309, #312, #313 and #314

These came in two messages on 2026-12-04, with one principle across #306, #307, #309 and #312: Ithax's package distributes only what has a licence text that was read and recorded as redistributable; everything else is fetched by the environment manager from the upstream's own channel onto the user's machine, or is not used. The verdicts are not legal advice; each stays subject to the lawyer's review before the first public release (F4). The judge could not read the council's licence report; this session checked it against the verdicts and found no contradiction (its F4 driver class is what #307's rule settles, and its F10 ODbL findings are what #312 requires).

- **#306 (A):** Foundation 14 only; coupling with OpenFOAM stays Open. Never bundled; installed from the Foundation's signed apt repository; `process`, GPL-3.0-or-later read from `/opt/openfoam14/COPYING`; the package build, line and release in each manifest. AdditiveFOAM is built on the user's machine, with no prebuilt binary and no copied tutorial dictionaries. The licences page names OpenFOAM, the Foundation, Scotch and AdditiveFOAM (ORNL), with the OPENFOAM trademark acknowledgement, whose wording is verified first; no endorsement is claimed. Adding ESI is a new owner decision when the coupling milestone is scheduled. laserbeamFoam, directChillFoam and beamWeldFoam stay references.
- **#307 (A with changes):**
  - Spec 1's rule defines a separate process: the engine's own program, or a driver in its own directory, with its own licence file, licensed apart from the AGPL under permissive terms compatible with everything loaded beside it, importing nothing from `ithax`, talking only through files, pipes or sockets. One check enforces the driver's form, and the session that lands it applies it to the #291 SCIP worker and the planned OpenSim worker.
  - Gmsh, pycalphad, kawin, VTK, PyVista, Cantera and pyroomacoustics may be imported, each only in a worker process and each with a decision record.
  - Gmsh is installed on request from PyPI, never bundled until the lawyer reads Blossom (TetGen/BR is relicensed under Gmsh's terms; its exception covers Netgen, METIS, OpenCASCADE and ParaView only).
  - A bundled pycalphad leaves out its `tests/databases/` (55 `.tdb`, 7 `.dat`), with a package test, and adds the GMP, MPFR, MPC, FLINT, LLVM and zstd texts. Bundled VTK and Cantera add their missing third-party notices.
  - Kratos runs only through a driver, with its acknowledgement.
  - DWSIM is not adopted or downloaded.
- **#309 (A):** no released OpenCourant package through Ithax, and no build linking Siemens's libraries, in CI either. Annex C starts only when a formal release and an open-reader starter that reads Ithax's decks both exist, checked with `readelf -d`, with H3D off and every `extlib` licence read. Ithax does not repair the open reader. Annex D's explicit restart waits with annex C; its Kratos remeshing does not, but follows #307. If the gates fail when annex C would be scheduled, a new owner decision chooses a fallback. The trial's use of the released package stays as recorded history.
- **#312 (A, narrowed):** CC0, CC BY 4.0, ODbL 1.0 with DbCL 1.0 and NIST non-SRD accepted; CC BY-SA not admitted now; NIST SRD, self-use, unread terms and paywalled tables refused. Every value carries source with locator, licence with version, read and checked. The CC BY, ODbL and NIST rules, the Fe–C database on MatCalc's `mc_fe` subset, Naraghi only after the owner confirms its CC BY statement in a browser, the calculators' rules on tables, worked examples and compliance claims, and roll data user-supplied: all as spec 7 "Material data" now says.
- **#313 (A with conditions):** prepare runs before the run as a manager-owned job with progress, cancel, limits and one route; no sixth adapter method; fidelity stays `run.fidelity`; a cache keyed with the Gmsh version; STEP snapshotted with its SHA-256; the next free minor format version, additive, with compat fixtures; `mesh` holds overrides only; quantities in SI; E450 to E499 and W450 to W499 reserved, geometry codes in the `prepare` pass; E455 for an inverted element and a warning below SICN 0.1; E456 on memory × 1.5 from 10,000 equations, never on time; `Results.fields` as file references; scalars through the existing tables. The judge flagged that `tests/compat/models/` has no 0.3 folder although the reader is at 0.3; reported to the orchestrating session.
- **#314 (a variant of A):** fields in SI under `runs/<rid>/fields/`; routes under `/v1/runs/{rid}/` with the array route at `fields/arrays/{array}`; the binary contract (little-endian Float32 in the surface's point order, a surface id, decimation over the limit); the JSON contract (strict_json, 404s, a point cap, no new codes); MCP tools for the index and probe only; compat records; a round trip of overlapping regions before the text binds; slices and the multibody preview not covered; Ithax's own `.frd` reader, with neither ccx2paraview nor meshio as a dependency.

Corrections applied:
- #313's cache key: correction, on review of #319 (Codex, comments 4793916384 and 4794208665): the condition keyed the cache by the geometry, region and mesh inputs plus the Gmsh version, and a first fix listed inputs (fidelity, referenced parameters, STEP hashes, Gmsh version) that still left out the sections themselves, so a literal dimension, a region rule or a local mesh size could reuse the wrong mesh. The key is now defined by what it covers: the SHA-256 of one canonical `strict_json` document of the resolved `geometry`, `regions` and `mesh` sections (effective overrides included), the preset and element order from `run.fidelity`, the content hash of every external file those sections name, and the mesher and engine versions; nothing outside those sections. An acceptance row mutates every leaf of those sections and checks that each changes the key, and that changes outside them do not. This corrects the judge's condition; it is not a new decision.

## Sources

- Issues #306 to #315 and the orchestrating session's messages of 2026-12-03 and 2026-12-04 relaying the judge's verdicts.
- `docs/research/spec-6-7-council.md`; the notes named in each issue.

## Decision

- Apply each verdict in the spec PR of #121, with dated lines in specs 6 and 7 and the build guide.
- Close #306 to #315, citing this note.
- Each verdict has its decision record, written once #244's layout landed (#299): #306 `docs/decisions/2026-12-04-openfoam-line.md`, #307 `docs/decisions/2026-12-04-physics-library-imports.md`, #308 `docs/decisions/2026-12-04-physics-engine-installation.md`, #309 `docs/decisions/2026-12-04-annex-c-opencourant.md`, #310 `docs/decisions/2026-12-04-rule-7-physics.md`, #311 `docs/decisions/2026-12-04-physics-new-domains.md`, #312 `docs/decisions/2026-12-04-material-data-licences.md`, #313 `docs/decisions/2026-12-04-physics-model-file-prepare.md`, #314 `docs/decisions/2026-12-04-physics-result-format.md`, #315 `docs/decisions/2026-12-04-phase-3-milestones.md`.
- Awaiting the owner: confirming Naraghi et al. (2014)'s CC BY statement in a browser (#312), and any verdict the owner overrules.

## Tested

Nothing was run for this note. The documentation tests pass on the spec PR (`tests/test_phase_1_review.py`, `test_docs.py`, `test_phase_2_milestones.py`).
