# A run table's rows are counted as written, against the footer's limit

## Status

Accepted, 2026-12-22, M23h (#563). Reading (reversible).

## Context

`docs/decisions/2026-12-17-input-bounds-and-decode-worker.md` refuses a run table by its
footer: over 2,000,000 rows or 256 MiB uncompressed. The footer is not enough on its own. A
text named by every row is held once in a dictionary, so a 1,775-byte file states about 1 MB
and writes 238 MiB. `docs/research/m23h-decode-worker.md` proposes a second limit of 512 MiB
decoded, for the decode worker (#561).

## Decision

- The rows are counted again as they are decoded, against the same 256 MiB, not 512 MiB:
  until #561 the read is in the service's process, which the smaller limit protects, and one
  number is simpler to state. #561 may raise it with the worker.
- A text counts once for every row that has it, at its size as written: a control character
  is six bytes of JSON.
- A text of more than 4,096 bytes is refused (review of PR #664). Arrow gives its length
  before it is made as Python text, where one long value takes several times its size. A run
  writes scenario ids, metric names and units; an identifier has at most 64 characters.

## Consequences

Measured in WSL 2 (Python 3.13, pyarrow 26.0.1): the growth of the peak resident memory
(`VmHWM`) of a process that reads one table.

| Table | JSON | CSV |
|---|---|---|
| 8,000,000 repeated rows (149 KB), refused by its footer | 2 MiB | |
| 2,000,000 rows as a run writes them (16 MB), read | 269 MiB | 161 MiB |
| 65,000 rows naming one text of 4,004 bytes (43 KB), read | 286 MiB | 282 MiB |
| One row, one text of 250 MB (9 KB), refused | 972 MiB | 972 MiB |

The last is Arrow decoding a page that its footer states truly; no Python text is made.
The largest honest table is therefore still read. A column chunk whose pages hold more than
the footer states, and an abort in pyarrow's C++, are bounded only by the worker (#561).

## Dependencies added

None.
