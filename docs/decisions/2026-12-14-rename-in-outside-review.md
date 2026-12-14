# A block's rename in the review of an outside change

## Status

Accepted, 2026-12-14, M21 (#263, M9-44): the owner-delegated judge's decision on #498
(comment 7709192048), which the owner may overrule.

## Context

The review of an outside change listed a rename as a removal and an addition, and each
reference the rename changed as a change of its own. The first build of #263 grouped them by
renaming every text equal to the old id: that missed a name inside a system dynamics
expression, which the service's `rename_component` rewrites, and took in a label equal to
the id. A Reject of such a group wrote the model back by hand and could leave an expression
naming a block that no longer exists (the class of review of PR #483).

## Decision

- Option (a) of #498. `reviewChanges` (`ui/src/canvas/review.ts`) finds a rename as one
  removed and one added component, the one the removed one becomes when renamed, paired
  only when the pairing is unique.
- What a rename explains is read from the component types `GET /v1/schema` describes, as
  `ithax.model.references` reads them: `refers_to` settings (text or list item), expression
  settings by whole identifier (`$name` is a parameter), connection ends and objective or
  constraint metrics by `<id>.`. A change joins the group only when the rename explains all
  of it; no text is matched for being equal to the id.
- One row, "Renamed: block a → b (n references)". Accept takes it into the baseline and
  writes nothing. Reject sends `[{"edit": "rename_component", "id": b, "new_id": a}]` with
  `base_revision`, one undo step, so the service renames every reference it finds; E180 is
  shown and nothing written. Reject all stays a whole-model write.
- `tests/fixtures/rename_cases.json` holds the cases both sides must agree on, with the
  component types they read. `tests/model/test_rename_cases.py` checks the service gives
  each `after`, that every component form of the walker appears in a case, and that the
  types are the schema's; `review.test.ts` checks the review sees each case as one rename.

## Consequences

- No `/v1` change; nothing is recorded in `tests/compat`.
- A new reference form in the walker fails `tests/model/test_rename_cases.py` until a case
  shows it, and the review then fails until it reads the form.
- Deferred, as follow-up issues: option (c), an additive `renames` field on the `model`
  event (#506); a rename combined with another edit of the same block (#507); parameter
  renames (#508).
- The system dynamics types are not yet served by `GET /v1/schema` (#445), so until they
  are, a rename in a system dynamics model shows as a removal and an addition in the
  running interface; the fixture and the tests read the catalogue's descriptions.
- An expression setting the rename leaves exactly as written also counts as explained,
  since the interface does not parse and the service leaves an expression it cannot parse
  as it is; the rename back leaves it so too (review of PR #505).

### Judge decision (owner-delegated), 2026-12-14: B, limited to the rename

Fifth review of PR #505: the user's own write at an item the rename back moves (a
connection out of `counter`, a label on `counter`) left the rename marked, and its Reject
then renamed the user's own work back, or left a connection naming a block that no longer
existed. Of (A) refuse the rename's Reject after such a write, (B) take the rename in with
the write, and (C) check for a dangling name before every write, the judge chose B,
limited to the rename:

- Only the user's own write whose changed items are the renamed block, or items that name
  it (as `renamedItem` reads them), takes a marked rename into the baseline
  (`renamesBuiltOn` in `ui/src/canvas/review.ts`). Every other marked item still comes in
  only by Accept; this is not widened.
- The notice, exactly: "Your change builds on the renamed block, so the rename till →
  counter was accepted. To take it back, rename the block." It stays until dismissed and
  does not say that Undo brings the mark back.
- Spec 3 "External edits" states it as the one exception to "only Accept takes a marked
  item in"; its 1.22 entry says so.
- A seeded property test, `ui/src/canvas/reviewSequences.test.ts`, no new dependency: 150
  sequences of 10 steps of outside renames and connection changes, the user's own writes,
  Accept, Reject and Reject all, checked after every step for (i) no own change marked,
  (ii) no connection end or naming setting naming a missing block, (iii) Reject all gives
  the baseline with nothing marked, (iv) no own write leaves marked a rename it wrote
  across. It fails on 68c78d3 and 8606473 (35 sequences each).

The test also found that an item's Accept or Reject while a rename is marked left the old
id behind (Reject put back `arrivals.out → till.in` after `till` became `r1`). Accept of a
rename now renames the block across the baseline, and an item's Accept is taken in under
the old name (`accepted`); the Reject is the next decision.

### Judge decision (owner-delegated), 2026-12-14: C, for item Reject only

C goes into #505 with B, for an item's Reject only. A refusal writes nothing, so the
interface still never rewrites a reference it found itself (#498):

- An item Reject is refused when the model it would write names a missing block that the
  model shown does not already name, so a model already broken does not block every Reject.
  One helper, `missingBlocks` in `ui/src/canvas/review.ts`, reads connection ends,
  `refers_to` settings through the schema's types and objective and constraint metrics;
  the property test's invariant (ii) reads the same helper.
- The messages: "This change names till, which is now r1. Reject the rename of till → r1
  first, or reject all." when a marked rename explains it, else "This change names till,
  which is not in the model. Reject all to restore it."
- A refusal writes nothing, adds no undo step and leaves the marks as they were. Reject all
  is the way out, writes the baseline, and is never checked or refused.
- The property test's 150 sequences, with outside connection changes, pass with no
  expected failure, and also check that the baseline never names a missing block.
- The same sequences with outside additions and removals of blocks still fail with no
  rename involved, by an Accept of one item or the user's own write that names a block
  added from outside. That is #512, an `it.fails` case naming it; it is not fixed here.

## Dependencies added

None.
