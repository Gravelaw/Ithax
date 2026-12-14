# How a chain file holds its models and links

## Status

Accepted, 2026-12-06, M23 (#443, under #285). Applies owner decision #235 (spec 5 "Owner
decisions", Q5: "A chain is one file with `domain: "chain"`, and its members run as ordinary
runs"). The keys and their checks are readings (reversible, guide rule 5): spec 5 says "the
keys are written at M23 with a compat test". The codes E421 and E422 were assigned by the
orchestrating session (`2026-12-06-parallel-m21-m22-m23.md`); format 0.18, the minor after
#437's 0.17, was assigned by it on review of the layout.

## Context

Spec 5 "Combining engines" says a chain holds its member models and the links between them;
a member is not itself a chain (E422); a link passes a scalar, the upstream metric's mean
across replications, into a downstream parameter whose unit must fit (E152); a cycle is
E421; and a word the links give a fixed meaning is reserved under E112. That sentence is
changed in spec 5 in the same PR (decision 2): it assumed dotted link names.

## Decision

1. **Members are whole model files.** `models` is an array of `{id, experiment, model}`.
   Each `model` is loaded as a model file of its own, with its own `format_version`, and
   its issues are reported at their place under `/models/<i>/model`. A member that fails to
   load leaves its links unchecked: its own issues say what is wrong.
2. **Links are objects.** `{from: {model, metric}, to: {model, parameter}, unit?}`. No
   word gets a fixed meaning, so nothing is reserved under E112. A link's `metric` names
   the statistic as every metric does (`cycle.value.final`); the value passed is that
   metric's mean across replications, in the upstream's one scenario. A link has no
   `statistic` key: the mean is implied, the only statistic Phase 2 passes, and spec 5
   says so.
3. **One value per link.** An upstream member's experiment has one scenario and no
   `search`, and no scenario or `search` of a downstream member sets a linked parameter (a
   search gives a value per candidate; review of PR #495). Each parameter is fed by one
   link. Each of these is E422, as are a member, metric, parameter or experiment the chain
   lacks.
4. **Fit (E152).** A plain-number metric feeds a `number` parameter. A time metric feeds a
   time `quantity`, and a rate metric a rate `quantity`. A plain-number metric feeds a
   `quantity` through the link's `unit`, one of spec 1's units, in which the number is
   read: a system dynamics cycle time in minutes. A metric with a unit of its own takes no
   `unit`. An `integer` parameter takes no mean, which is rarely whole.
5. **Order.** Members run in a topological order of the links, ties in file order. A cycle,
   a member feeding itself included, is E421 at `/links`, naming the members on it.
6. **Keys a chain refuses.** A chain file has none of a model's keys (`parameters`,
   `components`, `experiments` and the rest are E100), and `models` and `links` are E100
   in any other domain. `domain: "chain"` in a file of an older minor than 0.18 is E100 at
   `domain`.

## Consequences

- Spec 5 "Combining engines" and spec 1 "Top-level keys" describe the keys. The fixtures
  for E100, E421, each E422 case and the three E152 cases of a link's `unit` (on a metric
  with its own unit, missing for a plain number feeding a quantity, of the wrong
  dimension), and a 0.18 compat file, are chains of two process models.
- #444 runs a chain from its loaded `Chain`: members in `order`, values passed as these
  rules say.

## Dependencies added

None.
