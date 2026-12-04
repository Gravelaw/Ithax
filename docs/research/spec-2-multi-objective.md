# Spec 2 research: weighted sum and ε-constraint for mathematical optimization (B1, #349)

## Question

Owner decision B1 combines several objectives by weighted sum, by ε-constraint or by Pareto
search, with a trade-off-front view. For `optimization` models solved by HiGHS, how is each
point of the front computed, without writing an optimizer (guide rule 7)?

## Finding

- Both methods are scalarizations: each point is one single-objective linear program, solved
  by HiGHS as any model is (Miettinen 1999, chapters 3.1 and 3.2).
- **Weighted sum** minimizes a weighted sum of the objectives. It finds only supported
  Pareto points; for a linear program, the front's corners (Miettinen 1999, theorem 3.1.1
  and the remarks after it). Objectives of different scales need normalization by their
  ranges, from a payoff table.
- **ε-constraint** (Haimes, Lasdon and Wismer 1971) optimizes one objective with the others
  bounded. It reaches unsupported points too; a plain ε-constraint may return weakly
  Pareto-optimal points, which a small augmenting sum of the other objectives avoids
  (Mavrotas 2009, AUGMECON: lexicographic payoff table, range-scaled augmentation).
- The nadir is estimated from the payoff table; for two objectives it is exact, for more it
  may be off (Mavrotas 2009, section 2), which only moves the grid of ε values.

## Sources

- Haimes, Y. Y., Lasdon, L. S. and Wismer, D. A. (1971). On a bicriterion formulation of the
  problems of integrated system identification and system optimization. *IEEE Transactions
  on Systems, Man, and Cybernetics* SMC-1(3), 296–297.
- Miettinen, K. (1999). *Nonlinear Multiobjective Optimization*. Kluwer.
- Mavrotas, G. (2009). Effective implementation of the ε-constraint method in
  Multi-Objective Mathematical Programming problems. *Applied Mathematics and Computation*
  213(2), 455–465.

## Decision

`docs/decisions/2026-12-04-trade-off-front.md`: a payoff table solved lexicographically,
weighted sum over a simplex grid with range scaling, ε-constraint over an even grid from
ideal to nadir, an augmenting term of 10⁻⁶ times every scaled objective, non-dominated
points kept.

## Tested

`tests/engines/optimize/test_trade_off.py` and the benchmark `benchmarks/trade_off` (a front
derived by hand): ε-constraint gives its five points, weighted sum its three corners. Not
tested: more than two objectives against a known front; integer programs (the same code,
each point a MIP solve). Miettinen's and Mavrotas's texts are cited from memory of their
standard results, not re-read for this note.
