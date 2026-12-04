# JSON nesting is limited to 64 levels, reported as E100

## Status

Accepted, 2026-12-03, M17. Judge decision (owner-delegated, 2026-12-03) on #290, under
`2026-12-03-judge-delegation.md`. Not yet built: #247 builds it.

## Context

P22 item 3 asks `ithax.strict_json.read_json` to refuse JSON nested past a fixed depth, so
the recursive walkers in `src` have a proven bound, instead of relying on catching
`RecursionError` (#247). Spec 1 "Validation" maps nesting "deeper than the JSON reader allows"
to E100, about 1,000 levels today. A lower limit stops a file nested between it and today's
limit from loading, which touches the compatibility rule. The deepest of the 178 JSON files in
the repository is 7 levels. Options: A, 64 levels; B, 512 levels; C, no fixed limit.

## Decision

Option A: 64 levels, E100.

The judge's reasoning: the deepest file here is 7 levels, so 64 costs nothing; a small fixed
bound gives the walkers a provable depth, which is P22's point; spec 1 already maps too-deep
nesting to E100, so no new code enters the API. The judge's conditions:

- spec 1 "Validation" states the number and how depth is counted (each object or array is
  one level; the top-level value is level 1), with a dated changes line;
- the depth check does not itself recurse; the `RecursionError` catch in `read_json` stays as
  a backstop;
- `encode_json` enforces the same limit;
- tests: 64 levels loads; 65 gives E100 with a hint that names the limit; the
  `tests/compat/models` corpus still loads;
- the summary says whether any walker can be reached by JSON that does not pass through
  `read_json` (for example `/v1` request bodies), and bounds each one the same way or lists it.

## Consequences

#247 changes spec 1 "Validation", `strict_json` and its tests, and lists the walkers.

## Dependencies added

None.
