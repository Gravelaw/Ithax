# M35 starts once M21a closes, before the beta

## Status

Accepted, 2026-12-26, by the owner: "Yes, once M21a closes", chosen on a card that asked whether M35, the
groundwork that routing needs, starts before the beta. It changes one point of
`2026-12-25-every-domain-planned.md`, which put M35 first after the beta tag.

## Context

Routing (M33) has its solving core (#1037), and the rest of it needs M35's `Domain` object (#604). So does
scheduling (M31), which release 1.0 holds. M35 changes the model layer and all four domains, so it would clash
with M21a, which was in progress.

## Decision

- **M35 starts when M21a closes.** It does not wait for the beta tag.
- **Routing waits for M35** and then goes on with its model file, API and MCP tool, route plot and template (#627).
- #816, #902 and #903 may still start at once.

**Reading (reversible):** M35 takes M21a's place among release 1.0's two milestones, because M31 needs it. M21c, then
M21b, runs beside it when the other place is free, and only while they change no file in common (guide rule 2).

## Consequences

- The beta comes after a change to the model layer. M35's own gates cover it: every benchmark's number is
  unchanged and the model corpus still loads.
- The guide's table and `docs/STATUS.md` list M35 after M21a.

## Dependencies added

None.
