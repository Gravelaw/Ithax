# The step of an agent model comes from its rates

## Status

Accepted, 2026-12-25, M23f (#806). Readings (reversible).

## Context

A new `agent` project steps by 1 day. An epidemic of 5,000 people with rates of 1.5 and 0.5 per day
then peaks at 1,911 ± 30, where the mean field gives 1,519. Nothing warned, and the range over the
replications looked like the whole uncertainty. The council asks for a warning when a rate times the
step can pass about 0.1, a new model's step from its fastest rate, and a label that says what the
range covers (SYS-2).

## Decision

- W207 is a warning at load, so it shows in Problems and on the Experiment screen before a run. It
  adds up the rates out of one state, since they compete, and takes a contact's share as 1. Contacts with
  different states cannot all be 1, so the fastest one counts.
- "About 0.1" is read as above 0.1 as four figures show it (0.1001): the shipped epidemic, at 0.05, does not warn.
- The step suggested is the model's own divided by 2, 4 or 5 times a power of ten, or by 10, as for
  W212, so the length stays a whole number of steps.
- The service fits the step after it applies the edits (`ithax.model.new_step`).
- "A new model" is one that gets its first transitions in a batch of edits while its experiment
  still has the step of 1 d a new project has. The step is then set to the one W207 would suggest.
  A batch that sets the step itself, or any other step, is left as it is. A step the user set to
  exactly 1 d in an earlier batch cannot be told from the default while the model has no transition,
  also when its transitions were removed since.
- A new step is at most 1,000 times shorter, which reaches rates of a few per hour. Rates by the
  minute with a length of 100 days would give a run nobody waits for; there W207 warns, and the length is the user's to change.
- A rate changed later does not change the step, nor one that could not be read in the batch that
  brought it (its parameter came later, or another value was wrong): W207 warns instead.
- The label is the engine's `method` text, "step 1/20 d (the range covers chance, not the step)".

## Consequences

- An agent run is not repeated at half its step, as a system dynamics run is: chance would hide a
  small move, and the replications would cost twice again.
- The rule is about the hazards of one step. It does not bound the error of a long run; the
  benchmark `sir_agents_fast` checks one model against its limit, within 3%.

## Dependencies added

None.
