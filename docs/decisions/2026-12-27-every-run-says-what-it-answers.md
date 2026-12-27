# Every run says what it answers

## Status

Accepted, 2026-12-27: reversible readings (guide rule 5) made while building #595, on
`2026-12-17-ux-redesigns.md` ("Answer first"), which the owner accepted.

## Context

The record of 2026-12-17 asks for a finding `answer` that states a model's key measure, and a
finding `busiest` below the bottleneck's threshold. Built word for word, two sentences came out
wrong or twice.

## Decision

- **The words of a key measure are a sentence with "…" for the value**, as the labels of
  `inputs` have. "{words} {value} on average" fits a wait, and neither a cost ("The plan costs
  £2,690."), a share ("The machine is available 89.9% of the time.") nor a count.
- **`answer` states one measure.** The spec had the busiest server's utilization follow it. The
  headline gives the first `unstable`, `bottleneck`, `pool_use` or `busiest` finding as the
  reason, which says the same.
- **A search and a plan answer by their `optimization_result`.** An `answer` beside it would
  state the same number again. A plan whose template has words for its goal has both, since
  "The plan costs £2,690." says what the number is.
- **An idle pool does not silence `busiest`**, and is no reason in the headline: it does not say
  what holds the work up.
- **The threshold of `busiest` is that of `idle_capacity`** (0.30). On the twelve templates and
  their exercises it names the till (0.75, 0.37), the machine (0.56, 0.53), the pickers (0.77,
  0.67) and the clinic's nurses (0.80, 0.53), each the station its lesson is about, and is
  silent where `bottleneck` names the line's welder.
- **The words are for the template's own model.** A project keeps its `meta.template` for good,
  so once its blocks, connections or transitions differ from the template's, "Customers wait …
  on average" may leave out a wait at a new station; the answer is then the neutral one.
  Numbers may change. What a changed number means cannot be seen: a product mix whose profits
  are overwritten with hours still "earns £…", until a project can name its own key measure.
- **The headline's reason is also what makes the number doubtful**: `lost_items`, `below_zero`
  and an `unfinished` that warns, which led the page before.
- **The service reads `template.json` and `model.json` of the template** each time a run's
  results are asked for: checking the whole package takes longer and changes nothing of it.

## Consequences

- A template package without `key_measure` is refused (E195). No user could add one before.
- `/v1` and MCP give two more `rule` values, and other text for `not_enough_runs`.
- A template that is changed later changes the words of the runs already made, not their numbers.

## Dependencies added

None.

### Added on 2026-12-27, the rest of the page

- **The notation says which values open the results of a run in steps.** The council asked for a
  layout for each domain, chosen as the drawing is. The registry of notations names the measures:
  a stock's value, or how many are in each state of a population. The results alone do not tell a
  stock from an auxiliary, so the model that ran is read. A domain that names none has no such
  chart. Four at most share it, as many as the theme has colours and marks to tell apart.

- **Only the run id and the engine are folded.** The order of 2026-12-17 ends in "the details,
  folded". The tables after the charts keep their headings and stay open: they are what a reader
  who checks an answer looks for, and each long one is already shown in part.
