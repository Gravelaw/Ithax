# A constrained search states no correct-selection guarantee

## Status

Accepted, 2026-12-03, M17. Judge decision (owner-delegated, 2026-12-03) on #301, option B,
under `2026-12-03-judge-delegation.md`. M18 builds it (#108).

## Context

Row 6 of the rule proposed in `docs/research/spec-2-ranking-and-selection.md` ran Batur and
Kim's feasibility check before selection. #301 asked how, given that the note read Batur and
Kim as assuming independent sampling while Ithax confirms on common random numbers. Options:
A, feasibility on independent per-candidate streams; B, no guarantee for a constrained
search; C, Batur–Kim on CRN with its independent constant.

## Decision

Option B. A constrained search uses today's confirmation, judges its constraints on the
confirmed means, and states no guarantee.

The judge's reasoning: option A's premise was wrong. F_B is valid on CRN, with
β = α/(ks) under dependence, a Bonferroni bound over k systems and s constraints. But any
feasibility guarantee also needs a tolerance ε per constraint, a new setting the owner has
never seen. Conditions:

1. **Wording.** For a constrained search with δ: "No correct-selection guarantee: this search
   has constraints. The constraints were checked on the confirmed averages." The reason also
   goes in `selection`.
2. **No F_B without ε.** F_B is not run with the independent constant, and no feasibility
   claim is made without ε.
3. **The corrections are recorded:** F_B needs ε per constraint, and its constant under CRN is
   α/(ks) (here, and in the D1 note).
4. **Follow-up.** A non-blocking "Owner decision" issue for a later milestone: an optional
   per-constraint tolerance, then F_B on the same CRN replications with β = (α/2)/(ks), and KN
   at α/2 with the original k; Andradóttir and Kim (2010) to be read first.
5. **Optional, not a gate.** A constraint whose bound lies inside the confirmed mean's
   confidence interval may be flagged "too close to call", using `half_width`.

## Consequences

M18 builds the wording and the `selection` reason; the follow-up issue, #304, holds the
per-constraint tolerance for a later milestone.

## Dependencies added

None.
