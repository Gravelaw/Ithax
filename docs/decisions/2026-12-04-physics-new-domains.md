# Acoustics is deferred; lubrication, rolling and injection moulding are placed in existing annexes

## Status

Accepted, 2026-12-04, #121 (specs 6 and 7 research). Judge decision (owner-delegated) on #311, under `2026-12-03-judge-delegation.md`; the owner may overrule it. The issue's default would have applied on 2026-12-05.

## Context

The research pass on domains never researched (`docs/research/spec-7-unresearched-domains.md`) proposed lubrication in annexes A and D, rolling in D, injection moulding in I, and a new annex J for acoustics. Options: A, as proposed with annex J; B, acoustics folded into annex G; C, acoustics deferred. The judge read the issue text and the research notes at #303's head; spec 6 0.3 and the council's disposition (`docs/research/spec-6-7-council.md`) were not in a ref it could read.

## Decision

A variant of option C.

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

## Consequences

Applied in #319: Spec 6 annex table, "Deferred domains" and "Scope"; spec 7 Lubrication, Acoustics (deferred), Rolling and Injection moulding. The research record is `docs/research/spec-6-7-owner-decisions.md`.

## Dependencies added

None. Each engine, library or dataset gets its own record, with its licence and how it was checked, when an annex adopts it.
