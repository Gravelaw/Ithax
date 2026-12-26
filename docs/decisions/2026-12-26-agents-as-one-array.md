# The agents of a run are one array, and its step is checked with chance left out

## Status

Accepted, 2026-12-26, M23f (#1033). It builds the first row of `2026-12-26-whole-array-steps-in-numpy.md` (owner
decision). The parts below are readings (reversible).

## Context

One run of 10,000 agents took 9 to 14 s with a Mesa agent for each. Ithax's own step moved an epidemic's peak by 7%
with no warning, and a range over the replications does not show it.

## Decision

- **One NumPy array of states per replication,** stepped whole, with the draws of today in today's order. A test works
  the counts out agent by agent and asks for the same ones.
- **Mesa stays,** as the model that holds the generator. It takes one draw of its own, so without it every seeded result
  would change; models saved with `run.engine` "mesa" keep loading; and spec 5 plans its spaces for Phase 3.
- **The check leaves chance out.** Replications at half the step cannot tell a step's effect from chance: over 30 of the
  epidemic template the range of the difference in the peak is 13%. So the same rules run once at the step and once at
  half of it for populations of about 10^12, held as counts, with one draw for all who leave a state. This has the
  distribution of the agents' own draws. It solves no equation, so rule 7 is kept.
- **W212 from 3% and half an agent,** where a system dynamics run has 1%. Halving the step W207 suggests moves the peak
  by up to 2.9%, and a count of 0.002 after an outbreak is no answer to protect. For fewer than 50 agents the floor is
  1% of them, since averages are shown in parts of an agent.
- **What chance decides is left out.** The run at the model's step is made twice, and a measure whose curve differs
  between the two, as with two equal opinions, is not judged. Two runs can agree by luck: with one set of draws 14 of
  60 seeds blamed the step while an even split was breaking. So a move counts when five sets of draws all show it.

## Consequences

A model that ran without a warning can now have W212, and Results then give no answer until the step is shorter. What
only a small population shows, such as an epidemic that dies out, is not in the check.

## Dependencies added

None.
