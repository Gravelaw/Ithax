# The service loads no decoder, and what a remote host sends is bounded

## Status

Accepted, 2026-12-24, M23h (#561). Reading (guide rule 5); reversible.

## Context

#561 asks that every third-party decoder of an outside file runs outside the service, and that a
check keeps it so. What was left after #676, #678, #680 and #686:

- **Snapshots** are only written. #678 removed the one function that read them back.
- **The system dynamics parse** is in the adapter's `run`, which only a run's worker or a remote
  host calls, for a search's candidates too. Validation and the templates use Ithax's own
  expression parser. The worker has the run's time and memory limits.
- **A remote host's results** are decoded by `collect` in the run's driver. The service itself
  held the whole archive in memory, with no limit, and unpacked it with `tarfile`; nor did a
  limit hold for the lines and answers a host sends.
- **`pyarrow.parquet`** was imported at every start by seven modules. None read an outside file
  in the service, but nothing would have stopped the next one.

## Decision

1. **A decoder is imported in the function that uses it.** `tests/test_conventions.py` lists each
   such function with the process that calls it. `tests/service/test_no_decoder_in_the_service.py`
   runs a real service through imports, fits, runs on both targets, a search and a system dynamics
   model, and finds no decoder loaded.
2. **One exception: the service writes.** `write_snapshots` loads `pyarrow.parquet` to write the
   columns a run copies. The check allows that module `write_table` and nothing else of it. "No
   module imports a decoder for an outside file" is read so. `pyarrow` itself stays: its tables
   are what an adapter returns.
3. **The archive is unpacked in the service, bounded, not in a child.** `tarfile` and the strict
   JSON reader are Python: they cannot abort the process, so a bound on what they read is enough,
   and a run needs no further process.
   - The archive goes to disk, at most 4 GiB, the limit on what is sent to the host.
   - Its headers, which `tarfile` keeps in memory, may take 16 MiB. They are read first; nothing
     is written if one is refused. `pack` writes 1,536 bytes for each file, so about 10,900 fit.
   - A sparse file, which may state any size, and a header for every member, which `tarfile`
     copies into each, are refused. `pack` writes neither.
   - A member's size must be what the archive holds between its header and the next one. An
     extended header can state another in more than one way (`GNU.sparse.realsize`, `size`), so
     the numbers are compared, not the keys. What is unpacked is then never larger than the
     archive. An archive that goes on after the last member `tarfile` could read is refused.
   - A member's path may hold 32 names. Python 3.12's `rmtree`, and `copytree` on every release,
     call themselves once a level, so a deeper tree raised `RecursionError`, stayed in the run
     folder and stopped every later start. The product's engines write a few levels.
   - A cancel and the time limit are looked at before every read and every file. The files are
     moved into the engine's folder, not copied, so the results take the disk space twice, not
     three times. A start removes the archive and its folder if the service ended before that.
   - A folder is removed only through `ithax.files.remove_tree` (ruff refuses `shutil.rmtree`),
     which takes any depth and never raises: what cannot be removed stays, and the start goes on.
   - The answer to `check` is at most 1 MiB, a line is read in pieces of at most 1 MiB, and 100
     lines may wait: a host that sends faster waits.

The remote host unpacks what it is sent with the same function, so the same limits hold there.

## Consequences

- An archive over a limit fails its run with E190, the reason in `log.txt`; an answer to `check`
  over its limit is E172. No new issue code.
- An engine that leaves more than about 10,900 files in its folder cannot run on a remote host.
  None does; the product's engines write a handful. The same holds for one that nests folders
  deeper than 32 names.
- Measured: 10,910 empty files unpack in 0.8 s. The worst archive tried, 1.7 million records in
  one 16 MiB header, takes 2.4 s and 409 MiB.
- The research note also proposed at most 1,000 terms in a system dynamics expression. That is
  not built: PySD's failure on a long one is E411, and the run's limits bound what it costs.

## Dependencies added

None.
