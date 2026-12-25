# The crew on shift moves to working machines, and a block can stop at a number of failures

## Status

Accepted, 2026-12-25, M23f (#809). Owner decision: option A of #809, and the owner's request of
the same day for a threshold at which breakdowns stop the work. The shapes and the readings
below are this session's (reversible).

## Context

Spec 2 "Failure" took each failed unit from the units on shift. Ten machines, each up 80% of the
time, with a crew for two then passed 20 items an hour where two people on any two of eight good
machines pass 80. The rule fits units that are people; it does not fit machines. #809 asked
whether the crew moves (A, recommended) or the rule stays with a warning (B). The owner
approved A on 2026-12-25 ("go ahead", in answer to the question with A recommended), and then
asked: "shouldn't we give an option for the user to decide when to stop working or if the line
stops? like a threshold".

## Decision

- **`crew`** on `failure`, format 0.21: `moves` (the default) makes the available capacity
  min(scheduled, capacity - failed); `stays` keeps max(scheduled - failed, 0). The setting is on
  the failure, whose effect it describes, and the server has at most one.
- **The default holds for files of every format**, so results of a server with a schedule below
  its capacity and a failure change. The owner's answer names the old rule as a choice, not as
  what older files keep.
- **A failure takes an idle unit first**, now also one that no one on shift uses, so a crew
  notices a breakdown only when too few units are left.
- **`stop_at_failed`**, a whole number of at least 1, absent by default: the block's available
  capacity is 0 while that many units are down. One number is enough, since "stop when fewer than
  M of c work" is `stop_at_failed` c - M + 1.
- **Work in progress finishes.** A stop acts as the end of a shift does (spec 2 "Schedule"): no
  item takes a unit, and those that hold a working unit go on, also one still waiting for a pool
  unit. Suspending them was the other choice; it
  would lose nothing either, but it is not what a shift's end does.
- **It starts again below the same number.** A second, lower number to start again at would be
  a later setting.
- **Slowed units and planned replacements count as down**, as they do for `availability`, which
  also counts a stopped block as not available. Then the setting never does nothing silently.
- **A number that can never be reached is W208**, a warning, not an error: a scenario or a
  search may vary the capacity.
- **W206 is silent for spare machines** where a crew moves to them: they are what makes the rule
  work. **W201 does not judge** a block that can stop, or a crew that stays with a failure per
  unit: items in service at a stop, or at a repair, go on past the mean capacity.
- **Stopping the whole line is a later step**, planned with M24a (#851).
  A stopped block already holds up its neighbours
  where the queues between them have a limit. To stop other blocks at the same instant, `failure`
  would name them (a list of servers beside `stop_at_failed`), and each would have an available
  capacity of 0 while the target is stopped. Open for that step: whether a source stops too, what
  a delay on the line does, and that two failures may stop the same block, so a block counts its
  stops instead of holding one flag. A result that says how much time went to stops, apart from
  failed units, belongs to the same step.

## Consequences

- Spec 1 "Versioning", W201, W206 and W208, and spec 2 "Failure", "Schedule", "Statistic
  definitions" and "Benchmark definitions" say so.
- The benchmark `crew_and_breakdowns` holds the ten-machine case for each rule. The line of
  `shared_capacity` with a failure and a shift takes `crew` `stays` and keeps its answer.
- A server without a schedule, or whose shifts use every unit, gives the results it gave.

## Dependencies added

None.
