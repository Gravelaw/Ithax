# Item types are told by an attribute's number, on each block

## Status

Accepted, 2027-01-02 (#1164, #616, M24a). A reading: Akshay may change it.

## Context

- A machine that makes several products needed one server for each, which then did not share the
  machine, and results came for all items together.
- An item already carries numbers, its attributes, and a branch already tells items apart by one.

## Decision

- `types` on a server or a sink names an attribute and, for each type, the number that it has. The
  names are written where they are used, so a block reads on its own and a file needs no new kind
  of entry. A list of types for the whole model would save writing them again on the sink, and
  would make every result of a block depend on another part of the file.
- A type's own `service` stands in for the server's, so a server with one odd product gives one
  time more, not all of them.
- The set-up time stands with the type that comes next, with an exception for each type before it.
  A full table of pairs, as planning tools have, is the same numbers with more to fill in.
- The wait ends before the set-up: the machine has turned to the item. The set-up has its own
  state, so that what it costs is seen.
- `utilization.working` counts a set-up, because the bottleneck is judged by it and a machine in
  set-up can take nothing else.
- The first item of a run needs no set-up, since what the machine made before is not known.
- Which item comes next does not look at set-ups. Making all of one type first is a rule of its
  own, for which no one has asked yet.
- With a failure that slows a unit (`speed`), an item takes a free unit at full speed first, as
  without types, even where the slowed one needs no set-up. One rule for all servers is easier to
  foresee than the quicker of the two, which depends on how long the slowing lasts.

## Consequences

- W201 cannot work out the load without the share of each type, so it warns only where the quickest
  type alone overloads the server; the run's finding `unfinished` tells of the rest.
- A model without `types` gives the numbers it gave before.

## Dependencies added

None.
