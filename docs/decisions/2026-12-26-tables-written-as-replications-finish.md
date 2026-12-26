# A process run's tables are written as its replications finish

## Status

Accepted, 2026-12-26, M21a (#813). Reading (reversible).

## Context

1,000 blocks run 30 times over 24 h record 12 million over-time values. Each was a row of Python
objects until the end of the run, so the run ended at the 4 GiB limit after its last replication
and kept nothing (PRF-1).

## Decision

- A worker returns a replication's samples as arrays: 8 bytes a value.
- The adapter writes both Parquet files as replications finish, in scenario and replication order.
  One that finishes early waits in memory as arrays until those before it are written, so the
  files do not depend on the number of workers. A row group holds whole replications; short ones
  share a group.
- `Results.tables` is a mapping. The process adapter's reads a table when it is asked for, and the
  manager copies the file and checks the warm-up a row group at a time. An adapter that returns a
  dictionary of tables works as before.
- The budget is 60 s and 1,500 MiB on 4 cores, checked every night. The council proposed 30 s;
  the run takes 22 s here, and slower machines need the room.

## Consequences

- The numbers of a run do not change.
- The interface still refuses a table over 2,000,000 rows until #606.
- A run stopped by a limit or a cancel still keeps nothing; the next pull request for #813 changes
  that.

## Dependencies added

None.
