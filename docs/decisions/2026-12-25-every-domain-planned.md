# Every domain has a place in the plan

## Status

Accepted, 2026-12-25, as the plan the owner asked for: "We are here to build a full fledge product for all
domains. As such we need to work on the same. Ask the council to revisit the same". That is a request to plan,
not an approval of the plan. **Proposed, until the owner answers #942:**

- the rows after release 1.0 in the guide's table (M36 to M51) and their lanes, in place of "one at a time"
  (#849) and of #315's placeholders P3-1 to P3-4;
- work on add-ons before the Phase 2 release, which #308 rules out, and M38's calculators for annexes E and H
  before annex A is done, which #315 rules out;
- what release 1.0 gains, listed below. It keeps the owner's four subjects and grows by up to one milestone.

## Context

The first council round said that the plan should not depend on exceeding other products in every domain.
Several domains were in no milestone. The second round (`docs/research/council-2026-12-25/coverage/`)
planned all of them, and studied AnyLogic, FlexSim, Simul8 and Modelica tools for what Ithax lacks.

## Decision

- **Seventeen milestones follow or join the table:** M35 to M51. The order within a lane is the guide's.
- **M24a is split.** Travel, conveyors and tanks become M24b, and both stay in release 1.0.
- **Release 1.0 gains (proposed):** five process features in M24a (#921 to #925), two for runs and searches in M26
  (#926, #927) and units in a plan in M26a (#939). The tools seat offered them in exchange for moving conveyors
  after 1.0. Conveyors stay for now, and moving them is the first cut if 1.0 grows too large.
- **M35, "a new domain is a folder", comes first after the beta tag.** It takes #604 from M31 and #605 from
  M25, because M24a, M26a and M26 change the same files. #816, #902 and #903 are small
  fixes that open no milestone, so they start before the beta; #903 waits for M24's last format change.
- **M45 to M47 replace the placeholders P3-2 to P3-4 of #315, and M37 replaces P3-1.** Each now answers one
  question a user asks. P3-5 waits, with its reasons, on #941, and with it the width profiles and spectra of
  P3-4, which only the rolling mill needs.
- **"Named user" becomes "named first question and published answer".** The record of what 1.0 holds had,
  as a reading, that each later milestone starts with a named user. About thirty such people cannot be found
  first. Two facts are shown for each domain instead: *checked*, and *used by N people*, with 0 shown as 0.
  M26c keeps its rule of one person of the trade.
- **A domain is checked when it has all six:** an engine or calculator with its licence record; two known answers
  in CI, one published; use in the app by pointer; a template with a lesson; the assistant, with a parity
  test; a guide page that also says what it does not answer.

**Readings (reversible):** the order inside each lane; M42 taking the controller blocks; what sits on #940 and
#941 rather than in a milestone.

## Consequences

- 42 issues (#901 to #942) and 19 GitHub milestones were added, one of them for issues with no place yet.
- Until #942 is answered, the rules stand: two milestones at once, one at a time after 1.0 (#849), no Phase 3
  milestone before M29 closes (#315), and no add-on work for physics before the Phase 2 release (#308).
- The full plan is about 47 milestones the size of M23. No date is promised.

## Dependencies added

None. Each package is recorded when its milestone adds it (`2026-12-25-base-packages-and-add-ons.md`).

- 2026-12-25: the owner approved the plan and its start beside release 1.0 (#942): `2026-12-25-new-domains-start-now.md`.
- 2026-12-26: M35 starts once M21a closes, before the beta: `2026-12-26-m35-before-the-beta.md`.
