# The physics model file, a prepare step before the run, and the field-solver adapter contract

## Status

Accepted, 2026-12-04, #121 (specs 6 and 7 research). Judge decision (owner-delegated) on #313, under `2026-12-03-judge-delegation.md`; the owner may overrule it. The issue's default would have applied on 2026-12-05.

## Context

Spec 6 0.3 proposed the physics model-file framework: a prepare step that runs geometry, regions, meshing and the estimate before a run exists; per-domain keys; region rules; codes E450 to E458 and W459 to W462; fidelity as a mesh preset; and new `Capabilities` and `Results` fields. Options: A, as proposed with spec 1's edits; B, meshing inside `run`, with the estimate only a warning; C, defer the framework to the first annex spec. The judge read the issue text and the research notes at #303's head; spec 6 0.3 and the council's disposition (`docs/research/spec-6-7-council.md`) were not in a ref it could read.

## Decision

Option A, with conditions.

Prepare runs before the run as a manager-owned job with progress, cancel, limits and one route; no sixth adapter method; fidelity stays `run.fidelity`; a cache keyed with the Gmsh version; STEP snapshotted with its SHA-256; the next free minor format version, additive, with compat fixtures; `mesh` holds overrides only; quantities in SI; E450 to E499 and W450 to W499 reserved, geometry codes in the `prepare` pass; E455 for an inverted element and a warning below SICN 0.1; E456 on memory × 1.5 from 10,000 equations, never on time; `Results.fields` as file references; scalars through the existing tables. The judge flagged that `tests/compat/models/` has no 0.3 folder although the reader is at 0.3; reported to the orchestrating session.

Correction, on review of #319 (Codex, comment 4793916384): the condition keyed the cache by the geometry, region and mesh inputs plus the Gmsh version, which leaves out fidelity, so a Sketch mesh could be reused at Standard. The key hashes the resolved mesh inputs: the preset and element order from `run.fidelity`, the resolved values of the parameters that geometry, regions and mesh refer to, the content hash of each imported STEP file, and the Gmsh version. This corrects the judge's condition; it is not a new decision. Spec 6 "The prepare step" states it, with an acceptance row.

## Consequences

Applied in #319: Spec 6 "The prepare step" to "Field-solver adapter contract", "Spec 1 edits when this lands" and the acceptance rows. The judge flagged that `tests/compat/models/` has no 0.3 folder although the reader is at 0.3 (#322). The research record is `docs/research/spec-6-7-owner-decisions.md`.

## Dependencies added

None. Each engine, library or dataset gets its own record, with its licence and how it was checked, when an annex adopts it.
