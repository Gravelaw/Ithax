# The agent types and their checks

## Status

Accepted, 2026-12-14, M23 (#439, under #285). Readings of spec 5 "Agent-based models" (reversible, guide rule 5).

## Context

Spec 5 gives the `population` and `transition` types and their settings, with E402 for states that do not fit. It does not say whether `count` and `initial` take a parameter, how each case of E402 is reported, or what a population's measures are called.

## Decision

1. **Counts are written out.** `count` and the values of `initial` are whole numbers and never `{"$param": id}`: they must sum (E402), and a scenario or search that varied one would break that sum. `rate` takes a parameter, as spec 5 says.
2. **E402** covers `initial` counts that do not sum to `count`, a key of `initial` that is not a state, and a transition's `from`, `to` or `contact` that is not a state of its population. A state that is not an identifier is E111, and one given twice is E110, since a state names a measure. A transition's `population` that names no population is E124, as any setting naming a component.
3. **Measures.** A population's measures are `<population>.<state>`, one per state, in the order of `states`, each with the stepped statistics (`final`, `max`, `min`, `time_of_max`, `mean`). A transition has none.
4. **Ranges.** The catalogue's minimums (`count` at least 1, `rate` at least 0) are checked in stepped models: `range_issues` is now applied to them in `ithax.model.validation.passes.PASSES`.

## Consequences

- `tests/model/test_agents.py` and `tests/model/test_validation_passes.py` cover each case.
- The Mesa adapter (#441) runs these types.

## Dependencies added

None.
