# A run's table is read in a child process, under 4 GiB and 300 s

## Status

Accepted, 2026-12-23, M23h (#561). Reading (reversible).

## Context

`GET .../tables/{name}` read a run's Parquet file in the service's process. #563 bounded what
is decoded, but a damaged file can still abort pyarrow, and with it the service: 18 of 8,710
byte-flipped tables did, and one changed byte in a 1,540-byte table is enough.
`docs/research/m23h-decode-worker.md` proposed 4 GiB and 60 s for the child.

## Decision

- **The read moves whole** into `ithax.service.run_table_child`, started by
  `bounded_child.run_child`: the footer check, the counts of #563 and the writing of the JSON
  or CSV. The service passes on the text and never builds the rows.
- **The answer** is a JSON line, the text's length or a refusal, then the text: at most
  256 MiB, the most the cells may take, and 160 bytes for the names and numbers of each of
  2,000,000 rows. The parent checks the length.
- **4 GiB and 300 s, not 60 s.** A table that is served took 47 s on a loaded machine; a
  60 s limit would refuse it on a slower one. 300 s is the limit of the other child.
- **What is asked goes on standard input**: the file's path is text the user supplies.
- **What is known is said.** A missing file, one the system will not open and a child that
  could not start each have their own words; "damaged, or needs more memory" is for the ends
  whose cause is not known (review of PR #678).
- **`runs.snapshots.read_snapshot` is removed.** Only tests called it. No product code reads a
  snapshot back.

## Consequences

Measured in WSL 2 (6 cores, Python 3.13, pyarrow 26.0.1) while other work held the load near
15, so times are high. The peak is the child's resident memory.

| Table | Form | Time | Answer |
|---|---|---|---|
| 2,000,000 rows as a run writes them | JSON / CSV | 12.2 / 11.6 s | 196 / 90 MiB |
| 60,000 different texts of 4,090 bytes | JSON / CSV | 9.2 / 9.8 s | 238 / 235 MiB |
| 2,000,000 different texts of 92 bytes | JSON / CSV | 47.0 / 19.8 s | 316 / 209 MiB |

The largest peak among them is 2,099 MiB, so 1 GiB would refuse tables that are served.

What the child adds to one table: 0.32 s at best and 0.58 s in the median for 100 rows, 0.28 s
of it processor time.

A remote host's results are read by an adapter's `collect`, and leave the service's process
with #565. How many children may run at once is #655.

## Dependencies added

None.
