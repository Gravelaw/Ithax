# statsmodels 0.15.0 is a dependency, for comparing groups and for regression

## Status

Accepted, 2026-12-25, M36 (#948, under #905). Applies `docs/decisions/2026-12-25-m36-calculators.md`
and `docs/research/m36-statistics.md`. Reversible: only `ithax.calculators.comparing` and
`ithax.calculators.regression` import it.

## Context

Guide rule 7 allows no estimator of our own. SciPy has Welch's test for two groups and a line
through one factor. It has no Welch test for more than two groups, no Games-Howell intervals and no
regression on several factors with intervals.

## Decision

- **statsmodels answers `compare_groups` and `linear_regression`**, in the calculators' child process
  (20 seconds, 1 GiB). It is imported when one of the two is asked for, since the import takes one to
  four seconds; its warnings are silenced around the import and the call.
- **At most ten groups are compared each with its own spread.** An interval with its own degrees of
  freedom takes up to 0.2 s: ten groups have 45 pairs (3 to 11 s measured), and 20 have 190 (23 to 34 s),
  past the limit. With the same spread, 20 groups take under a second.
- **Values are shifted and scaled before the fit**, and a factor that the others give to within 10⁻¹⁰ of
  its size is refused: what is left of it is rounding.
- **What it needs is installed whole**: patsy, formulaic, interface-meta and narwhals. All are Python
  alone, and statsmodels imports patsy and formulaic itself.

## Consequences

- The Linux package gains five distributions.
- A new version is checked by NIST's certified values, a published Games-Howell table, and Welch's test
  written out from his paper in the tests.

## Dependencies added

Read from the installed distributions on 2026-12-25: statsmodels 0.15.0 (BSD-3-Clause, the parts it
bundles too), patsy 1.0.3 (BSD-2-Clause, and PSF-2.0 for `patsy.compat`), formulaic 1.2.2 (MIT),
interface-meta 2.0.1 (MIT), narwhals 2.31.0 (MIT).

Later, 2026-12-25 (#948): a factor is refused when what the others leave of it is under 10⁻⁸ of its size, or
only the rounding of the numbers given. 10⁻¹⁰ let through sums written with a few decimals.

Later the same day (#951): at most eight groups are compared each with its own spread, not ten. The 45
pairs of ten took more than the 20 s on a Windows runner once.
