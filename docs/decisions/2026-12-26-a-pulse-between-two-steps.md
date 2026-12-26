# A pulse that falls between two steps is found in the expressions

## Status

Accepted, 2026-12-26, M23f. Reading (reversible), from the adversarial council of 2026-12-26 (ASIM-5; #1024).

## Context

W212 compares a system dynamics run with one at half its step. A dose given from 1.3 to 1.35 days at a step of
1/4 day falls between two steps of both, so nothing moves, nothing warns, and the run says the dose had no effect.

## Decision

- **Read the times from the expressions.** Each comparison whose two sides are straight lines in `time`, made of
  numbers and parameters, changes at one time. If no step of the half-step run falls between two such times that
  follow each other, W212 says so with the component and the times. No third run is needed.
- **Times that depend on a stock are not covered.** They are known only from the run. Nor is a pulse made by two
  components together, `time` inside a function, or one instant written with `<` and `<=`. Spec 5 lists them.
- **The step suggested puts ten steps in the stretch,** as W212 suggests ten steps for a stock's change. For the one
  time of an `==` no step is suggested, since its value lasts one step however short that is.
- **Two times within 1e-9 of each other are one,** such as `$start + $duration` beside the same time typed.
- **It is a warning, not an error.** A model that runs keeps running, and its numbers do not change.

## Consequences

A stretch whose value happens to equal its neighbours' also warns. That is rare, and a shorter step ends it.

## Dependencies added

None.
