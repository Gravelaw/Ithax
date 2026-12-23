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
- **A wait of at most 330 s.** A child is ended at 300 s and gone at most 20 s later, so the
  first in line always gets its turn: a slow read delays a small one and never makes it fail
  alone. A read behind several slow ones can still be refused.
- **At most 16 wait.** Each holds one of the 40 threads that serve every request; without a
  bound, waiting reads would stop the whole service from answering.
- **A refusal is the caller's own**, E189 or 404 with E185, with words of its own: Ithax is
  still reading other files. Nothing was read, so it does not call the file damaged.
- **A stop empties the line**, and every read in it raises `ChildrenEnded` at once, so a chain
  whose member waited is E191 as one whose member was read. A read learns of the stop by its
  place being gone, so it does even if a later service in the process allows children again.
- **No deadlock.** A read holds its turn only while its child runs, and in that time takes no
  lock and asks for no other turn. A chain's member and a request may wait on each other's
  child, never on each other.
- **The turn is given back when the child has ended**, on every path (or 5 s after it was killed,
  should the system not end it). A reader that failed on
  its own (no thread could start) left its child running; that child is now ended too.

## Consequences

- Spec 3 "Service rules", "Endpoints" and "Acceptance tests" state it.
- On an 8 GB machine reads go one at a time.
- A cancelled chain or a client that has left does not give up its place: as with a read that
  runs, its end is noticed after the read. The longest such delay is now 330 s and 300 s.
- Creating a run reads its data columns while it holds the project and the service's run-start
  lock, so its wait for a turn holds up that project's writes and other run starts, as the read
  itself does.
- The count bounds the children, not the answers the service holds while it sends them.

## Dependencies added

None.
