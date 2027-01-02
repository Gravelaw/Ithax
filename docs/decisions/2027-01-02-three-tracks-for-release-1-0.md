# Three milestones of release 1.0 may run at once

## Status

Accepted, 2027-01-02. Owner instruction to allow more parallel work and change `AGENTS.md` (#1154); the limits and how the
places are shared are a reading (reversible). The owner's words: "Can we do tasks in parallel? i know we have
restricted how many agents can be called in agents md , but we can modify that", then "Lets change the agents md piece
first". Changes one point of `2026-12-25-new-domains-start-now.md`: how the three places are shared.

## Context

The rule allowed three milestones at once, two for release 1.0 and one for a new domain. `AGENTS.md` said "at most 3
run in parallel" of agent sessions, which could be read as 3 in all. Between the owner's two messages,
Claude proposed in the project chat three tracks for release 1.0 with at most 3 agents each: simulation, optimization,
and reliability with the release.

## Decision

- **Up to three milestones run at once, and release 1.0 may take all three places.** Until it is
  out, a domain that follows it takes at most one, and only when release 1.0 does not need it. After it, the lanes hold
  as before.
- **At most 3 agents run inside each milestone**, so 9 at most.
- **What keeps them apart stays.** No milestone depends on another that runs beside it or changes the same files; a
  part that must change a shared file waits for the other's changes to merge. Each PR still needs all CI checks
  green and a second review.

**Readings (reversible):** the owner named neither the limits nor how the places are shared; both are the
proposal's.

## Consequences

- Guide rule 2 and "Lanes", `AGENTS.md`, `CLAUDE.md` and `docs/agents/drawbacks.md` say the same.
- More agents use the owner's Claude allowance faster, and a PR that shares a file with another merges `main` and is
  checked again.
- This record starts no milestone. Which ones start, and whether the beta is dropped, are the owner's to say.

## Dependencies added

None.
