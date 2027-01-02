# Expressions on an item use the grammar that stock and flow models have

## Status

Accepted, 2027-01-02 (#1168, M24a). A reading: Akshay may change it.

## Context

- Real work depends on the item: a cut takes longer for a large plate, and an urgent order goes another
  way. Until now an attribute could only choose a route by an exact number, or a priority.
- M24a asks for one safe expression language for settings, routes and a user's own measures, with no
  text from a model file run as code.

## Decision

- The grammar is that of stock and flow models (`ithax.model.sd_expressions`), which Ithax reads
  itself. One language for both kinds of model is one to learn, and the interface can read it already.
  Python's `eval`, or a package such as simpleeval or asteval, would be a second language that is
  nearer to code.
- A name is an attribute, and a parameter keeps its `$`. An item without the attribute has 0, as
  everywhere else in a process model, and W501 warns where no block gives it.
- `and` and `or` stand in conditions only, so that the grammar of stock and flow models stays as it is.
  A condition has no parentheses round a comparison: `and` before `or` can write every combination,
  if at more length.
- A time is a distribution times a factor, not an expression of its own. The variation stays in the
  distribution, which can still come from data, units stay where they are, and the number of draws
  does not change. A time that is only calculated is a constant 1 min times its expression.
- New attributes come from a block of their own, `assign`. Calculating at a source alone would not do
  for items that change on their way.
- The last route needs no condition and takes every other item, as under the rule `attribute`, so no
  item is ever without a route.
- A factor below 0, a division by 0 and the like end the run (E503). Counting them as 0 would give
  an answer that looks right.
- An `assign` keeps an item that the next block refuses, as a branch and a delay do. The block before
  it is then free, so a station that must stay blocked stands right before the one that blocks it.

## Consequences

- W201 counts a server with a `service_factor` as taking no time, for itself and for its pool, since
  its mean time depends on the items.
- A user's own measures, the next piece of work, use the same reader.

## Dependencies added

None.
