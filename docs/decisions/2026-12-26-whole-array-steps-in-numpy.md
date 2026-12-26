# Whole-array steps and batches are borrowed from JAX, in NumPy

## Status

Accepted, 2026-12-26, owner decision: "Can we borrow concepts from JAX and implement whereever needed via numpy?" The
list below is a reading of it, from the measurements in `docs/research/council-2026-12-26/jax.md`.

## Context

`2026-12-26-no-jax-for-now.md` left one question to the owner: agents as arrays make Ithax the author of the loop that
Mesa holds today.

## Decision

| Idea | Where | When |
|---|---|---|
| One array for all agents, stepped at once | `agent` runs, with today's draws and equal counts (#1033) | After M23f's fixes, with a check at half the step |
| Many settings in one run | Studies of stock-and-flow models, through PySD's own arrays | M26, above roughly 250 to 450 settings |
| Many replications at once | Simple first-come queues, as a fast path beside SimPy | Later; needs its own decision |
| Gradients, compiling | Nowhere | The gradient through yes/no draws is 0, and SciPy fits a model fast enough |

**Rule 7 stays for equations.** Stepping agents applies the model's rules and integrates nothing; a hand-written Euler
loop stays barred.

## Consequences

#1033 moves from M26 to M23f, since agent models lack the check at half the step: Ithax's own step moved the peak of an
epidemic by 7% with no warning. `2026-12-26-agents-as-one-array.md` says how it was built and that Mesa stays.

## Dependencies added

None.
