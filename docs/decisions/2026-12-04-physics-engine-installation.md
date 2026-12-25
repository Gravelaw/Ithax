# Physics engines are installed on demand, with no ParMETIS and no silent root install

## Status

Accepted, 2026-12-04, #121 (specs 6 and 7 research). Judge decision (owner-delegated) on #308, under `2026-12-03-judge-delegation.md`; the owner may overrule it. The issue's default would have applied on 2026-12-05.

## Context

Spec 6 0.3's "Engine installation" table named a route per engine (conda-forge, vendor repositories, PyPI wheels, pinned source builds, DWSIM by the user) and excluded ParMETIS builds. Options: A, as the table; B, as A but Ithax bundles CalculiX; C, as A but accept ParMETIS builds after a lawyer's reading. The judge read the issue text and the research notes at #303's head; spec 6 0.3 and the council's disposition (`docs/research/spec-6-7-council.md`) were not in a ref it could read.

## Decision

Option A, with conditions.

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

The judge also called the claim that DAMASK's PETSc links ParMETIS unsupported. The council's licence review (`docs/research/spec-6-7-council/licences.md`, F2) found conda-forge's PETSc 3.26 builds depending on `parmetis`, which the judge could not read. Spec 6 says DAMASK waits because it has no verified route, and cites F2.

## Consequences

Applied in #319: Spec 6 "Engine installation" and the annex table; the notes corrected as listed. No environment-manager work starts before the Phase 2 release. The research record is `docs/research/spec-6-7-owner-decisions.md`.

## Dependencies added

None. Each engine, library or dataset gets its own record, with its licence and how it was checked, when an annex adopts it.

- 2026-12-25 (#942): add-on work (M51) may start before the Phase 2 release when release 1.0 does not need the
  place: `2026-12-25-new-domains-start-now.md`.
