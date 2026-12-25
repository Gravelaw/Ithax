# The Canvas draws each domain in its own notation, with a read-only outline for the rest

## Status

Accepted, 2026-12-17. Owner decision: the owner accepted the Canvas redesign for #538
with the recommended default of each of its eight questions. Builds on
`2026-12-15-gallery-shows-openable-domains.md`, which stays as written.

## Context

The interface draws `process` and `optimization` models. The service makes and runs
`system_dynamics`, `agent` and `chain` models too (M23), and M25 adds `physical` and
`multibody`. A model of a domain the interface does not know is opened on the process
canvas and drawn wrongly (#538): no line for a flow's `from` and `to`, process blocks in
the palette, no field for an expression. #537 hid the two spec 5 templates from Home.

The design note `docs/design/canvas-redesign.md` proposes one Canvas frame with a notation
per domain and a read-only outline for a domain without one, and asks eight questions.

## Decision

1. **When.** The read-only outline is built now, as the first step of milestone M23a. The
   frame, the stock-and-flow notation and the agents notation are the rest of M23a, before
   M25.
2. **Information links are derived only.** A link in a system dynamics model is read from
   the expressions and never stored. A drag between two items opens the target's
   expression with the name inserted as a draft. No arrow is stored under `ui`.
3. **Places under `ui`.** A state's place is kept in its population's `ui`
   (`states.<name>`), and a cloud's place in its flow's `ui` (`from_at`, `to_at`). No
   format change: `ui` keys are unchecked. Spec 1 lists the keys so another client writes
   the same ones.
4. **Renaming a state.** The interface does it now, as one batch of documented edits
   through one helper that also draws the arrows. A service edit that renames a state, for
   the interface and for assistants, is planned for M28.
5. **`time_unit`.** `set_path` reaches `/time_unit` in a `system_dynamics` model, so the
   Experiment screen can change it. Additive to `/v1`. `remove_path` there is refused by
   the schema pass, since the key is required.
6. **Layout.** A model without places is laid out by a layered placement written in the
   interface. No layout library is added: not dagre, and not elkjs, which is EPL-2.0.
7. **Gallery.** Home does not list a template of a domain shown only as the outline.
8. **Type names.** One component type name in two installed adapters is a load error of
   the adapter registry, where the first adapter's description was kept silently. A second
   annotation keyed by domain is not added now.

## Consequences

- Spec 3 version 1.38: "Screens", the new "Domains the interface opens", "Canvas
  behaviour" (Notations, Views, Positions, the general Add, Connect, Delete, Rename and
  References, "System dynamics models", "Agent models", "A domain the Canvas cannot
  draw"), the stepped fields of the Experiment screen, `/time_unit` in "Model edits",
  "Performance targets", "Design before building", "Research before building" and the
  acceptance rows tagged M23a. What is not built is marked "planned for M23a".
- Spec 1 version 1.48: the `ui` keys the Canvas writes (informative), and the type-name
  clash in "Engine contract".
- Spec 4 version 1.18 and spec 5 version 0.14: the gallery from M23a, the "Canvas style"
  column, and the M29 walkthrough row.
- `docs/design/canvas-redesign.md` holds the design, the survey and the phased plan.
- Nothing changes for a `process` or `optimization` model. No model format version
  changes. The `/v1` changes are additive: `time_step` for `set_experiment` and
  `remove_experiment_field`, with a new experiment of a stepped domain starting from the `length` and
  `time_step` its edit gives, without `warmup` or `replications` (M23a; review of PR #620), `/time_unit` for `set_path`
  (M23a) and the state rename edit (M28).
- From the review of PR #620: the Parameters panel gains a unit field (no `/v1` change;
  `set_parameter` takes `unit`, #530); the two build-by-pointer rows compare the saved
  model without `ui`, `format_version` and `meta.description`; `set_ui` replaces `ui`
  whole, so the interface sends the whole object; the first state of a population writes
  `/states` whole; Run on an empty stepped model is held back by the interface.
- Left for their own decisions: a drawing of a chain; the `physical` and `multibody`
  notations (M25); block diagrams and fault trees (M24); grouping and sub-models.
- The version numbers above are the next free ones after `main` at 0a36b80.

## Dependencies added

None.

- 2026-12-25 (#579): the survey moved from the design note to
  `docs/research/spec-3-canvas-notations.md`.
- 2026-12-25 (#580), a reading of decision 8: the load error is for one type name in two
  domains, as #580 says. Two engines of one domain describe the same types, and spec 1 lets
  `run.engine` choose between them, so they are not a clash.
- 2026-12-25 (#580, review of PR #958): an adapter may take several domains, so two adapters
  clash when they have no domain in common, whatever the order each lists them in.
