# A parameter's unit takes spec 1's units now, and the physical units with M25

## Status

Accepted, 2026-12-06, M23 (#437, under #285). A reading (reversible, guide rule 5) of
spec 5 "Model file for the new domains", "Parameters" and "Physical units" (owner decision
#234, items 2 and 3).

## Context

Spec 5 says that in format 0.17 "a `quantity` parameter may name a `unit` from this format
version, so a rate (`1/d`) or a physical setting (`N/m`) can be a parameter", and lists the
physical units (`kg`, `N/m`, `ohm`, `K` and others) converted to SI at load. M23 builds the
`agent` domain, whose transition `rate` is a rate or a `$parameter`, so it needs rate
parameters. No M23 domain takes a physical quantity: those are M25's `physical` and
`multibody`.

## Decision

- A `quantity` parameter's `unit` is one of spec 1's units: `s`, `min`, `h`, `d` and
  `1/s`, `1/min`, `1/h`, `1/d`. Its `value`, `min`, `max` and scenario values are read in
  that unit's dimension. Without a `unit`, a `quantity` parameter is a time, as before.
- Another word is E123, as a word outside its list is; so is a `unit` on an `integer` or
  `number` parameter.
- A place that takes a time refuses a rate parameter, and the reverse: E152, naming the
  parameter's unit and what the place takes.
- The physical units join the units layer with M25, the first domains that take them, so
  they are tested where they are used. Format 0.17's `unit` key is unchanged by that:
  it gains words.

## Consequences

- Spec 1 version 1.32 ("Parameters", E152) and spec 5's 0.4 entry record this.
- M25 adds the physical units to `ithax.model.units` and to the words `unit` takes.

## Dependencies added

None.
