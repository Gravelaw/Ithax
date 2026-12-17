# A derived convergence table, computed by the service when asked

## Status

Accepted, 2026-12-17, M21 (#269). Judge decision (owner-delegated) on #548, option A; this
record states how it was built.

## Context

#269's interval-shrinkage chart needs, for each number of replications k from 2 to N, the
interval the run would have reported after k replications. Each point needs Student's t
quantile, which spec 2 "Statistic definitions" takes from `scipy.stats.t.ppf` with no table
hard-coded. The judge chose a `convergence` table computed by the service (#548).

## Decision

- `ithax.runs.statistics.convergence(replications, confidence)` gives the table, columns
  `scenario`, `metric`, `replications`, `n`, `mean`, `half_width`, `unit`, in the
  `replications` table's scenario and metric order, then k. "The first k" are the k lowest
  replication numbers, so a search's confirmation (numbered from `search.replications`) is
  read the same way.
- The row at k = N is `estimate` itself, so it equals `summary.json` exactly. The rows before
  it use the same formula with cumulative sums of the values less their mean (no
  cancellation), because `statistics.stdev`'s exact rational arithmetic for every prefix took
  1.61 s for 1,000 replications of 20 metrics in 2 scenarios; the cumulative form takes
  0.20 s for the same table (`time_convergence.py` in the session's scratch folder, run
  2026-12-17). Each t quantile is computed once per n.
- `runs.tables.DERIVED_TABLE_NAMES` holds `convergence`, apart from `TABLE_NAMES`, so
  `write_tables` and "Identical runs" do not change; the route reads `replications.parquet`
  and the summary's `confidence` and writes nothing.
- A missing or unreadable `replications` table, a table without its columns, or a summary
  without a confidence above 0 and below 1 is 404 with E185, as an unreadable table is.

## Consequences

- Spec 1 "Tables for the `process` domain" and spec 3 "Endpoints" name the table, with dated
  lines; `tests/compat` records `get-table-convergence`, the other records unchanged.
- The chart that reads it follows in its own change (#269).

## Dependencies added

None.
