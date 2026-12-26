# JAX is not added now

## Status

Accepted, 2026-12-26, as a reading (reversible) of the council's answer to the owner's question: "Also ask the
council on feasibility of jax in the project for simulation and optimisation pieces".

## Context

JAX 0.12.2 was measured on 4 shared processor cores without a graphics card, against today's engines and against
plain NumPy, SciPy and Numba (`docs/research/council-2026-12-26/jax.md`).

## Decision

**No JAX in the base package, and no milestone that needs it.**

| Piece | Why not |
|---|---|
| Queues | Failures, shifts and pools need a list of events. For simple queues NumPy is as fast |
| Stock and flow | Ahead only near 100,000 runs at once: about 3 s, Numba 4 to 4.5 s, NumPy 11.5 s. No JAX engine was found that reads XMILE |
| Agents | NumPy arrays do the same: 0.11 to 0.14 s for a run of 10,000 agents, JAX 0.07 to 0.12 s, Mesa 9 to 14 s |
| Plans | A JAX solver took about 3 s where HiGHS took 0.03 s. It has no whole numbers and no proof |
| Search on a simulation | The gradient through yes/no draws is exactly 0; the true slope was not |
| Fitting a model (#837) | SciPy took 0.1 to 0.2 s, JAX about 2.8 s the first time |

It would add 325 MB, against the 100 MB limit for one package of the base. Its support for Windows on the
processor is marked experimental, and its random draws may change between versions, where spec 1 promises streams.

## Consequences

- #1033 asks for the agent model on NumPy arrays. That makes Ithax the author of the loop, so guide rule 7 needs an
  owner decision first.
- #837 uses `scipy.optimize.least_squares`.
- The question is opened again when a user needs studies above about 100,000 runs or fits with more than about 50
  parameters (a judgement; 3 and 23 were measured), when a graphics card becomes a supported target, or when a
  maintained JAX engine reads XMILE. It would then be an add-on (spec 9).

## Dependencies added

None.
