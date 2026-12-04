# E197: a whole number a float cannot hold exactly, in an optimization model

## Status

Accepted, 2026-12-04, M20 (#259). A reading (guide rule 5); reversible.

## Context

M5's "Left" (AKS-108) and the guide's M20 row: "A whole number too large for a float to hold
exactly has its own validation code". The loader accepts any JSON integer
(`strict_json.is_finite_real`); HiGHS solves in floats. 10**400 in an `rhs` loaded and then
stopped `translate` with an `OverflowError` (E190), and 2**53 + 1 loaded and was solved as
2**53 without a word.

## Decision

- "Cannot hold exactly" is read literally: `float(n)` overflows or differs from `n`
  (`strict_json.floats_exactly`). 2**53 + 1 and 10**400 are E197; 2**60, which a float holds,
  loads. This is wider than "above 2**53", which would refuse numbers HiGHS receives
  unchanged.
- Only `optimization` numbers are checked (coefficients, bounds, `rhs`, table values), where
  each is reported at its own path. A `process` model's whole numbers (a capacity, a seed)
  are used as Python integers by SimPy, so they are exact; they are not E197.
- A sum of coefficients of one expanded variable that is an inexact whole number (2**60 plus
  1) is E197 at the term's `coefficient`; a sum too large for a float at all stays E123
  (review of PR #53).

## Consequences

- Spec 1 "Validation issues" E197; a fixture `E197_whole_number_too_large_for_a_float.json`.
- `strict_json.floats_exactly`; the loader's `exact`; `indexed.CoefficientTooLarge.inexact`.

## Dependencies added

None.
