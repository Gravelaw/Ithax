# SCIP from the PySCIPOpt wheel runs nonlinear and mixed-integer nonlinear models, out of process

## Status

Accepted, 2026-12-03, M17. Judge decision (owner-delegated, 2026-12-03) on #291, under
`2026-12-03-judge-delegation.md`.

## Context

Owner decision B1 (2026-11-13, `docs/DECISIONS.md`) adds nonlinear (NLP) and mixed-integer
nonlinear (MINLP) objectives in Phase 2 after an engine trial; the guide's M20 row runs them
"on the engine M17 chose". #291 offered: A, SCIP through PySCIPOpt; B, Pyomo with SCIP and
Ipopt; C, Ipopt only. The trial is `docs/research/spec-2-nonlinear-engine-trial.md` (#294).

## Decision

Option A, with changes: SCIP from the PySCIPOpt wheel is the only NLP and MINLP engine; no
separate Ipopt and no cyipopt. Building the model through Pyomo (as the HiGHS adapter does) or
through PySCIPOpt's own API is a reversible reading for M20.

The judge's reasoning and two corrections to the issue: the wheel's `libscip` bundles Ipopt,
MUMPS, METIS, CppAD, Nauty, sassy and SoPlex plus libgfortran and libquadmath, while the wheel
carries only PySCIPOpt's MIT licence, and Ipopt's EPL-2.0 is not GPL-compatible unless a
secondary licence is designated; and the HiGHS adapter does build through Pyomo. Its
conditions, and where each stands:

1. The trial note inventories every compiled-in component with its version and licence,
   checked against the upstream file, and whether Ipopt designates a secondary licence: done
   (the note's table; Ipopt 3.14.19's `LICENSE` designates none).
2. Spec 1's engine licence rule applies as written: not every component is shown compatible
   with AGPL-3.0 for a combined work, so the adapter is `invocation: process`. The service and
   the worker never import `pyscipopt`; SCIP runs in a separate process that exchanges files.
   This is met cleanly, so condition 3 (a new owner question if not) does not arise. The
   bundled Ipopt, and MUMPS's CeCILL-C, join F4's list for the deferred legal review.
4. The Linux package adds these components to its licence list, with notices and source
   pointers, and `pytest -m package` solves a small NLP and a small MINLP with no network (M20).
5. Wheels exist for CPython 3.12 and 3.13; the trial's NLP and MINLP cases with known optima
   solved (HS71, the six-hump camel, and two enumerated MINLPs).
6. Spec 2's status mapping: `optimal` only when SCIP proves it, otherwise `feasible` with the
   gap; a function SCIP cannot handle is refused with an issue code and never approximated
   (rule 7). M20 writes this into spec 2.
7. Had the trial failed, #291 would have been updated; it did not.

## Consequences

- M20 builds a `scip` adapter with `invocation: process`, its spec 2 section and status
  mapping, and the package's licence entries.
- Nothing is installed or imported by M17; the trial ran in a scratch environment.

## Dependencies added

None yet. Recorded for M20, which adds them (versions as found in the trial, 2026-12-03):

| Name | Version | Licence | How checked |
| --- | --- | --- | --- |
| PySCIPOpt | 6.3.0 | MIT | the wheel's `LICENSE`; PyPI JSON |
| SCIP (in the wheel) | 10.0.2 | Apache-2.0 | `LICENSE` and `CHANGELOG` at tag `v10.0.2` |
| SoPlex (in the wheel) | 8.0.2 | Apache-2.0 | `LICENSE` on `scipopt/soplex` |
| Ipopt (in the wheel) | 3.14.19 | EPL-2.0, no secondary licence | `LICENSE` at `releases/3.14.19` |
| MUMPS (in the wheel) | 5.x | CeCILL-C (not yet read from MUMPS's file) | to check in M20 |
| METIS (in the wheel) | unknown | Apache-2.0 | `LICENSE` on `KarypisLab/METIS` |
| Nauty (in the wheel) | 2.8.8 | Apache-2.0 | its home page |
| sassy (in the wheel) | 2.1 | MIT | `LICENSE` on `markusa4/sassy` |
| CppAD (in the wheel) | 20180000.0 | EPL-2.0 OR GPL-2.0-or-later (current readme) | 2018 notice to check in M20 |
| zlib (in the wheel) | 1.2.11 | Zlib | to check in M20 |
| libgfortran, libquadmath | GCC's | GPL-3.0 with the GCC Runtime Library Exception; LGPL-2.1-or-later | to check in M20 |
