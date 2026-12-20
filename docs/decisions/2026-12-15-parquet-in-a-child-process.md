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

### Fourth review (r539d, 2026-12-17): the limits, measured, behind one helper

The limits above refused honest files, and one answer was unbounded. They are replaced:

- **One helper.** `ithax.model.bounded_child.run_child` runs any decoding child, and the
  child's first call is `limit_self`. Every bound is there (`ChildLimits`), so the general
  decode worker of the replan (openpyxl, PySD) reuses it. `tests/test_conventions.py`
  checks that no other module under `src/ithax/model` starts a process or sets a limit.
- **Memory: the data segment, not the address space.** `RLIMIT_AS` counted address space
  that Arrow's default allocator (mimalloc) and each thread reserve ahead of use: a 1 MB
  file reached 1.70 GB of it with 92 MB used, and honest files were refused depending on
  the core count (reproduced here: 10 float64 columns × 1,000,000 records refused with
  `OMP_NUM_THREADS=8`). The child now limits `RLIMIT_DATA`, runs Arrow on the system
  allocator (`ARROW_DEFAULT_MEMORY_POOL=system`) and pins Arrow's and OpenMP's threads to
  two. Measured on this 4-core container, peak resident memory of the child:
  10 float64 columns × 1,000,000 records 321 MiB; 10 decimal128(38,10) × 800,000
  326 MiB; 10 tz-aware timestamps × 1,000,000 257 MiB; 10 text cells of 48 MiB 2,525 MiB;
  10 text cells of 51 MiB (510 MiB, just under the 512 MiB decode cap) 2,678 MiB, the
  worst. The limit is 4 GiB, with room over that.
- **Time, measured.** 10 tz-aware (America/New_York) timestamp columns × 1,000,000 records,
  the slowest honest type at the cell cap, took 80.5 s here and 106 s on the reviewer's
  loaded machine; floats 13.1 s, decimals 16.6 s. The wall limit is 300 s, and the child
  limits its own processor time to 310 s (`RLIMIT_CPU`) and, on Linux, dies with its parent
  (`PR_SET_PDEATHSIG`), so a killed service leaves no child running.
- **Answer.** The parent reads at most the protocol's own bound of standard output (a
  16 MiB line, then 8 bytes for each of at most `MAX_CELLS` numbers) and 64 KiB of
  standard error; more ends the child, E189. The child cuts each preview text cell to 200
  characters, so a file of 8 MiB text cells no longer makes an 84 MB answer.
- **Out of memory named.** `MemoryError` and pyarrow's `ArrowMemoryError`, wherever the
  read catches broad exceptions, are the child's own refusal, "The file needs more memory
  to read than the import allows.", never "cannot be read" or "a date or time out of
  range".
- **Tests.** A fake child (a shell script as the interpreter) for an answer then exit 3,
  an over-long answer, a flood of standard error, the wall time and a failed start; the
  processor limit ending a busy child; the protocol's trailing bytes and unknown column
  type; an honest file read with 16 threads requested; the preview cut.

### Fifth review (r539e, 2026-12-17): the preview, processor time and the allocator

Measured on this machine (4 cores), each file read through the child with a 4 GiB data limit;
repro scripts kept with the session, not in the repository.

- **The preview.** Ten records of 20,000 columns of 200-character CJK text (a 62 MB file)
  made a JSON line far past its 16 MiB bound and was refused as "cannot be read as Parquet".
  The child's preview now holds at most 100,000 cells (fewer records for a wide file), its
  text cut to 200 characters or fewer so that it takes at most 8 MiB; the service refuses a
  line past 16 MiB, and column names too many for it are a refusal of their own. The file
  loads in 4.5 s.
- **Processor time.** Two decoding threads and the Python thread use more processor time than
  wall time: distinct text of 10 columns × 1,000,000 records took 64.4 s of wall time and
  95.0 s of processor time (the reviewer measured 143 s and 168 s on theirs). The processor
  limit is now (2 threads + 1) × the 300 s wall limit + 10 s = 910 s, so the parent's wall
  limit ends the child first, and the processor limit is reached only when the parent is
  gone; a child it ends is the time refusal all the same.
- **The allocator.** mimalloc under the data limit read the distinct text in 44.5 s against
  the system allocator's 64.4 s (0.27 million page faults against 21 million), and timestamps
  and floats in the same time. But its reservations count against `RLIMIT_DATA`: the
  near-limit text file (peak 2.7 GiB resident) loads with the system allocator at a 2.75 GiB
  data limit or more, and with mimalloc only between 3.5 GiB and 4 GiB. At 4 GiB mimalloc
  would leave under 0.5 GiB of margin, against at least 1.2 GiB. The system allocator stays:
  the 300 s wall limit covers the slower page faults, and the memory margin is what refused
  honest files twice before.
- **Inherited limits, other platforms.** A hard limit inherited below the child's is kept
  rather than raised (raising it failed every import), and where there are no process groups
  (Windows) the child itself is ended.

### Sixth review (r539f, 2026-12-17): the preview as JSON writes it, and SIGXCPU

- The preview's text budget counts six bytes a character, a control character's `\uXXXX`
  escape: at four, such a preview took 11.44 MiB, and a file whose names fit was refused as
  too wide. The test now measures the text as the line writes it.
- Under an inherited hard processor limit, the soft limit is a second below it, so the child
  is ended by `SIGXCPU`, the time refusal, and not a bare `SIGKILL`, which read as "cannot
  be read".

### Seventh review (r539g, 2026-12-17): the preview has what the names leave

The preview's fixed 8 MiB budget did not allow for the column names: 10,000 control-character
names (11.57 MiB of JSON) with control-character cells made a 19 MiB line, and the file was
refused as too wide while the same names with ASCII cells were not. This was the second
finding of the line's bound in the PR, so the line is now worked out in one place,
`parquet_child._answer_line`: the names are never cut, and only names that alone pass 16 MiB
are refused as too wide; the preview's text gets the smaller of 8 MiB and what the line
leaves once the names and the preview's other values are written, and no records when that
leaves no room for a character a cell. A property over generated names and cells, under a
small bound, holds that the line is refused only for its names and otherwise fits.
