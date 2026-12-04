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
| #306, #307, #309, #312, #313, #314 | — | Not yet received | — |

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

## Sources

- Issues #306 to #315 and the orchestrating session's messages of 2026-12-03 and 2026-12-04 relaying the judge's verdicts.
- `docs/research/spec-6-7-council.md`; the notes named in each issue.

## Decision

- Apply each verdict in the spec PR of #121, with dated lines in specs 6 and 7 and the build guide.
- Close #308, #310, #311 and #315, citing this note. Their decision records follow #244.
- The remaining six verdicts are applied the same way when they arrive. A question with no verdict by 2026-12-05 takes its default, recorded here as "default applied".

## Tested

Nothing was run for this note. The documentation tests pass on the spec PR (`tests/test_phase_1_review.py`, `test_docs.py`, `test_phase_2_milestones.py`).
