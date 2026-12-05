# Item attributes: how they are given, carried and read

## Status

Accepted, 2026-12-05, M19. Reading (reversible), made while building #358.

## Context

#358 (C5, D11) asks that a source give each item attributes, a branch route by one and a
server or queue serve by one, with Cobham's two-class priority M/M/1 and an attribute split
as benchmarks. Spec 1 and spec 2 deferred these to Phase 2 without saying how the file
names them, how attributes are drawn, what a batch or an assembled item carries, or what an
item without an attribute reads.

## Decision

- A source's `attributes` is an object keyed by attribute name (an identifier, E111
  otherwise); each value is a distribution of plain numbers, drawn from the source's own
  stream when the item is made, in the order written, after the interarrival time and also
  for an item that is discarded. A draw below 0 is 0, as for every sample. A source without
  `attributes` draws nothing more, so seeded results do not change.
- An item without an attribute reads it as 0. A batch and an assembled item carry their
  first unit's attributes, as a batch's creation time is its first unit's.
- The branch rule `attribute` names `attribute` and gives `matches`, a number per route: an
  item takes the first route, in `routes` order, whose number equals its attribute, and the
  last route when none does. It draws nothing.
- The discipline `priority`, on a server and a queue, names `priority_attribute`: the
  waiting item with the smallest value goes next, the first of them on a tie; there is no
  preemption.
- W501 (M19's block) warns when no source gives an attribute that a branch or a
  `priority_attribute` names, the likely case of a misspelt name.
- The words `attribute` and `priority` are not gated by themselves; the settings they
  require are (format 0.16), so a file of an older minor using one gets E100 at its setting,
  or E122 when that is missing.

## Consequences

The two benchmarks need no new metric: a sink per class gives each class's cycle time and
throughput. A per-class metric on the server itself, preemptive priority and attributes set
on the way (an "assign" block) are not built; each would be a later addition.

## Dependencies added

None.
