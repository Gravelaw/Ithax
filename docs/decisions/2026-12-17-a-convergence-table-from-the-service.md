# The interval-shrinkage chart reads a table the service computes

## Status

Accepted, 2026-12-17, M21a. Judge decision (owner-delegated) on #548, option A; recorded in
M21a's first pull request (#269).

## Context

The chart of the likely range against the number of repeat runs needs Student's t quantile for each
number. The interface has no source for it. #548 offered a `convergence` table from the service
(A), a table of quantiles in the interface (B), or no chart (C). Spec 2 "Statistic definitions"
says that no table of quantiles is hard-coded, which rules out B.

## Decision

- `GET /v1/runs/{rid}/tables/convergence` is computed when asked from `replications`; nothing is
  stored in the run folder, so old runs have it too.
- Columns, in order: `scenario`, `metric`, `replications` (k, from 2 to N), `n` (the values that
  are not NaN among those k), `mean`, `half_width`, `unit`. An undefined value is `null`, or empty
  in CSV.
- The first k are the k lowest replication numbers of the scenario. Rows keep the `replications`
  table's order of scenarios and metrics, then go by k.
- Each row is `ithax.runs.statistics.estimate` over those k values at the run's `confidence`, so the
  last row equals the summary's metric exactly.
- The name is kept out of the stored tables' names. A run without a `replications` table answers as
  that table does.
- The interface asks for it only when the chart is shown. The caption does not present the curve as
  a rule for stopping, and "about n would do" is read from the `not_enough_runs` finding.

## Consequences

- Spec 1 "Tables for the `process` domain" and spec 3 "Endpoints" and "Results" change with the
  code (#269), and `tests/compat` records the answer.
- Reopened if the last row cannot equal the summary for some kind of run, if a large run's answer
  holds up Results, or if a rule for stopping is wanted.

## Dependencies added

None.
