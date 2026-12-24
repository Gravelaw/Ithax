# An .xlsx file is read in the Parquet file's child, under the same limits

## Status

Accepted, 2026-12-23, M23h (#561). Reading (reversible).

## Context

`docs/decisions/2026-12-17-input-bounds-and-decode-worker.md` has openpyxl leave the
service's process through `bounded_child.run_child`. `docs/research/m23h-decode-worker.md`
proposed 1 GiB and 60 s for it, from a 1,000-row workbook and one with a far cell. Neither is
the largest honest file.

## Decision

- **One child module for both formats.** `ithax.model.parquet_child` becomes
  `ithax.model.data_child`, told the format and the worksheet. Its answer adds the worksheet
  read, the workbook's worksheets and, for a refusal, its kind.
- **The Parquet child's limits, 4 GiB and 300 s, not 1 GiB and 60 s.** An honest workbook near
  the import's limits needs more than the proposal, and imports today.
- **A stopped reader is told apart from a refused file.** A run's `data` column whose reader
  was stopped is E189 at `column`, as spec 1 says and Parquet did not do (it was E162); a fit
  says the reader was stopped, not that the file changed.
- **A cause is named only when it is known.** Too much memory is named for `MemoryError`,
  `ENOMEM` and the XML parsers' own code; a file that is no zip, or lacks Parquet's mark, is
  another kind of file. Any other failure of a decoder says both: damaged, or more memory than
  is allowed. A library reports running out of memory in too many ways to tell them apart
  (reviews of PR #676).
- **The worksheet's name goes on standard input**, with the format, ahead of the file: as an
  argument, a name of 128 KiB or more kept the child from starting (review of PR #676).
- **The child writes no warnings.** openpyxl gives one for each odd cell, and 2,000 dates out of
  range are 479 KB, past the 64 KiB of standard error at which the parent ends a child.

## Consequences

Measured in WSL 2 (6 cores, Python 3.13, openpyxl 3.1.5), read in the process itself:

| Workbook | File | Time | Peak memory |
|---|---|---|---|
| 100,000 × 10 numbers | 12.8 MB | 4.2 s | 117 MiB |
| 200,000 × 10 different texts, as shared strings | 11.3 MB | 16.8 s | 399 MiB |
| 780,000 × 10 different texts, 489 MiB unpacked | 44.0 MB | 65.1 s | 1,319 MiB |

What the child adds to a read, median: 0.33 s for 10 rows, 0.29 s for 1,000 × 5, 0.18 s for
20,000 × 10 (of 0.9 s) and 0.51 s for 100,000 × 10 (of 4.2 s).

What #562's count does not see is contained, not refused. A row number repeated 8,000,000
times (191 KB) takes 21 s and 896 MiB, and 40,000,000 times (937 KB) 103 s and 3,661 MiB; both
are read as 0 records, in the child, while the service goes on. How many children may run at
once is #655.

## Dependencies added

None.

**Added 2026-12-24: worksheets that share a relationships part (#567, review of PR #719)**

Worksheets whose paths differ only in repeated slashes share one relationships part, which
openpyxl parses once a sheet. With 20,000 relationships in it, 160 sheets (157 KB) take 19 s and
2,500 (7.4 MB) 282 s here, both read, the child under 300 MiB. The time grows with the sheets, so
somewhat more reach the 300 s and are E189 for their time. This is contained and not refused, as
the repeated rows above are: a count for it would leave those rows, which cost as much from a
smaller file. `tests/model/test_xlsx_child.py` holds the deadline for it.
