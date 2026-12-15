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
  across. Its main run fails on 68c78d3 and 8606473 (34 sequences each).

The test also found that an item's Reject while a rename is marked left the old id behind
(Reject put back `arrivals.out → till.in` after `till` became `r1`). A first fix wrote the
item back with the rename's new name (`restoreUnder`), and renamed the block across the
baseline on Accept (`renamedModel`, `accepted`); both were withdrawn by the third ruling.

### Judge decision (owner-delegated), 2026-12-14: C, for item Reject only

C goes into #505 with B, for an item's Reject only. A refusal writes nothing, so the
interface still never rewrites a reference it found itself (#498):

- An item Reject is refused when the model it would write names a missing block that the
  model shown does not already name, so a model already broken does not block every Reject.
- The messages: "This change names till, which is now r1. Reject the rename of till → r1
  first, or reject all." when a marked rename explains it, else "This change names till,
  which is not in the model. Reject all to restore it."
- A refusal writes nothing, adds no undo step and leaves the marks as they were. Reject all
  is the way out, writes the baseline, and is never checked or refused.

This ruling also said that under B the baseline cannot name a missing block. That is not
so: the fourth ruling corrects it (below).

### Judge decision (owner-delegated), 2026-12-14 (third ruling): (b), extended to Accept

- `restoreUnder`, `renamedModel` and the rename mapping in `accepted` are withdrawn: the
  interface's own walk rewrote names in a model it wrote, a value neither the baseline nor
  the outside write held, against #498.
- One product helper, `missingBlocks` in `ui/src/canvas/review.ts`, lists each name of a
  missing block with the item holding it: connection ends, objective and constraint metrics,
  and `refers_to` settings read through the schema's types. An item Reject is refused when
  the model it would write names one, and any Accept, a rename's too, when the baseline it
  would write names one, unless the model shown (or, for Accept, the baseline) already
  names it. An Accept that names the new id of a marked rename says to accept the rename
  first. A rename's own Reject and Reject all are never refused.
- The property test keeps its own oracle, applies (ii) to the baseline too, and adds (v): a
  refusal changes no model, baseline or revision, and Reject all then succeeds.

### Judge decision (owner-delegated), 2026-12-14 (fourth ruling): the third ruling's build

Measured on the same 150 sequences, with the test's own oracle, as seeds failing (ii):

| Build | Baseline names a missing block | Model names a missing block |
|---|---|---|
| 8606473, before B | 28 | 11 |
| B alone, option (a) | 19 | 5 |
| B, C and the Accept refusal | 10 | 0 |

The third ruling's build goes in, up to +600 product lines; (b′), B declining the rename,
and (b″), B taking in the other items naming the block, are rejected.

- B's take-in leaves the baseline naming a missing block when an item naming the block is
  in neither rename's group (two renames, or another outside change to it): #515, with
  its seeds under `it.fails`.
- Reject all is never refused and writes exactly the baseline, so (iii) holds; when the
  baseline names a missing block, a notice names each such item and its block, with no
  repair and no item dropped. A session test pins seed 96.
- The test asserts (i), (ii) for the model, (iii), (iv) and (v) on every seed but 19 and 96,
  where Reject all writes #515's baseline; (ii) for the baseline on every seed but #515's
  ten; and the run with outside additions and removals of blocks on every seed but #515's
  and #512's (14). Each known seed is its own `it.fails` naming its issue.
- Seeds 19 and 96 fail the main run's model half of (ii) by necessity: when (iii) holds and
  the baseline names a missing block, the model Reject all writes names it too.

### Sixth review of PR #505, 2026-12-14

- A process model's metric `model.<measure>` (spec 2) names no block, as
  `_metric_problem` reads it: `missingBlocks` and the property test's oracle skip it, so an
  objective on `model.wip.mean` neither blocks its Reject nor shows in Reject all's notice.
- The notice names every rename the user's own write takes in, not only the last.
- A refused Accept that no marked rename explains says "Accept all, or reject all.".
- A refusal's notice goes with the next write or review action that succeeds, or when an
  outside change changes the marks (seventh review), and a notice
  is dismissed in the session, so it does not show again on another screen.
- Blocks run seed 20 fails for #515's cause (Reject all puts the removed block back, then B
  takes in its rename while an outside disconnect leaves its connection in the baseline),
  so it is labelled #515; #512 keeps seed 14 only.

## Dependencies added

None.
