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

## Consequences

Measured in WSL 2 (Python 3.13, pyarrow 26.0.1), peak resident memory of a process that reads
one table, about 270 MiB of it there before the read:

| Table | JSON | CSV |
|---|---|---|
| An honest `timeseries` of 2,000,000 rows (19 MB) | 388 MiB, 7 s | under 271 MiB, 7 s |
| 250 rows naming one 1 MB text with an emoji (1,775 B) | 774 MiB, 3 s | 335 MiB, 4 s |

The largest honest table is therefore still read. A column chunk whose pages hold more than
the footer states, and an abort in pyarrow's C++, are bounded only by the worker (#561).

## Dependencies added

None.
