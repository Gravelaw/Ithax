# A user's own measure is a block that items pass through

## Status

Accepted, 2027-01-02 (#1172, M24a). A reading: Akshay may change it.

## Context

- Results hold what each block reports by itself. The time from triage to treatment, or the square
  metres cut, could not be measured.
- M24a asks for a user's own measures in the one expression language, with nothing run as code.

## Decision

- The block `measure` stands where the item passes, as the recording blocks of other simulation tools
  do, so the drawing shows where a time begins and ends. A list of measures beside the model would have
  to name places anyway.
- A time runs from another `measure`, named in `since`. An item so needs no attribute that holds a
  clock time, and expressions keep to plain numbers without units.
- A time has percentiles and a target, as a wait has. A value has its mean, smallest, largest and total:
  a share is the mean of an expression that is 1 or 0, and percentiles of values wait until asked for.
- A measure calculated from other results, such as the cost of each item, is another thing: it comes with
  costs (#921).

## Consequences

- Objectives, limits, comparisons and searches take these measures as they take any other.
- The block only looks on: it has room when the block after it has, and a branch reads the line behind it,
  so putting one in changes no other result. An `assign` does the same.
- Its rate is not called throughput: a comparison adds up the throughput of every exit.
- An item that never came to the first place has no time, and is not counted as 0.

## Dependencies added

None.
