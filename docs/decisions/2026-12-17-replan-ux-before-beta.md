# The product review's High findings are fixed before the beta

## Status

Accepted, 2026-12-17. Owner decision, relayed by the orchestrating session ("go with the
recommendations made by the agents", with the High findings placed before the beta
checkpoint).

## Context

The product review of 2026-12-17 (`docs/research/reassessment-2026-12-17/product-and-ux.md`)
walked the built interface. Everything ran, but the last step for each audience of spec 0 is
weak. Its High findings:

1. the Results headline often misses the point of the model (5 of 7 simulation templates);
2. Build mode does not help a business user build;
3. lessons are read, not done;
4. error and guidance text speaks the file format;
5. a new block or decision starts broken, and the defaults mislead;
6. indexed plans and plan data cannot be edited in the interface.

## Decision

- **M21c, "First use: the answer, the words and the starting state"**, holds findings 1
  to 5 and is built before the beta checkpoint. Finding 6 is #118, which is M21b's; M21b
  moves before the beta for it.
- A separate row, not more items in M21a: M21a would otherwise repeat M21's fault, many
  unrelated items on shared screens.
- The review's order is kept inside M21c: findings 1, 4 and 5 first, then 3, then 2.
- Finding 5 departs from spec 3's "Add" rule and the review gives two options without
  choosing. It is filed as an owner-decision issue for M21c with option (a), a calm
  "to fill in" state until the first Run attempt, as its default. The parts both options
  share are not blocked: a new decision's lower bound of 0, minutes as the default time
  unit, the unbounded decision named in the finding, and no invalid state saved by one click.
- Finding 2 changes spec 4 (a "your numbers" sheet per template); its tagged rows are
  written before the work.
- The Medium findings (7 to 17) are issues in the milestones their screens belong to
  (`docs/decisions/2026-12-17-replan-milestone-order.md`, item 7).
- The review's cheap proxies for cognitive load (clicks to a first own result, unexplained
  terms on screen, error codes on the happy path, whether the headline answers the task) are
  recorded by the beta's walkthroughs as baselines; they are not gates (#206).

## Consequences

- The guide gains the M21c row.
- The beta is later than the plan review proposed; the alpha tags at each close are the
  earlier checkpoints (`docs/decisions/2026-12-17-replan-releases.md`).

## Dependencies added

None.
