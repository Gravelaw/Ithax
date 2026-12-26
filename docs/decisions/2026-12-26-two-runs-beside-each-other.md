# Two runs are compared by their numbers, without a test of the difference

## Status

Accepted, 2026-12-26 (M21a, #800, #1027). A reading (guide rule 5).

## Context

A plan has no options, so a planner who changed a machine's hours had no way to see the two plans
together. A teacher and a manager need the same for two models. Two options of one experiment are
compared by paired differences, since they share their chance events; two runs need not share them.
A finished chain opened an error, since a chain writes no summary.

## Decision

1. Results has "Compare with another run". The other run is any finished run of the same kind, a
   plan or a simulation, of this project or of another; one that was stopped early can be picked too,
   and says how many of its repeat runs count. Nothing is stored and the service does
   nothing new: both summaries are read as they are.
2. Two plans show their goals and the decisions that differ by more than the solver's noise
   (`noiseAmong` over each plan), the largest change first. Where the runs tell different goals, no
   difference of their values is given. A goal told by its size or by a table's name can hold other
   numbers in each model, so the page then says that the difference counts only for the same goal.
   Where a run found no plan, no decisions are compared.
3. Two simulations show the measures the user chooses, first the waits, then the times in the
   system, throughputs and queue lengths, eight at most. A difference has no range of its own. It is
   said whether the two likely ranges are apart or overlap, which is stricter than a test of the
   difference would be, and that options of one experiment tell smaller differences apart. The numbers are in the units of the page, which are
   those of the run shown, and smaller only where the other's would read below 0.01. When either run
   hangs on its simulation step (W212) no difference is judged. A run
   length, settling-in time or confidence level that differs is said first.
4. A finished chain's results are those of its last model, with the chain and the model named. A
   page for the whole chain waits for #588.

## Consequences

Overlapping ranges can hide a difference that a paired comparison would find; the caption says how
to get one. The changes of the model between two runs are not listed, since a summary does not
hold them.

## Dependencies added

None.
