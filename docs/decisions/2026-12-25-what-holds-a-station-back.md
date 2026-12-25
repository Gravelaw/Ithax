# What holds a station back is named, in the file and in Results

## Status

Accepted, 2026-12-25, M23i (#803, #804). Reading (reversible).

## Context

The units of a block under a schedule are the smaller of its own `capacity` and its shift's. A
bakery that raised the oven's capacity from 1 to 2 and left the shift at 1 got the same 100
loads, with no message, while W201 advised raising the capacity. In Results, the finding
"cannot keep up" repeated the warning about the file as written, so it named a till whose every
option that ran kept up.

## Decision

- A new warning, W206, names both numbers when the block's capacity is above every shift's, or
  a shift's is above the block's. It is silent when the fullest shift uses the whole capacity,
  as in a warehouse with a smaller night shift.
- It is checked for the values as written and for each scenario, as W201 is, and not for a
  search's `min` and `max`.
- The hint of W201 names the setting to raise: the block's capacity, the shifts', or both, or
  says to add a shift when there is none. A server and its pool each have a warning of their own.
- W206 does not read how long an experiment is: a shift that starts after the run ends counts.
- The finding `unstable` runs W201's check again with the values of each scenario that ran and
  the length of that run, and names the scenario. Shifts and an `arrival_rate` are averaged over
  one period, or over the run when it is shorter. It no longer reads the summary's warnings. For a search, it is judged for
  the best plan found, which is what the results show.

## Consequences

- An option that is overloaded is named even when another option was listed first in W201, which
  names one case only.
- A run made before this change gets the corrected finding when its results are opened, since
  findings are made from the summary each time.

## Dependencies added

None.
