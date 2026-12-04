# No per-constraint tolerance for now; a constrained search keeps #301's option B

## Status

Accepted, 2026-12-03, M17. Judge decision (owner-delegated, 2026-12-03) on #304, option B,
under `2026-12-03-judge-delegation.md`. Builds on `2026-12-03-constrained-search-selection.md`.

## Context

#304, the non-blocking follow-up to #301, asked whether a constrained search should gain an
optional tolerance ε per constraint so that it could state a feasibility guarantee (option A:
Batur and Kim's F_B, then KN), or keep #301's option B (no guarantee).

## Decision

Option B, for M18 and 0.x. No `tolerance` now. Option A stays possible later, only in the
corrected form below.

Conditions for M18:

1. Build #301's option B unchanged: no `tolerance` key, no reserved name, no feasibility
   claim. Format 0.4 carries only `search.indifference_zone`.
2. This record, and the corrections below in the D1 note's Corrections section. No spec
   change.
3. The "too close to call" flag stays optional (#301); if built, it is only a flag, never
   worded as a guarantee.

The judge's corrections to #304's text:

- (a) "State both guarantees" is wrong: F_B may pass a candidate within ε of a bound, and it
  can win KN. The valid claim is one combined statement: "If the best candidate that meets
  every constraint with at least its tolerance to spare beats, by at least δ, every other
  candidate that is not outside a constraint by more than its tolerance, it is selected with
  probability ≥ 1 − α. A candidate within a tolerance of a bound may be judged either way."
- (b) "F_B then KN" needs a stated data rule: screen both simultaneously from n₀, or give KN
  fresh replications. KN starting late on reused replications is not covered by the bound.
- (c) Andradóttir and Kim (2010) covers one constraint only, with sequential and simultaneous
  forms, neither uniformly better, so "may need fewer replications" is not established. For
  more than one constraint the reference is the Healey–Andradóttir–Kim follow-up, cited from
  memory by the judge, to be verified.
- (d) β = (α/2)/(ks) and KN at α/2 with the original k are correct (union bounds hold under
  CRN dependence); any split α₁ + α₂ = α works.
- (e) The "too close to call" flag is optional in #301, not part of option B.

A later milestone that takes up option A first needs a research note that reads both papers
in full and gates on a published worked example; and: tolerance all-or-nothing per search,
with a unit converted at load; an additive minor format version with compatibility tests;
loader error codes through `real_in`; per-candidate, per-constraint decisions in the result;
a macro-replication PCS test that includes a case inside the tolerance band.

## Consequences

M18 builds `2026-12-03-constrained-search-selection.md` as written. Nothing else changes.

## Dependencies added

None.
