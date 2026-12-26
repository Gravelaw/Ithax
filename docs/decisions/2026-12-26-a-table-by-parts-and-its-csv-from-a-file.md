# A table by parts, and its CSV from a file

## Status

Accepted, 2026-12-26, M21a (#606). Reading (reversible).

## Context

The service read a run's table whole, and refused one of more than 2,000,000 rows. 200 servers in 30
replications already pass that, so a finished run showed no chart over time and had no CSV.

## Decision

- **A part is asked for by name, then thinned, then paged**: `scenario`, `replication` and
  `metric`; `points`; `offset` and `limit`. The limits count what is answered, not the file.
- **`points` chooses rows by their place, never their value**, so replications with the same sample
  times keep the same ones and the average at a time is still over all of them. A peak between two
  of them can be missed; Results says when not every recorded time is shown. A chart that keeps
  the extremes (largest triangle, or a band) was not chosen: it keeps other times for each
  replication.
- **Results asks for one value at a time**, at most 401 points of each repeat run, and fewer when
  there are more than 2,500 (the one beyond 400 tells whether there are more times). It learns the names from one replication's last rows.
- **CSV goes to a file.** The child writes a batch at a time into a temporary file of the service's,
  sent once it is whole. Passing the rows on as they are written was not chosen: a fault half way
  would be a cut file with status 200, and a slow reader would hold a decode worker's turn.
- The list of a run's tables and files with their kinds and sizes, the third item of #606, is
  #604's, as the council's review said.

## Consequences

Measured on 4 cores with the over-time table of 1,000 servers in 30 replications, 12,006,000 rows in
115 MiB:

| Asked for | Time |
|---|---|
| One value, 400 points of each replication | 1.6 s |
| The names | 1.3 s |
| 1,000 rows from row 11,900,000 on | 0.3 s |
| Every value, 2 points of each replication | 4.7 s |
| The whole as CSV, 643 MiB | 46 s |

`points` holds the rows it chooses from: at most 2 GiB in these, of the 4 GiB the child may use, so
one far longer needs a name with it. A CSV needs its size free on the temporary folder's disk.

## Dependencies added

None.
