# The Phase 2 plan from M21 on: order, new rows and what each review decided

## Status

Accepted, 2026-12-17. Owner decision, relayed by the orchestrating session: on the four
reassessments of 2026-12-17 the owner said "go with the recommendations made by the agents".
This is the D18 approval for the guide's milestone table. The owner may overturn any item
under "Defaults applied".

## Context

Four agents reassessed Ithax at `main` d1e7332 on 2026-12-17: the plan and the specs, the
code, the product and its use (`docs/research/reassessment-2026-12-17/`), and a Canvas design
for #538. Their main findings on the plan:

- no milestone builds the interface for spec 5's domains (plan review F1);
- M21 is about 30 items with no acceptance row and no end (F2);
- the remote target is done in the service and "not available" in the app (F3);
- nothing has been released, and the next release is nine milestones away (F4);
- outside files are decoded by native libraries inside the service (F5; code review
  findings 1 to 4);
- the product's last step for a student and for a business is weak (product review,
  findings 1 to 6).

The owner had already decided two things: one milestone at a time
(`docs/decisions/2026-12-17-one-milestone-at-a-time.md`, in this PR), and
the cut of M21 (`docs/decisions/2026-12-17-replan-m21-split.md`).

## Decision

The guide's table from M21 on, in build order:

| Order | Row | What | Record |
| --- | --- | --- | --- |
| 1 | M21 | Data import and the walkthrough fixes, cut | `2026-12-17-replan-m21-split.md` |
| 2 | M23 | Unchanged; in stabilisation (#544) | - |
| 3 | M23h | Hardening: bounds on outside input, and a faster gate | `2026-12-17-replan-hardening-and-ci.md` |
| 4 | M23a | Canvas for every model domain (#538) | `2026-12-17-replan-canvas-milestone.md` |
| 5 | M21a | Run monitor, results and the remote target in the app | `2026-12-17-replan-m21-split.md` |
| 6 | M21b | Editing indexed models, and the review follow-ups | `2026-12-17-replan-m21-split.md` |
| 7 | M21c | First use: the product review's High findings | `2026-12-17-replan-ux-before-beta.md` |
| 8 | Beta | The beta checkpoint, `v0.2.0-beta.1` | `2026-12-17-replan-releases.md` |
| 9 | M24 | Reliability, calculators and workforce, with the calculator form | this record |
| 10 | M26 | Design studies and surrogates, with the study screen | this record |
| 11 | M25 | Physical models, after the domain and stepped-adapter seams | this record |
| 12 | M25a | Multibody models, with paged run tables | this record |
| 13 | M27 | Windows through WSL 2, with #271 | this record |
| 14 | M28 | MCP hardening, shrunk | this record |
| 15 | M29 | Phase 2 release | this record |

Decided here:

- **Numbers.** M24 to M29 keep their numbers, because issues #286 to #288, #274 to #276 and
  the spec rows use them. A new row takes a letter. The table is in build order, not number
  order.
- **M26 before M25** (plan review, owner decision 6). Studies are what a small business asks
  for, need no new engine install, and Phase 3's P3-1 waits on them. M26 runs over a process
  model and a system dynamics model; the study over a physical model moves to M25.
- **M25 is split** into M25 (OpenModelica and FMPy) and M25a (MuJoCo). An engine with an
  outside toolchain is a milestone by itself, and M25a can move to Phase 3 alone.
- **M28 shrinks.** Parity tests land with each feature, as C6 already says; M28 audits them
  and keeps Streamable HTTP, the import tool, the typed routes and the different-assistant
  trial. It gains the "Connect an assistant" page (product review, finding 10).
- **M27 takes #271** (the shell's capabilities, plugins and folder picker): it is shell and
  packaging work (plan review, table row 11).
- **M24 to M26 each name their interface** (plan review F1): the calculator form, the study
  screen, the component diagram, bodies and joints.
- **M29's lines name what is checked** (plan review F12): the walkthrough script and its pass
  rule, and `pytest -m perf` against the recorded baselines.
- **#430 unblocks M24 and M26** (`docs/decisions/2026-12-06-studies-surrogates-calculators.md`).

Where two reviews, or a review and the owner's instruction, disagree:

1. **#111 and the baseline bugs #511, #512 and #515.** The plan review puts #111 in M21a and
   the three bugs in M21b. The owner's instruction of 2026-12-17 keeps all four in M21. The
   owner's instruction decides.
2. **The decode worker and #539.** The plan review (owner decision 8, default A) and the
   code review (finding 3) want Parquet import to land through the decode worker. The owner's
   order finishes #539 in M21 and builds the worker in M23h, after M23. The owner's order
   decides: #539 merges with pyarrow in its own bounded child
   (`ithax.model.bounded_child.run_child`) once its open P1 is fixed, and M23h then
   generalises that helper into the worker and moves every other decoder into it. Reason: M21 is one review
   round from closing, and the worker is a design of its own. The cost is one alpha build
   (M21's) in which openpyxl and PySD still decode in the service; it is not announced.
3. **The Canvas steps.** The Canvas design puts steps 0 to 2 with M23's stabilisation and
   steps 3 to 8 in one or two milestones; the plan review has one M23a. One M23a, steps 0 to
   9: M23's stabilisation is fix-only and is closing, and one milestone has one gate.
4. **Indexed editing and the beta.** The plan review builds M21b after M26, to keep it away
   from the Canvas files. The product review rates it High for business (finding 6), and the
   owner wants the High findings before the beta. M21b moves before the beta: it starts
   after M23a has merged, so the plan review's reason is met.
5. **Where the beta is.** The plan review puts it after M21a, "about three milestones from
   now". With the hardening step, the Canvas and the High findings before it, it is the
   eighth step. The owner's instruction (the High findings before the beta) decides; the
   alpha tags at every close give the earlier builds the plan review wanted.
6. **The code review's larger refactors** have no place in the plan review's table. The
   domain plug-in and the `SteppedAdapter` base open M25, because the code review asks for
   them "before the next domain milestone starts" and M24 and M26 add no domain (#430 made
   calculators stateless and a study an experiment object). Paged run tables go to M25a,
   whose trajectories need them; the cap that protects the service is M23h's.
7. **The product review's Medium findings** are filed as issues. Findings 8, 12 and 17 are
   M21a's (the same screens), 7 is M26's, 10 is M28's, and 9, 11 and 13 to 16 are M29's,
   re-ranked by the beta's walkthroughs.

### Defaults applied

Each is a reviewer's recommended default for a question the review listed as the owner's.
The owner may overturn any of them.

| # | Question | Default applied | Source |
| --- | --- | --- | --- |
| 1 | v0.1.0 | Overturned by the owner on 2026-12-17: `v0.1.0` is tagged at `release/0.1` a9944f7, prepared by the orchestrating session and published by the owner (`2026-12-17-replan-releases.md`). #102's checks are still asked for at the beta | Plan review, decision 2, A, then the owner |
| 2 | Decoder isolation before #539 merges | Not the reviewers' default: B, by the owner's order (item 2 above) | Plan review, decision 8 |
| 3 | Review of a documents-only PR | Green CI and one review, two rounds at most | Plan review, decision 9, A |
| 4 | Bug reports from outside at v0.2.0 | Closed until Phase 4, as C9 says; the trademark search and the lawyer's review are asked of the owner now | Plan review, decision 10, B |
| 5 | Sampling the judge | The owner is sent one verdict in five with each digest | Plan review, decision 11, A |
| 6 | When the Canvas is built | Steps 0 to 9 in M23a, before any other feature milestone | Canvas design, question 1 (A, as item 3 above) |
| 7 | Information links | Derived from expressions only | Canvas design, question 2, A |
| 8 | A state's and a cloud's position | Under the owning component's `ui`; no format change | Canvas design, question 3, A |
| 9 | Who renames a state | The interface in M23a; a service edit for M28 | Canvas design, question 4, A then B |
| 10 | A system dynamics model's `time_unit` | The edits reach `/time_unit` (additive to `/v1`) | Canvas design, question 5, B |
| 11 | Layout of a model with no positions | A layered placement in the interface; no dependency | Canvas design, question 6, A |
| 12 | Gallery and the Outline | Only drawn domains are listed | Canvas design, question 7, A |
| 13 | One type name in two domains | A clash is a load-time error in the adapter registry | Canvas design, question 8, A |
| 14 | A new block's starting state | Asked as an owner-decision issue for M21c, with "to fill in" (option a) as its default | Product review, finding 5 |
| 15 | M21b before the beta | Moved before it (item 4 above) | Product review, finding 6 |
| 16 | The domain plug-in, `SteppedAdapter` and paged tables | M25 and M25a (item 6 above) | Code review, "Recommended refactors" |
| 17 | The pre-release version | `v0.2.0-alpha.<n>` at each close, from `v0.2.0-alpha.1` at M23's close (79bf9af); `v0.2.0-beta.1` at the checkpoint | Plan review F4 |
| 18 | Regression factor for the nightly performance run | 1.5 times the last recorded value | Plan review F12 |

Defaults 7 to 13 touch spec 3, spec 1's `ui` note and `/v1`; the spec change of M23a's step 0
carries them, and questions 3 to 5 of the Canvas design stay blocking for the step each names
until the owner or the judge confirms them.

## Consequences

- The guide's "Milestones" table and text, `docs/research/phase-2-milestones.md` and
  `tests/test_phase_2_milestones.py` (lettered rows, the build order) change in this PR.
  `tests/test_docs.py` reads a lettered row in `docs/STATUS.md`.
- Each row from M21 on, and the beta checkpoint, is a GitHub milestone
  (`2026-12-17-replan-tracking.md`).
- Every milestone from M23h on gets its tagged acceptance rows before it starts
  (`2026-12-17-replan-process-rules.md`). The spec changes themselves (the Canvas text, the
  interface rows, the drift the plan review lists under "Spec fixes") are made by the
  spec-content PRs that follow, not here.
- `docs/decisions/2026-12-04-parallel-phase-2-milestones.md` and
  `docs/decisions/2026-12-06-parallel-m21-m22-m23.md` stand as history: no later milestone
  runs in parallel without a new record.

## Dependencies added

None.
