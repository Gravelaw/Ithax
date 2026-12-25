# A server's learning curve counts the services it has started

## Status

Accepted, 2026-12-25, M24. Reading (reversible), made while building #781.

## Context

Spec 5 "People in models" (a) asks for a learning curve on `server` in Crawford's unit form:
the n-th unit's service time is the first unit's times n^b, b = log2(learning rate). It does
not say how the file names it, what n counts, or whether learning has a floor. The research
note (`docs/research/spec-5-people-methods.md`, "Workforce settings") lets n be the item "of a
worker, product or run", and calls a floor (a plateau) optional.

## Decision

- **The setting** is `learning_rate` on `server`, one plain number above 0 and at most 1
  (E123 otherwise), format 0.19. A single number can be a parameter, so a scenario or a search
  can vary it, and the settings form shows it as any number. The first unit's time is
  `service`, drawn as before for each service, so the server's stream does not change.
- **n counts the services the server has started in the replication**, from 1, warm-up
  included. The warm-up is part of the run that learns; leaving it out would make the curve
  restart, or stand still, at a statistical boundary. Each replication starts from unit 1, as
  every other state does.
- **The units of a server learn together.** An Ithax server's units have no identity (an item
  takes any free one), so a curve per unit would need one. Someone who wants a curve per
  worker uses one server per worker.
- **One service is one unit**: a batch counts once, as it is served once, and a service that
  a failure suspends and resumes is not a new unit. Starts are counted, not completions, so
  that n is known when the time is drawn and two services in progress have different numbers.
- **No floor.** The spec text does not ask for one; it would be a further optional setting.
- **W201 counts a server with a rate below 1 with a mean service time of 0**, the limit its
  times fall towards, for itself and in its pool: "the queue will grow without limit" is not
  true of it, however overloaded it starts. What the pool's other servers need still counts, and
  so does a schedule that leaves no unit, since a server that serves nothing learns nothing.

## Consequences

- Spec 1 "Versioning" and the W201 row, and spec 2 "Block reference", "Learning curve" and
  "Benchmark definitions" say so. The benchmark is `benchmarks/learning_curve`; the published
  unit times are a test marked `benchmark`, since no metric reports a unit's time.
- A model that runs long at a low rate reaches service times near 0. That is Crawford's
  formula; whether it describes the work is the modeller's judgement.
- A learning server that stays overloaded for the whole run gets no W201; the W210 warm-up
  check and the findings on its queue still speak.
- A floor, a curve per item kind and learning carried between shifts are not built.

## Dependencies added

None.
