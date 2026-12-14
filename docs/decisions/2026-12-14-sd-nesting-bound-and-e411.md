# System dynamics nesting bound of 32, and E411 for a model the engine cannot take

## Status

Accepted, 2026-12-14, M23 (#440, reviews of PR #486). Supersedes item 3 of
`docs/decisions/2026-12-06-system-dynamics-expressions.md` (nesting deeper than 64 levels
is E404) for its bound only. Reading (reversible, guide rule 5): E411 is the next free
code in spec 5's table; the orchestrating session may assign another.

## Context

Validation accepted expressions nested up to 64 levels, but PySD 3.14.3, which runs them,
raised RecursionError from 40 nested calls or powers and from 48 unary minuses. Within any
bound, PySD's parser and CPython's compiler still have limits of their own. Measured by
bisection over `PysdAdapter.run` in a plain Python 3.13.18 process with PySD 3.14.3
(`level` the stock): `1 * (` nested around `+ 1` from 21 levels, `(` around `* 2 - 1` from
22, a chain `a_i = a_(i+1) + 1` from 494 components, and a flat sum from 9,995 terms each
raised RecursionError or SyntaxError, which ended the run as an engine error. The seventh
review measured 9,990 terms on Python 3.12, and 480 components and 20 levels under pytest,
so the limits are approximate: they move with the Python version and the stack depth.

## Decision

1. **Nesting deeper than 32 levels** (parentheses, calls, unary minus, powers) is E404. Parentheses,
   calls, unary minus and powers each run at 32 when nested bare
   (`test_the_deepest_nesting_runs_and_one_more_is_e404`); operators at each level, such as
   a product of sums, can reach E411 from about 20 levels (item 2).
2. **E411** (run): a model that validation accepts but that PySD's parser, CPython's compiler
   or the checked module's rewrite cannot take stops its run before the first step with an
   issue, naming the component when it is known. The adapter turns every RecursionError and
   SyntaxError from translating, rewriting, loading or running the model into it, in one
   place (`ithax.engines.system_dynamics.checked.TooDeep`).
3. The checked module folds every run of two or more operations into one call, so it never
   nests deeper than the expression.

## Consequences

- A model never ends a run with an engine error for being too deep or too long; the
  property `tests/properties/test_sd_runs_never_raise.py` draws expressions with calls and
  operators at each level up to the bound and checks that a run ends "done" or with E409 or E411.
- The exact limits are PySD's and CPython's, so E411's message gives them as approximate.

## Dependencies added

None.
