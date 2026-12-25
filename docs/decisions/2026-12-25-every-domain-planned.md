# Every domain has a place in the plan

## Status

Accepted, 2026-12-25, as the work the owner asked for: "We are here to build a full fledge product for all
domains. As such we need to work on the same. Ask the council to revisit the same". What release 1.0 holds is
unchanged (`2026-12-25-what-release-1-0-holds.md`). When the new domains start is the owner's choice (#942).

## Context

The first council round said that the plan should not depend on exceeding other products in every domain.
Several domains were in no milestone. The second round (`docs/research/council-2026-12-25/coverage/`)
planned all of them, and studied AnyLogic, FlexSim, Simul8 and Modelica tools for what Ithax lacks.

## Decision

- **Seventeen milestones follow or join the table:** M35 to M51. The order within a lane is the guide's.
- **M24a is split.** Travel, conveyors and tanks become M24b. Both stay in release 1.0, so its content is
  unchanged. M24a gains the five process features of #921 to #925.
- **M35, "a new domain is a folder", comes first after the beta tag.** It takes #604 from M31 and #605 from
  M25, because M24a, M26a and M26 change the same files. #816, #902 and #903 start at once.
- **M45 to M47 replace the placeholders P3-2 to P3-4 of #315, and M37 replaces P3-1.** Each now answers one
  question a user asks. P3-5 waits, with its reasons, on #941.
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
- #315's rule that no Phase 3 milestone starts before M29 closes stands until #942 is answered.
- The full plan is about 47 milestones the size of M23. No date is promised.

## Dependencies added

None. Each package is recorded when its milestone adds it (`2026-12-25-base-packages-and-add-ons.md`).
