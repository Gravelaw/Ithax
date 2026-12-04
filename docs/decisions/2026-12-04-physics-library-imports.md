# Physics libraries are imported only in worker processes, and spec 1 defines a separate process

## Status

Accepted, 2026-12-04, #121 (specs 6 and 7 research). Judge decision (owner-delegated) on #307, under `2026-12-03-judge-delegation.md`; the owner may overrule it. The issue's default would have applied on 2026-12-05.

## Context

Spec 6 0.3 imports Gmsh, pycalphad, kawin, VTK, PyVista, Cantera and pyroomacoustics in Python, and runs GPL engines as separate processes; the licence review found Gmsh's Blossom and TetGen/BR, pycalphad's bundled databases and missing third-party notices (`docs/research/spec-6-transitive-licences.md`). Options: A, accept the libraries in worker processes, each recorded, with spec 1's rule defining a separate process; B, Gmsh only through its command line; C, every library as a separate program. The judge read the issue text and the research notes at #303's head; spec 6 0.3 and the council's disposition (`docs/research/spec-6-7-council.md`) were not in a ref it could read.

## Decision

Option A, with changes.

- Spec 1's rule defines a separate process: the engine's own program, or a driver in its own directory, with its own licence file, licensed apart from the AGPL under permissive terms compatible with everything loaded beside it, importing nothing from `ithax`, talking only through files, pipes or sockets. One check enforces the driver's form, and the session that lands it applies it to the #291 SCIP worker and the planned OpenSim worker.
  - Gmsh, pycalphad, kawin, VTK, PyVista, Cantera and pyroomacoustics may be imported, each only in a worker process and each with a decision record.
  - Gmsh is installed on request from PyPI, never bundled until the lawyer reads Blossom (TetGen/BR is relicensed under Gmsh's terms; its exception covers Netgen, METIS, OpenCASCADE and ParaView only).
  - A bundled pycalphad leaves out its `tests/databases/` (55 `.tdb`, 7 `.dat`), with a package test, and adds the GMP, MPFR, MPC, FLINT, LLVM and zstd texts. Bundled VTK and Cantera add their missing third-party notices.
  - Kratos runs only through a driver, with its acknowledgement.
  - DWSIM is not adopted or downloaded.

The verdicts on #306, #307, #309 and #312 share one principle: Ithax's package distributes only what has a licence text that was read and recorded as redistributable; everything else is fetched by the environment manager from the upstream's own channel onto the user's machine, or is not used. They are not legal advice; each stays subject to the lawyer's review before the first public release (spec 1).

## Consequences

Applied in #319: Spec 1 "Engine licence rule"; spec 6 "Field-solver adapter contract", "Engine installation" and the annex table. The driver-form check and its application to the #291 SCIP worker and the OpenSim worker are Phase 3 items (#322); each library's own record is written when it is adopted. The research record is `docs/research/spec-6-7-owner-decisions.md`.

## Dependencies added

None. Each engine, library or dataset gets its own record, with its licence and how it was checked, when an annex adopts it.
