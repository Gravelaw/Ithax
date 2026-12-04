# Guide rule 7 allows one bracketing root finder and engine-only field transfer

## Status

Accepted, 2026-12-04, #121 (specs 6 and 7 research). Judge decision (owner-delegated) on #310, under `2026-12-03-judge-delegation.md`; the owner may overrule it. The issue's default would have applied on 2026-12-05.

## Context

Spec 6 0.3 met three cases rule 7 did not settle: implicit published formulas (Sims's roll force with Hitchcock's flattened radius), field transfer between meshes in annex D, and weak-form engines (FreeFEM, FEniCSx, NGSolve). Options: A, a wrapped SciPy scalar root finder, transfer only by an engine, weak-form engines as research instruments; B, as A with nodal interpolation in Ithax; C, closed forms only and transfer only by an engine. The judge read the issue text and the research notes at #303's head; spec 6 0.3 and the council's disposition (`docs/research/spec-6-7-council.md`) were not in a ref it could read.

## Decision

Option A in substance, with stricter text; B and C rejected. Rule 7 is replaced by the judge's text.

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

## Consequences

Applied in #319: Build guide rule 7 replaced by the judge's text, with a dated line; spec 6 "Annex D" (the build is the orchestration, with a transfer benchmark gate per method); spec 7 rule 6 and the Rolling group. The TID251 ban on `scipy.optimize`, `scipy.interpolate`, `scipy.integrate` and `scipy.spatial` outside the helper lands with the first implicit calculator. The research record is `docs/research/spec-6-7-owner-decisions.md`.

## Dependencies added

None. Each engine, library or dataset gets its own record, with its licence and how it was checked, when an annex adopts it.
