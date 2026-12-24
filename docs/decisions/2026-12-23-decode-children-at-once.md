# At most half the machine's memory goes to decode children; the next reads wait in line

## Status

Accepted, 2026-12-23, M23h (#655). Reading (reversible).

## Context

Each read of an outside file may use a child of 4 GiB (`2026-12-15-parquet-in-a-child-process.md`,
`2026-12-23-xlsx-in-the-data-child.md`, `2026-12-23-run-tables-in-a-child.md`). Nothing limited
how many ran at once, so one project folder could ask for several and use up the machine's
memory.

## Decision

- **One count for every caller**, in `bounded_child.run_child`: imports, fits, `data` columns
  and run tables draw on the same memory, and a count of each kind would add up.
- **Half of the physical memory, at 4 GiB a child, from 1 to 4.** A run may take the other
  half (spec 4 "Limits"). It counts the limit, not the 2.7 GiB of the largest honest file
  measured, because the hostile file is the one the count is for. Memory counts as its nominal
  size at 90%, as for the hardware tiers, or a 16 GB machine would get 1. So: 1 on 8 GB, 2 on
  16 GB, 4 on 32 GB. A machine of less than 8 GB still gets 1. Four is the most because
  a child keeps up to three threads busy, and more would compete for cores, not for memory. The
  count is reasoned from those measurements; reads side by side were not timed.
- **The next reads wait, in the order they came.** Refusing at once would refuse the two tables
  the Results screen asks for together on a small machine.
- **A wait of at most 330 s.** A child is ended at 300 s and gone at most 20 s later, so a
  read that finds nobody waiting always gets its turn: one slow read delays a small one and
  never makes it fail. The wait counts from joining the line, so a read behind several slow ones
  can still be refused, even after it has become the first.
- **A CSV read takes the one turn of a line of its own** (`own_turn`; second review of PR #708).
  A CSV is decoded in the service itself. The run-start lock used to let one start at a time
  decode; with the reads outside it, 6 starts of a 63 MB file took 2.9 GiB (one at a time: 1.0 GiB,
  and 1.3 GiB for 12). The turn is taken where every file is read (`data_files.read_table`), so imports and fits, which had no bound,
  take it too. It has the children's rules: the same wait, refusal and end at a stop.
  - *One at a time*, because the reads share the interpreter's lock: three 60 MB reads took 35.1 s
    side by side and 11.0 s alone, so more turns would take memory and save no time.
  - *Not the children's line*, or on an 8 GB machine a small CSV would wait up to five minutes for
    another project's slow workbook, which it does not on `main`.
  - A CSV read has no time limit of its own, only the import's limits on the file. The slowest of
    the files near 64 MiB tried (blank lines only) took 34.7 s, so 330 s outlasts one read, though
    not every line of 16.
- **At most 16 wait**, in both lines together. Each holds one of the 40 threads that serve
  every request; without a
  bound, waiting reads would stop the whole service from answering.
- **No wait and no read of a data file in a hold** (review of PR #708). A run is checked and
  created in the project's hold, and its files were decoded there, one child a column: another
  project's slow read then stopped every request of this one, `GET .../model` among them, and
  the requests that piled up could take all 40 threads. Now the checks in the hold only look the
  columns up (`ithax.runs.column_reads`). If one is not there, nothing is created: the hold is
  let go, the files are read, and every check is made again from the start in a new hold. A
  column is kept under its file's name and SHA-256 and all it was read with, and the hash is
  taken again of the bytes in that new hold, so a file imported again meanwhile is read again and
  the run never mixes two states of the project. Bounding the wait made in a hold was the
  alternative; it would still have held the project for the read itself.
- **At most three such readings a start**, all its steps together (with a remote host set, the check
  before the host's and the creation share the count): a further one is needed only when the
  model or a file
  was changed while the files were read. After the third the run is refused with E189, so a start
  always ends.
- **One read a file, and one wait in vain a start.** A file is decoded once for all its columns,
  and the first turn that does not come ends the reading: each column not read has that refusal.
  A chain member's reuse check and its creation share what was read; a member that is reused has no
  creation, and what it read is not passed to the next member.
- **A refusal is the caller's own**, E189 or 404 with E185, with words of its own: Ithax is
  still reading other files. Nothing was read, so it does not call the file damaged.
- **A stop empties the line**, and every read in it raises `ChildrenEnded` at once, so a chain
  whose member waited is E191 as one whose member was read. A read learns of the stop by its
  place being gone, so it does even if a later service in the process allows children again.
- **No deadlock.** A read holds its turn only while its child runs, and in that time takes no
  lock and asks for no other turn, and so does a CSV read. A chain's member and a
  request may wait on each other's
  child, never on each other.
- **The turn is given back when the child has ended**, on every path (or 5 s after it was killed,
  should the system not end it). A reader that failed on
  its own (no thread could start) left its child running; that child is now ended too.

## Consequences

- Spec 3 "Service rules", "Endpoints" and "Acceptance tests" state it.
- On an 8 GB machine reads go one at a time.
- A cancelled chain or a client that has left does not give up its place: as with a read that
  runs, its end is noticed after the read. The longest such delay is now 330 s and 300 s.
- While a run's start reads its files the project can be used and changed. The run is made from
  the model and the data as they are when it is accepted, not as they were at the request.
- Runs enter the queue in the order they are accepted, so one that waits for its data can come
  after one asked for later.
- A CSV is still decoded in the service, not in a child, so a stop ends the CSV reads that wait but
  not the one that runs, as before.
- Imports and fits of CSV files go one at a time: one asked for behind others waits for them.
- A read that waits holds its file's bytes (at most 64 MiB), so memory still grows a little with
  the reads in line.
- A start with data files makes its checks twice, and hashes the files twice.
- The count bounds the children, not the answers the service holds while it sends them.

## Dependencies added

None.
