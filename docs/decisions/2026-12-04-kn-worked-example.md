# KN's constants are tested against the printed formula; no tabulated value was found

## Status

Accepted, 2026-12-04, M18 (#108). Reading (reversible) on condition 9 of
`2026-12-03-ranking-and-selection-rule.md`. The judge (owner-delegated, 2026-12-04) accepted
it on two changes to the tests, a and b below, which are made.

## Context

Condition 9 of the judge's decision on #300 asks for "a published KN worked example or
tabulated constant, cited by page, for η, h² and one elimination trace". A search on
2026-12-04 read Kim and Nelson's WSC 2003 tutorial (pp. 101-112), their 2006 handbook chapter
(Handbooks in OR & MS 13, ch. 17), Kim's WSC 2005 and 2007 tutorials, Goldsman and Nelson's WSC
2001 tutorial and Goldsman's ISyE 6644 and 2010 slides. Each prints the formulas; none prints
a numeric η or h² for KN, nor an elimination trace with its S², N and W values. The (s, S)
inventory example (k = 5, n₀ = 10, δ = 1, 1 − α = 0.95; WSC 2003, section 5, Table 2) gives
only the observation counts (98, 98, 16, 10, 10; 232 in all) and the choice of policy 2, from
data the papers do not print. Nelson's 2013 book and Law's textbook were not readable.

## Decision

- `tests/runs/test_selection.py` checks η and h² against the formula as printed on p. 109 of
  the WSC 2003 tutorial, with one case whose values are whole numbers by hand (k = 2, n₀ = 3,
  α = 0.05: η = 4.5, h² = 18) and the (s, S) example's inputs (η = 0.63497, h² = 11.4294,
  computed, not printed).
- The elimination trace is hand-checked (N_il = 18, W_il(3) = 2.5, W_il(4) = 1.75,
  elimination at r = 4) and a stop at r = max N_i + 1 is checked.
- The gating benchmark is the slippage configuration of condition 9: k = 5, n₀ = 10,
  δ = 0.5, α = 0.05, unit-variance normal systems, independent and with correlation 0.5
  (common random numbers), 2,000 macroreplications each (raised from 400 on the judge's
  recommendation); empirical PCS ≥ 0.95 less three standard errors, 0.935.
- If a printed constant is found later, it is added to the test.
- **Judge's change a.** The k = 5, n₀ = 10, α = 0.05 case is pinned as literals,
  η ≈ 0.63497 (abs 1e-5) and h² ≈ 11.4294 (abs 1e-4), not rebuilt from the implementation's
  own expression.
- **Judge's change b.** `test_eta_solves_the_defining_equation` checks
  ½(1 + 2η)^(−(n₀ − 1)/2) = α/(k − 1) and h² = 2η(n₀ − 1) over k ∈ {2, 5, 100, 500},
  n₀ ∈ {3, 10, 20}, α ∈ {0.01, 0.05, 0.1}. The equation is Kim and Nelson (2001), section 3,
  with c = 1. Its TOMACS page could not be checked: the paper is behind ACM's paywall, and the
  copy found at Northwestern was Tsai and Nelson (2008), whose generic procedure prints the
  same closed form for η with m₀ = 0 and says (Remark 2.2) that it is the c = 1 region of
  Kim and Nelson (2001). The closed form is also on p. 109 of the WSC 2003 tutorial.
- **The (s, S) example's counts** (98, 98, 16, 10, 10; 232 in all) cannot be reproduced,
  because the papers do not publish the data they came from.
- **Exact decisions.** Review of #362 found float range lost in KN's arithmetic three times
  (δ², sums near 1e308, squares and subnormals). KN's decisions are therefore made in exact
  rationals (`fractions.Fraction`), and `tests/properties/test_kn_range.py` compares them with
  a separate transcription of the published procedure. Its cost, measured by a script on 4
  cores (k slippage systems, n₀ = 10, δ = 0.5): 0.8 s in all for k = 100; for k = 500, 8.8 s
  to start and 32.7 s for 196 steps, beside at least 5,000 simulation replications.

## Consequences

Condition 9 is met except for the "published" part of the constant, which has no published
number to match. The orchestrating session may put this to the judge.

## Dependencies added

None.
