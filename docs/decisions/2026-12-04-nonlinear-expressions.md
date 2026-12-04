# Nonlinear expressions as a node tree, and a default engine per domain

## Status

Accepted, 2026-12-04, M20 (#348). A reading (guide rule 5); reversible. Told to the
orchestrating session before the work, since spec 1's engine selection is shared.

## Context

The guide's M20 row runs nonlinear and mixed-integer nonlinear models on SCIP (judge
decision on #291, `2026-12-03-nonlinear-engine.md`), and requires that a function SCIP
cannot handle is refused with an issue code, never approximated. The model format had only
linear coefficients. Spec 1's engine selection takes the one installed adapter of a domain
and gives E102 when there are several and `run.engine` is absent, so a second
`optimization` adapter would have made every existing optimization model E102.

## Decision

- **Expressions.** An `expression` in the objective or a constraint, added to `linear` and
  `terms`: a JSON node tree of numbers, variables, `sum`, `product`, `divide`, `power` by a
  plain number, and `exp`, `log`, `sqrt`, `abs`, `sin`, `cos` (the functions SCIP 10's
  expression handlers take, and the SCIP driver of #369 builds). A tree, not a text formula,
  so there is no parser to write and each node has a JSON pointer for its issue. Anything
  else is E520 (M20's block, `2026-12-04-validation-code-blocks.md`); an unknown variable is
  E175. Format 0.5: 0.4 closed when #371 merged, so each later addition takes the next
  minor (the orchestrating session's ruling of 2026-12-04).
- **Default engine.** When several installed adapters take a domain and `run.engine` names
  none, the domain's default runs it: `highs` for `optimization` (`process` has none). A
  nonlinear model names `"engine": "scip"`; HiGHS refuses an expression with E300 (its own
  code) and a hint to name `scip`. Choosing the engine from the model's content would hide
  which solver answered, and SCIP's answers for linear models would differ in tolerances.
- An expression under a constraint's `for` is repeated unchanged; indexing inside an
  expression is not part of this change.

## Consequences

- Spec 1 1.9: "Top-level keys" (the default) and "Nonlinear expressions"; E520.
- `ithax.model.Expression`; the loader's `expression`; E175 in expressions; E179 counts an
  expression; `DEFAULT_ENGINES`; `HighsAdapter.validate`.
- The SCIP adapter that runs these models follows in its own PR.

## Dependencies added

None.
