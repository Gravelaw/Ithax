# How a station spends its time

## Status

Reading, 2026-12-26, M21a (#820).

## Context

`utilization` counts a unit that holds a finished, refused item as busy. In a blocked line the
first machine then reads 100% while it works 67% of the time, and the bottleneck finding could
name it. After a batch, "1,440 created, 100 finished" reads as a loss.

## Decision

- `utilization` keeps its meaning, since saved runs, objectives and limits rest on it. The shares
  of time are new metrics beside it, `<server>.state.*` and `<pool>.state.*`.
- The shares are of all the units and the whole observed period, so they add up to 1 and a table of
  them can be read across. `utilization` stays relative to the available capacity.
- As many free units are idle as could take an item now. Of the others, those that are not scheduled
  are off shift, failed or not: nobody expected them to work. The rest are down. A failed unit that
  holds an item is down, on shift or not.
- The bottleneck is the server that works most of its available time. That share is measured in the
  run, as `<server>.utilization.working`. It can't be worked out from the shares above, which count
  work and held items after a shift too. The wording stays "busy". A run made before these metrics
  is judged by its `utilization`, as it was.
- `<sink>.count` and `<sink>.throughput` still count a batch once. `<sink>.items` counts the items
  inside, and Results names the unit only where the two differ.
- The numbers sent while a run goes on leave the shares out, so that the first 300 metrics reach
  more stations.

## Consequences

- A summary and the replications table have seven more rows for each server, four for each pool and one
  for each sink.
- Reopened by a wish to set a goal or a limit on the working share by default.

## Dependencies added

None.
