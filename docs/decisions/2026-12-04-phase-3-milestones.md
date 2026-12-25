# Phase 3 has placeholder milestones P3-1 to P3-5 and an unordered backlog

## Status

Accepted, 2026-12-04, #121 (specs 6 and 7 research). Judge decision (owner-delegated) on #315, under `2026-12-03-judge-delegation.md`; the owner may overrule it. The issue's default would have applied on 2026-12-05.

## Context

Specs 6 and 7 needed a Phase 3 order before any milestone is written. Options: A, placeholders P3-1 to P3-4 (geometry, annex A, viewer, rolling) then the annexes in order; B, as A without the rolling template; C, the owner writes the table first. The judge read the issue text and the research notes at #303's head; spec 6 0.3 and the council's disposition (`docs/research/spec-6-7-council.md`) were not in a ref it could read.

## Decision

A variant of option A.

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

## Consequences

Applied in #319: Build guide "Milestones" (placeholders, the annex order rule, the start after M29); spec 0's Phase 3 order line; spec 6 "Owner decisions", "Reference case" and "Acceptance tests" (rows tagged P3-1 to P3-5). The research record is `docs/research/spec-6-7-owner-decisions.md`.

## Dependencies added

None. Each engine, library or dataset gets its own record, with its licence and how it was checked, when an annex adopts it.

- 2026-12-25 (#942): the build guide's M37 and M45 to M47 replace P3-1 to P3-4, and they may start before M29 closes:
  `2026-12-25-new-domains-start-now.md`.
