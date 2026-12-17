# One milestone is built at a time

## Status

Accepted, 2026-12-17, M21 (#111). Owner decision, relayed by the orchestrating session; not
a reading. Supersedes `docs/decisions/2026-12-06-parallel-m21-m22-m23.md` from this date.

## Context

Guide rule 2 says milestones are built in order, the next starting only when the current
one's acceptance checks pass (owner decision F8, 2026-11-13). Two owner instructions made
exceptions:

- M18, M19 and M20 in parallel (`docs/decisions/2026-12-04-parallel-phase-2-milestones.md`);
- M21, M22 and M23 in parallel (`docs/decisions/2026-12-06-parallel-m21-m22-m23.md`).

On 2026-12-17 the orchestrating session relayed the owner's decision in these words: "from
now on, only one milestone is built at a time, which replaces the parallel M21, M22 and M23
instruction". M23 only finishes its close-out (its stabilisation ticket #544 and its draft
close-out PR). After M21 closes, the next milestone starts only on the owner's word.

## Decision

- Only one milestone is built at a time. M21 builds its remaining items and closes; M23
  finishes only its close-out, and builds nothing new.
- The next milestone after M21 starts only when the owner says so, not when M21's acceptance
  checks pass.
- The record of 2026-12-06 is not edited (records only grow); this record supersedes it. Its
  rules for shared `main` (merge, never rebase; spec versions sequenced at merge; one purpose
  and about 400 product lines per PR) stay, as they hold for any session.

### The same day: M21 split

Later on 2026-12-17 the owner cut M21's scope (relayed by the orchestrating session): M21
finishes #539, #543, #111, #511, #512 and #515, then its stabilisation ticket and close-out.
Its other items (#116, #118, #269, #270, #271, #506 to #508) move to two new milestones,
M21a and M21b, which a replan defines (PR #550); the judge's decisions on #545, #546 and #548
apply when they are built. Branches already built for them are kept as backups under their
own names, with no PRs, and are reviewed afresh when those milestones open. One milestone at
a time still holds: M21a starts only on the owner's word, after M21 closes.

## Consequences

- Guide rule 2 no longer names M21, M22 and M23 as an exception, with a dated line under
  "Changes in this version".
- `docs/STATUS.md` does not say milestones run in parallel, so it is unchanged here.

## Dependencies added

None.
