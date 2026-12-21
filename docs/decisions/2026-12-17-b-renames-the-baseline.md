# Decision B renames the baseline's other items too

## Status

Accepted, 2026-12-17, M21 (#515). A reading of the judge's ruling 1 on #515; the owner or
the judge may reverse it.

## Context

Under the judge's decision B on pull request 505 (2026-12-14), a write of the user's own
that builds on a marked outside rename takes the rename into the review's baseline. The
rename's group holds only the items the rename alone explains. An item that names the
renamed block but changed in another way too (renamed by two renames, or also changed or
removed by an outside write) stayed in the baseline under the old name, so the baseline
named a block it no longer had, and Reject all wrote it.

The judge rejected two fixes: (b′) B declines to take the rename in; (b″) B also takes in
the other items naming the block. Ruling 1: B takes in no more than the rename.

## Decision

When B takes a rename in, it then applies that rename, and only that rename, to every other
item of the baseline that names the old block: a connection's ends, a setting that names a
block, an objective's or constraint's metric, as the review's rename detection reads them
(`renamedItem` in `ui/src/canvas/review.ts`). The item keeps what the baseline held in every
other respect, so an outside change to it beyond the rename stays marked and comes in only
by Accept. This takes in the rename and nothing else, which is how this record reads ruling
1; it is not (b″), which would take in the outside version of those items.

Example (seed 53): outside renames `exit` → `r4` and `till` → `r3`, then the user labels
`r4`. The baseline's `till.out → exit.in` becomes `till.out → r4.in`, not the model's
`r3.out → r4.in`; it stays marked under the rename of `till`.

### Judge decision (owner-delegated), 2026-12-20: Accept of a rename adopts the same way

Review r641a (finding 5) found that Accept of a rename still adopted only the rename's
group, so it was refused where B's take-in of the same rename went through: with `exit`
renamed to `r4` and `till` to `r3`, accepting the rename of `exit` was refused because the
baseline's `till.out → exit.in` still named `exit`. The judge ruled option (a), posted on
#515: Accept of a rename adopts through `adoptRename`, the same helper as B's take-in. It
takes the group as shown and applies that one rename to every other baseline item that names
the old block, as the service's `rename_component` renamed them, an expression the service
left as written staying as written. Anything else an outside write changed in those items
stays marked and comes in only by its own Accept. Accept still writes nothing and adds no
undo step, the `missingBlocks` refusal still runs on the result, and the Accept of any item
that is not a rename is unchanged. This supersedes the third ruling of 2026-12-14 for a
rename's own Accept only; that record is not edited.

The ruling's example of a refusal that remains (a group naming a block whose addition is
still marked) cannot occur, since a group holds only items the rename explains. One that can
(review r641b): with a server renamed and then the pool it names, the server's group holds
the pool's new name, so its Accept is refused until the pool's rename is accepted. Review
r641b also changed how the rename is read: a block is read through the other renames found,
so a chain of renames is found as renames; an Accept of a rename renames the baselines the
undo and redo steps recorded; and an undo or redo that leaves the baseline naming a block it
lacks takes in the marked addition or rename that supplies it (chains seed 507, which failed
on main too).

## Consequences

- Every seed of `ui/src/canvas/reviewSequences.test.ts` that #515 listed passes; their
  `it.fails` rows are removed.
- Reject all's notice that the baseline names a missing block remains for a baseline that
  took in an accepted outside change naming a block no model has.
- Spec 3 "Canvas behaviour", External edits, says so, with a dated line.
- Review r641a: the take-in is one loop that compares the baseline adopted so far with the
  model shown on each pass, so a rename that shows only once another mark is taken in is
  taken in too (chains seeds 3210, 5764, 7269, 11026 and 18409, kept in the asserted
  seeds). An expression the model shown keeps as written stays as written, since the
  service leaves an expression it cannot parse as it is; a table test checks the result
  against every case of `tests/fixtures/rename_cases.json`. Its limit (review r641b): where
  the model shown has no counterpart, or the outside write changed its expression, the
  rename is applied by text, which for an expression that does not parse differs from the
  service's. Two session tests pin that behaviour; a port of the service's parse, in its
  own pull request after #641, replaces the rule and flips them.

- `accept` in `ui/src/canvas/session.ts` adopts through `adoptAll`, as the take-in does; the
  session tests "Accept of a rename brings its references along" check the ruling's cases and
  every case of `tests/fixtures/rename_cases.json` through Accept.

## Dependencies added

None.
