# M23h: the decode worker (research note)

Issue #560, before #561 (the decode worker), #562 (the `.xlsx` scan), #563 (the run table) and
#567 (the hostile corpus). Written before the code (guide rule 2, "Decoders of outside
files"). Each proposal is a reversible reading; the PRs that build them record what they take
under `docs/decisions/`.

## Question

The guide's four questions, for openpyxl (`.xlsx` import), pyarrow (Parquet import, run
tables, snapshots, a remote host's results) and PySD's parser (system dynamics models):

1. Which process decodes the file?
2. What bounds the decoded memory and the time, measured as peak RSS and wall time on a
   hostile file?
3. What does a native error (an abort, a signal) do to that process?
4. Which corpus of valid and byte-flipped files do the property tests run?

And, from #560: the issue code of a refused decode, how the answer comes back as checked plain
data, and what the worker costs per call on an honest file.

## Finding

### Measured

`python docs/research/m23h-trials/measure_decoders.py <out.json> [case ...]`, run in WSL 2
(Ubuntu 24.04, 6 cores, 17 GiB) from the Ithax venv: Python 3.13.18, pyarrow 26.0.1, openpyxl
3.1.5, PySD 3.14.3, Arrow's system allocator and two threads (as `CHILD_ENVIRONMENT`). Each
case decodes the file in a fresh `python -I -c` child, unbounded and then under a 2 GiB
`RLIMIT_DATA` with a 60 s deadline; peak RSS is the child's own `ru_maxrss` from `wait4`.
Results: `docs/research/m23h-trials/results-first-pass.json` and `results-rerun.json`. The
rerun replaces the first pass's rows for the 8M-row file and the XMILE files: there the parent
had built the 8M-row table itself, and a forked child's `ru_maxrss` starts at its parent's
RSS, so those rows read about 515 MiB too high.

| Case | File | Wall (s) | Peak RSS (MiB) | End |
|---|---|---|---|---|
| Python, nothing imported | 1 B | 0.01 | 35 | 0 |
| Python importing pyarrow | 1 B | 0.09 | 64 | 0 |
| Python importing openpyxl | 1 B | 0.13 | 43 | 0 |
| Python importing PySD | 1 B | 0.45 | 130 | 0 |
| `.xlsx`, 1,000 rows of 2 cells | 17,617 B | 0.14 | 44 | 0 |
| `.xlsx`, A1, B1 and one cell at XFD row 20,000 | 4,847 B | 3.85 | 44 | 0 |
| `.xlsx`, A1, B1 and one cell at XFD row 100,000 | 4,849 B | 18.4 | 44 | 0 |
| Parquet, 1,000 rows of 2 numbers | 11,219 B | 0.24 | 119 | 0 |
| Parquet, #539's damaged footer | 725 B | 0.23 | 118 | 1, `OSError` |
| Parquet, 8,000,000 repeated rows (zstd), read whole | 74,053 B | 2.75 | 2,799 | 0 |
| the same, under 2 GiB `RLIMIT_DATA` | 74,053 B | 1.55 | 1,985 | 1, `MemoryError` |
| the same, footer only | 74,053 B | 0.09 | 67 | 0 |
| XMILE, one auxiliary `b*2` | 356 B | 0.95 | 179 | 0 |
| XMILE, an equation nested 5,000 parentheses deep | 10,354 B | 0.77 | 175 | 1, `RecursionError` |
| XMILE, an equation of 200,000 terms | 400,352 B | 39.0 | 1,745 | 1, `RecursionError` |

### What the numbers say

- **Process.** All three decoders run in the service's own process today, except #539's
  Parquet import, which runs in `ithax.model.parquet_child` under `run_child`. openpyxl runs in
  the import request; pyarrow also runs in the run-table route (`RunService.table`) and the
  snapshot reads; PySD's parser runs where the adapter's `translate` runs.
- **Memory is the risk for pyarrow and PySD; time is the risk for openpyxl.** A 74 KB Parquet
  file decodes to 2.8 GiB in under three seconds, and `RLIMIT_DATA` stops it cleanly as a
  `MemoryError`. The far-cell workbook never passes 44 MiB, but its time grows with the far
  row: about 0.19 ms a row here, so row 1,048,576 would take about 190 s. Only a count of
  scanned rows and cells (#562) refuses it early; the deadline is the backstop. The
  200,000-term XMILE equation takes 39 s and 1.7 GiB, under the 2 GiB limit, before PySD gives
  up with a `RecursionError`: it needs a size limit on the model text and a deadline, not
  only the memory limit.
- **The footer decides cheaply.** The 8M-row file's footer reads in 0.09 s and 67 MiB and
  states its 8,000,000 rows, so #563's row limit refuses it before anything is decoded. The
  decoded-byte limit from the footer is not enough on its own (#539 measured a footer that
  understates its sizes), so the decode itself still runs in the worker.
- **Native errors.** #539 recorded the damaged footer as SIGABRT (exit 134) on its read path;
  here, with `pq.read_table`, the same bytes raise `OSError`. Which one a file causes depends
  on the read path and the pyarrow version, so the worker treats an exception, a signal and
  an exit the same way: one refused decode, and the service goes on. PySD's deep nesting
  ends as a Python `RecursionError`; a deeper C stack (a lowered recursion limit is not
  enough for every parser) can end the process by SIGSEGV, which only a separate process
  survives.
- **Cost per call.** A worker costs an interpreter start and its decoder's import: about
  0.1 s for pyarrow or openpyxl and 0.45 s for PySD, with 43 to 130 MiB while it lives. That
  is small beside an import, a run start or a parse, and acceptable for a run-table read,
  which happens when a result is opened, not per frame.

## Decision (proposed, reversible)

- **One helper.** `run_child` (`ithax.model.bounded_child`) stays the one way to run a
  decoder: no second helper (spec 3 "Service rules", Outside files are decoded outside the
  service). #561 adds one child module per kind beside `parquet_child` (`xlsx_child`,
  `run_table_child`, `xmile_child`), each `python -I -m <module>` with `limit_self` first, and
  a conventions test that no module the service process imports imports `openpyxl`,
  `pyarrow.parquet` or `pysd` outside those children.
- **Limits per kind** (each a named constant, measured above):

  | Kind | Memory (`RLIMIT_DATA`) | Deadline | Counted inside the child |
  |---|---|---|---|
  | `.xlsx` import | 1 GiB | 30 s | scanned rows and cells, empty or not (#562) |
  | Parquet import | 2 GiB (as #539) | 60 s (as #539) | `_DecodeBudget` (as #539) |
  | run table, snapshot, remote result | 1 GiB | 30 s | footer rows and stated bytes first (#563) |
  | XMILE parse | 1 GiB | 20 s | model text at most 1 MiB, refused before the parse |

- **Ends.** Any end but a complete answer within the protocol is one refused decode: the
  child's own refusal (a counted limit, a `MemoryError`), an exception, a signal, a breached
  limit or the deadline. The import keeps E189 ("The file cannot be read ..."), with the
  message saying which limit; the deadline says it took too long. A run table, a snapshot, a
  remote result or a model's XMILE that cannot be decoded gets one new service code, the next
  free one, added to spec 1's table by the PR that adds it, never a 500.
- **The answer.** As `parquet_child`: one JSON line of plain values (counts, names, kinds, a
  bounded preview, or a refusal with message and hint), then each number column as
  little-endian float64. The parent checks the line against the protocol and the counts
  before it builds anything; the child never sends a pickled or library object.
- **Platforms.** Linux and macOS have `resource`; Windows has none here and is M27 (#106), where
  a job object gives the same limits. #638 ends the workers when the service stops, on every
  platform.
- **Corpus (#567).** The property tests run, each through its child: byte-flipped Parquet
  (#539's property, kept), byte-flipped `.xlsx` (a valid workbook with bytes changed inside
  its zip members, the zip rebuilt so it still opens), the far-cell workbook, the 8M-row
  Parquet file, the nested and the long XMILE equations above, and the 725-byte damaged
  footer. Each is one refused decode within its deadline, or a table; never a service error.

## Sources

- The guide, "Decoders of outside files"; spec 3 "Service rules".
- The code review of 2026-12-17 (`docs/research/reassessment-2026-12-17/code.md`), findings 1
  to 3; the plan review (`plan-and-specs.md`), F5.
- `docs/decisions/2026-12-15-parquet-in-a-child-process.md`; `src/ithax/model/bounded_child.py`;
  `src/ithax/model/parquet_child.py`; `tests/model/test_parquet_child.py` (the damaged
  footer, `aborting()`).
- Linux `getrusage(2)` and `fork(2)`: a child's `ru_maxrss` counts from its parent's at fork.

## Tested

The table above, by the named command; nothing in `src/` changed. Not tested here: the
SIGSEGV of a deep native stack (none of these files caused one), macOS, and the cost of a
child on the low-tier hardware (#127).
