# Release 1.0 holds queues, plans, blending and schedules

## Status

Accepted, 2026-12-25. Owner decision on #849: of three options, the owner chose "Queues, plans, blending,
schedules", which read: "1.0 comes sooner, with Windows; physical models, multibody, routing, forecasting and
physics follow one at a time." It replaces the order in `2026-12-17-replan-milestone-order.md`, and the
place of M30 to M34 in `2026-12-17-planning-workbench.md`.

## Context

The build guide held about 20 milestones before Phase 3, and no text said which of them 1.0 needs. The
expert council found that trust and first use matter more to a new user than more domains, and that nobody
outside the project has used Ithax yet (`docs/research/council-2026-12-25/README.md`).

## Decision

- **In 1.0, in this order after the beta:** M24 (running now), M24a, M26a, M30, M23b, M26b, M26, M26c, M31, M27,
  M28 and M29, which closes it.
- **After 1.0, one at a time:** M34, M33, M32, M25, M25a, then Phase 3.
- **Readings (reversible):** the option did not name M32. The filters and lags that everyday plans need go into M26a,
  and very large plans wait. Each milestone after 1.0 starts with a named user. The order inside 1.0, and of what follows it, is the council's.

## Consequences

- This changes the order of `2026-12-17-replan-milestone-order.md` and the place of M30 and M31 in
  `2026-12-17-planning-workbench.md`. No milestone is dropped.
- What an earlier milestone needs moves with it: the `Domain` object (#604) from M25 to M31, and paged run
  tables (#606) from M25a to M21a.
- M34's link from a forecast to a plan needs plans in a chain, which M26a now builds first.
- M29's row still names v0.2.0. The owner sets the number when tagging.
- Whether Windows means a native build or WSL 2 is still open (#848).

## Dependencies added

None.

- 2026-12-25 (#942): lanes replace "one at a time", and one new domain at a time is built beside 1.0: `2026-12-25-new-domains-start-now.md`.
