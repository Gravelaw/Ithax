# M23a builds the Canvas for every model domain

## Status

Accepted, 2026-12-17. Owner decision, relayed by the orchestrating session ("go with the
recommendations made by the agents": a Canvas milestone, M23a, built from the Canvas
design's phased plan).

## Context

The interface draws two domains and the service runs five. A `system_dynamics` or `agent`
model opened in the interface is drawn wrongly, #537 hides the two M23 templates from Home,
and M24 to M26 would each add a domain or a screen with the same gap (#538; plan review F1).
Spec 5's acceptance row for M29 needs agents to build one model of each new domain in the
app. The Canvas design of 2026-12-17 for #538 proposes one frame with a notation per domain,
a read-only Outline for a domain with no notation, and a phased plan of steps 0 to 10.

## Decision

- M23a is built straight after M23 and the hardening step, before any other feature
  milestone.
- Its steps are the design's: 0, decisions, spec text and wireframes; 1, the registry and
  its contract test; 2, the read-only Outline; 3, `GraphView` and the process notation, by
  moving; 4, the plan notation and one frame; 5, fields and screens for stepped domains;
  6, the stock-and-flow notation; 7, the agents notation; 8, the gallery, Learn mode and the
  performance and accessibility records; 9, a read-only drawing of a chain.
- Steps 0 to 8 are the gate and close #538. Step 9 is built last and does not gate the
  close: a chain already opens in the Outline after step 2.
- Step 10 (the `physical` and `multibody` notations, block diagrams and fault trees) stays
  with M25, M25a and M24.
- Steps 0 to 2 are not attached to M23's stabilisation, as the design offered: that ticket
  is fix-only and M23 is closing.
- The design's eight open questions take their recommended defaults; they are listed in
  `docs/decisions/2026-12-17-replan-milestone-order.md`, "Defaults applied", items 6 to 13.
- The code review's two interface items are settled inside M23a, as it asks: one
  request-ordering primitive for the screens, and whether an edit answers with the whole
  model.

## Consequences

- The guide gains the M23a row; spec 3 gains the Canvas text, its acceptance rows and the
  section "Domains the interface opens" in step 0's PR, which the spec-content work writes.
- No move and no behaviour change share a pull request (the design's rule for steps 3
  and 4).
- M21b's files (the Plan view) are not touched by another milestone until step 4 has merged.

## Dependencies added

None.
