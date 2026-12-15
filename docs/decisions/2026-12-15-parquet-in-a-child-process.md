# Parquet files read in a bounded child process

## Status

Reading (reversible), 2026-12-15, M21, #117; the third review of PR #539.

## Context

A Parquet file is decoded by pyarrow's C++. Three reviews of PR #539 found that a file the
user supplies can defeat a reader in the service's own process:

- It can decode to gigabytes. A small file of repeated text did, and so did a dictionary
  expanded one string per record.
- A footer that understates its column chunks' uncompressed sizes gets past any check made
  from the footer. Measured: a 116 KB file reached 10.8 GiB of memory.
- A damaged footer makes pyarrow abort (SIGABRT, exit 134). No Python `except` catches that,
  so one upload would end the service.

Counting in the reader (`_DecodeBudget`) bounds what honest files decode to, but nothing in
the file can be trusted to bound the decoding itself.

## Decision

- **Where.** The service never decodes a Parquet file in its own process.
  `read_parquet_bounded` runs `python -I -m ithax.model.parquet_child`, sends the bytes on
  standard input, and reads back one JSON line (the records, the columns, the preview, or
  a refusal) followed by each number column's values as little-endian float64. The parent
  checks that answer against the protocol and builds the table from plain numbers. The
  child's own reader, `read_parquet_here`, keeps `_DecodeBudget` as the cap for honest
  files.
- **Limits.**
  - Memory: the child limits its own address space to 2 GiB (`RLIMIT_AS`). That is above
    the 512 MiB decode cap and the interpreter with pyarrow, which loads under 1 GiB here.
  - Time: the parent ends it after 60 s.
- **Ends.** Any end of the child but its answer is E189, "The file cannot be read as
  Parquet.": an abort, a kill, the memory limit reached outside Python, or an answer outside
  the protocol. The time limit says it took too long. A `MemoryError` inside Python is the
  child's own E189.
- **Platforms.** Starting a process and the time limit are platform-neutral. The memory
  limit uses `resource`, which Linux and macOS have. Windows has no such limit here; its
  packaging is deferred (owner decision B4), and a job object can give it one then.
- **Cost.** Each read starts a Python that loads pyarrow, about 0.6 s here. Reads happen
  at an import, a fit and a run's data read, not per request.

## Consequences

- An abort or a runaway decode ends only the child; the service answers E189 and goes on.
- `tests/model/test_parquet_child.py` checks each of these in a real child process:
  - the aborting footer;
  - a footer whose sizes are rewritten smaller, under a lowered cap;
  - the memory limit applied;
  - the time limit;
  - the protocol;
  - a byte-mutation property over a valid file.
- Spec 3 and AGENTS.md say so.

## Dependencies added

None.
