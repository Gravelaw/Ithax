# M23h: the decode worker (research note)

Issue #560, before #561 (the decode worker), #562 (the `.xlsx` scan), #563 (the run table) and
#567 (the hostile corpus). Written before the code (guide rule 2, "Decoders of outside
files"), inside the decision already taken
(`docs/decisions/2026-12-17-input-bounds-and-decode-worker.md`): one helper,
`ithax.model.bounded_child.run_child`; `RLIMIT_DATA`, not `RLIMIT_AS`; no new issue code;
`translate` and `collect` in a child under the run's limits. This note measures what that
decision left to M23h and replaces its proposed numbers with measured ones. Each proposal is
a reversible reading; the PRs that build them record what they take.

## Question

The guide's four questions, for openpyxl (`.xlsx` import), pyarrow (Parquet import, run
tables, snapshots, a remote host's results, the adapters' `collect`) and PySD's parser (a
system dynamics model's `translate`):

1. Which process decodes the file?
2. What bounds the decoded memory and the time, measured as peak RSS and wall time on a
   hostile file?
3. What does a native error (an abort, a signal) do to that process?
4. Which corpus of valid and byte-flipped files do the property tests run?

And, from #560: the issue code of a refused decode, how the answer comes back as checked plain
data, and what the worker costs per call on an honest file.

## Finding

### Method

`python docs/research/m23h-trials/measure_decoders.py <out.json> [case ...]`, run in WSL 2
(Ubuntu 24.04, 6 cores, 17 GiB) from the Ithax venv: Python 3.13.18, pyarrow 26.0.1, openpyxl
3.1.5, PySD 3.14.3, with `CHILD_ENVIRONMENT` (Arrow's system allocator, two threads). Each
case decodes the file in a fresh `python -I -c` child, first unbounded (300 s), then bounded:
Parquet at #539's import limits as on `main` (`PARQUET_MEMORY_BYTES` 4 GiB of `RLIMIT_DATA`,
`PARQUET_SECONDS` 300 s), everything else at 2 GiB and 60 s. Peak RSS is the child's own
`ru_maxrss` from `wait4`. The generic Parquet case reads with `pq.read_table` and
`to_pylist()`, as `RunService.table` does today; it has none of the import's `_DecodeBudget`.

Result files, in `docs/research/m23h-trials/`:

- `results-first-pass.json`: the first pass (Parquet bounded at 2 GiB and 60 s).
- `results-rerun.json`: the 8M-row and XMILE rows again. In the first pass the parent had built
  the 8M-row table itself, and a forked child's `ru_maxrss` starts at its parent's RSS, so
  those rows read about 515 MiB too high; from then on every large file is built in a child.
- `results-round-2.json`: Parquet at the real import limits, the run-table sizes, #539's round
  files and the XMILE sizes. Its unbounded 2M-row run table stalled for the whole 300 s once
  (killed, exit −9) while the machine ran three other agents' test suites;
  `results-round-2-2m-rerun.json` is that case alone, 1.91 s. The rows below take the rerun.

### Measured

| Case | File | Wall (s) | Peak RSS (MiB) | End |
|---|---|---|---|---|
| Python, nothing imported | 1 B | 0.01 | 35 | 0 |
| Python importing pyarrow | 1 B | 0.09 | 64 | 0 |
| Python importing openpyxl | 1 B | 0.13 | 43 | 0 |
| Python importing PySD | 1 B | 0.45 | 130 | 0 |
| `.xlsx`, 1,000 rows of 2 cells | 17,617 B | 0.14 | 44 | 0 |
| `.xlsx`, A1, B1 and one cell at XFD row 20,000 | 4,847 B | 3.85 | 44 | 0 |
| `.xlsx`, A1, B1 and one cell at XFD row 100,000 | 4,849 B | 18.4 | 44 | 0 |
| Parquet, 1,000 rows of 2 numbers | 11,219 B | 0.30 | 119 | 0 |
| Parquet, #539's damaged footer | 725 B | 0.29 | 118 | 1, `OSError` |
| Parquet, 8,000,000 repeated rows (zstd), read whole | 74,053 B | 2.73 | 2,821 | 0 |
| the same, under 4 GiB and 300 s | 74,053 B | 2.29 | 2,828 | 0 |
| the same, footer only | 74,053 B | 0.08 | 72 | 0 |
| Parquet, #539's round: 2,000,000 records of one 1 KB string, dictionary-encoded | 216,884 B | 10.7 | 2,609 | 0 |
| the same, under 4 GiB and 300 s | 216,884 B | 12.0 | 2,609 | 0 |
| the same with every stated uncompressed size rewritten smallest (#539's understating footer) | 216,884 B | 11.5 | 2,609 | 0 |
| run table (time, replication, value), 1,000,000 rows | 2,259,621 B | 0.52 | 432 | 0 |
| run table, 2,000,000 rows | 4,816,378 B | 1.91 | 746 | 0 |
| run table, 4,000,000 rows | 10,146,579 B | 4.15 | 1,348 | 0 |
| XMILE, one auxiliary `b*2` | 356 B | 0.95 | 179 | 0 |
| XMILE, an equation nested 5,000 parentheses deep | 10,354 B | 0.77 | 175 | 1, `RecursionError` |
| XMILE, an equation of 2,000 terms | 4,352 B | 2.97 | 191 | 0 |
| XMILE, an equation of 10,000 terms | 20,352 B | 6.30 | 234 | 1, `RecursionError` |
| XMILE, an equation of 50,000 terms | 100,352 B | 22.4 | 557 | 1, `RecursionError` |
| XMILE, an equation of 200,000 terms | 400,352 B | 39.0 | 1,745 | 1, `RecursionError` |

### What the numbers say

- **Process today.** openpyxl runs in the service's import request (`data_files._read_xlsx`).
  pyarrow runs in the service for a run's tables (`RunService.table`, `run_service.py`) and the
  snapshot reads, in each adapter's `collect` (`pq.read_table` of the engine's output in the
  process, agent and system dynamics adapters, called from `runs/manager.py` and
  `runs/targets.py`, in the driving process), and, writing only, in the process runner.
  Parquet import already runs in `parquet_child` under `run_child` (#539). PySD's parser runs
  in the system dynamics adapter's `run`, so already in the run's worker. (Corrected
  2026-12-23, #565: this note said `translate`, in the driving process; `translate` only
  writes the XMILE file, and `run` loads it with PySD.)
- **Memory is the risk for pyarrow; the import's 4 GiB is not a bound for the other reads.**
  A 74 KB file decodes to 2.8 GiB and a 217 KB file to 2.5 GiB, both under 4 GiB, so the
  memory limit alone lets them through. The import refuses them by `_DecodeBudget` (512 MiB
  decoded), which counts what is actually decoded and so also catches #539's understating
  footer: its stated sizes change nothing here, the decode is the same 2.5 GiB. A run table
  needs the same: the footer first (0.08 s, 72 MiB for the 8M-row file) for the row count,
  then a decoded-byte budget while reading, under the child's memory limit.
- **Run-table limits, measured.** A run table read to rows costs about 0.3 KiB of peak RSS a
  row beyond the first million (432 MiB at 1M rows, 746 MiB at 2M, 1.32 GiB at 4M). The proposed
  2,000,000 rows keeps a read under 0.75 GiB and 2.5 s here; 256 MiB of uncompressed size stated
  in the footer is about 11M rows of three 8-byte columns, so the row limit binds first for run tables and the
  byte limit for wide or text tables.
- **openpyxl's risk is time, not memory.** The far-cell workbook stays at 44 MiB while its
  time grows with the far row, about 0.19 ms a row here, so row 1,048,576 would take about
  190 s. Only counting scanned rows and cells (#562) refuses it early; the deadline is the
  backstop.
- **PySD's risk is the expression's size.** PySD parses Ithax's own XMILE, written by
  `translate` from `model.json`; Ithax's parser (`sd_expressions.parse`) already refuses
  nesting deeper than `MAX_DEPTH` (32) with E404, so the 5,000-deep case cannot reach PySD.
  It does not bound an expression's length: 2,000 terms parse in 3 s, 10,000 terms fail in
  6 s with a `RecursionError`, and 200,000 terms (400 KB, within the 8 MiB model limit) take
  39 s and 1.7 GiB before failing.
- **Native errors.** #539 recorded the damaged footer as SIGABRT (exit 134) on its read path;
  with `pq.read_table` the same bytes raise `OSError`. Which one a file causes depends on the
  read path and the version, so every caller treats an exception, a signal and an exit alike.
  A Python `RecursionError` in a deep parse can become SIGSEGV when the C stack runs out first;
  none of these files did, and only a separate process survives either.
- **Cost per call.** An interpreter start and its decoder's import: about 0.1 s for pyarrow or
  openpyxl and 0.45 s for PySD, with 43 to 130 MiB while it lives. Small beside an import, a
  run start or a parse, and acceptable for a run-table read, which happens when a result is
  opened, not per frame.

## Decision (proposed, reversible)

- **One helper, as decided.** `run_child` stays the one way to run a decoder. #561 adds child
  modules beside `parquet_child` for the `.xlsx` import and for reading a run's tables
  (snapshots and a remote host's results go through the same table reader), and a conventions
  test that no module the service process imports imports `openpyxl`, `pyarrow.parquet` or
  `pysd` outside those children. PySD gets no child of its own: its parse is part of
  `run` (corrected 2026-12-23), which runs in the run's child under the run's limits (decision, item 2).
- **Limits** (named constants; the first row is #539's, unchanged):

  | Kind | Memory (`RLIMIT_DATA`) | Deadline | Counted inside the child |
  |---|---|---|---|
  | Parquet import | 4 GiB | 300 s | `_DecodeBudget`, 512 MiB decoded |
  | `.xlsx` import | 1 GiB | 60 s | scanned rows and cells, empty or not (#562) |
  | run table, snapshot, remote result | 4 GiB | 60 s | footer first: at most 2,000,000 rows and 256 MiB stated uncompressed (#563), then a 512 MiB decoded-byte budget |
  | `run` (PySD's parse; corrected 2026-12-23) | the run's | the run's | before PySD, in Ithax's loader: an expression of at most 1,000 terms (E404) |

  The run-table row takes the import's 4 GiB because its 512 MiB decoded-byte budget needs
  it: #539 measured a 510 MiB decode at 2.7 GiB resident, so a smaller memory limit would end
  a wide or text table before the budget refuses it with a message. The `.xlsx` row's 1 GiB is
  23 times the measured 44 MiB; its risk is time, which the scan count bounds. The 1,000-term limit is half the largest sum PySD
  parsed (2,000 terms, 3 s); a term is a number, a name or a call between operators, counted
  by `sd_expressions.parse`.
- **Ends, with existing codes only** (decision: no new code). Any end but a complete answer
  within the protocol is one refusal by its caller's own code: E189 for an import, 404 with
  E185 for a run table, a snapshot or a remote result the service will not read, E189 at the
  column for a `data` column decoded when a run is created, and E190 for `translate` or
  `collect` in the run's child, or E192 when that child is stopped at the run's limit
  (spec 1 "Division of labour"). A refusal names the deadline when it was the
  deadline, and the memory limit only when the child reported it from Python; a native end is
  "cannot be read".
- **How many at once** (added 2026-12-23, #655). The limits above are one child's. At most half
  the machine's memory goes to children of 4 GiB, from 1 to 4 of them; the next reads wait in
  line (`docs/decisions/2026-12-23-decode-children-at-once.md`).
- **The answer.** As `parquet_child`: one JSON line of plain values (counts, names, kinds, a
  bounded preview, or a refusal with message and hint), then each number column as
  little-endian float64. The parent checks the line against the protocol and the counts
  before it builds anything; the child never sends a pickled or library object.
- **Platforms.** Linux and macOS have `resource`; Windows has none here and is M27 (#106), where
  a job object gives the same limits. #638 ends the workers when the service stops, on every
  platform.
- **Corpus (#567).** Each through its child: byte-flipped Parquet (#539's property, kept),
  byte-flipped `.xlsx` (bytes changed inside a valid workbook's zip members, the zip rebuilt so
  it still opens), the far-cell workbook, the 8M-row file, #539's dictionary and understating
  files, the 725-byte damaged footer, and expressions of 1,000 and 1,001 terms. Each ends as a
  table or as one refusal within its deadline; never a service error.

## Sources

- The guide, "Decoders of outside files"; spec 1 "Division of labour" and the E185, E189,
  E190 and E192 rows; spec 3 "Service rules".
- `docs/decisions/2026-12-17-input-bounds-and-decode-worker.md` (the numbers it marks
  proposed); `docs/decisions/2026-12-15-parquet-in-a-child-process.md`.
- The code review of 2026-12-17 (`docs/research/reassessment-2026-12-17/code.md`), findings 1
  to 3; the plan review (`plan-and-specs.md`), F5.
- `src/ithax/model/bounded_child.py`, `parquet_child.py`, `data_files.py` (`PARQUET_*`),
  `sd_expressions.py` (`MAX_DEPTH`); `tests/model/test_parquet_child.py` (`aborting`,
  `understating`).
- Linux `getrusage(2)` and `fork(2)`: a child's `ru_maxrss` counts from its parent's at fork.

## Tested

The table above, by the named command; nothing in `src/` changed. Not tested here: the
proposed limits in the real children (that is #561, #562 and #563), a SIGSEGV from a deep
native stack (no file caused one), macOS, and the low-tier hardware (#127).
