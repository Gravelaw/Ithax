# Every domain is approved, and new domains start now

## Status

Accepted, 2026-12-25, by the owner: "Approve, start new domains now", chosen on a card that asked to approve the
plan for every domain and when it starts (#942, option A). It approves what
`2026-12-25-every-domain-planned.md` marked as proposed.

## Context

The plan has about 47 milestones the size of M23, 14 of them for release 1.0. At most two milestones ran at once
(`2026-12-25-m24-beside-m23i.md`), and the domains after 1.0 followed it one at a time (#849).

## Decision

- **Up to three milestones run at once.** Two places are for release 1.0 and one is for the rows from M36 on and
  the others after 1.0. Release 1.0 is served first: when both need the same file or the machine, the new domain waits.
- **The third place starts with M36** (statistics), then M37 (machine parts). M38 and M33 (routing) follow; M33
  needs M35. What is not complete stays out of the interface's menus.
- **After 1.0, the lanes hold**, one milestone open in each, in place of "one at a time" (#849). The limit stays three.
- **#315 changes.** M37 and M45 to M47 replace the placeholders P3-1 to P3-4. A milestone on specs 6 and 7 may start
  before M29 closes. Each annex still passes its benchmarks before the next annex's work, except M38's calculators.
- **#308 changes in one point.** M51, the add-ons, may start before the Phase 2 release when release 1.0 does not
  need the place. Its other conditions stand.
- **Release 1.0 gains** #921 to #927 and #939, up to one milestone of work, and keeps conveyors (M24b).

**Readings (reversible):** which milestone takes the third place next, when more than one could.

## Consequences

- Guide rule 2, `AGENTS.md` and `CLAUDE.md` say three. The rule that two milestones do not depend on each other or
  change the same files holds for all three.
- Agent use rises by about half. At most 3 agents run inside a milestone, as before.

## Dependencies added

None.
