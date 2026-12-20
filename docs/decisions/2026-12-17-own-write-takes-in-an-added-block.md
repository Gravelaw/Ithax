# The user's own write takes in an added block it builds on

## Status

Accepted, 2026-12-17, M21 (#512). A reversible reading; the owner or the judge may reverse it.

## Context

In the review of outside changes (spec 3 "Canvas behaviour", External edits), only Accept
takes a marked item into the baseline, with one exception: the judge's decision B on pull
request 505 (2026-12-14) takes a marked rename in when the user's own write builds on the
renamed block. The user's own write is always taken in.

An outside write adds the block `n2`; the user then connects `exit.out` to `n2.in`. The
connection is the user's own, so it goes into the baseline, but `n2` is still marked and
not in the baseline. The baseline then names a block it lacks, and Reject all writes a model
with a connection to nothing. This is seed 14 of the blocks run in
`ui/src/canvas/reviewSequences.test.ts`, the one case left of #512.

#512 asks that the dependent items go with the item, or that the action be refused with a
reason. Refusing the user's own connect would refuse an ordinary edit because of a review
the user may not be looking at.

## Decision

A marked addition of a block that the user's own write builds on (it connects to the block,
names it in a setting, or changes it) is taken into the baseline before the write, as
decision B does for a rename, and a notice says so: "Your change builds on the added block
n2, so its addition was accepted. To take it back, remove the block." Nothing else the
outside write changed is taken in, so the judge's ruling 1 on #515 (B takes in no more than
the rename) holds for additions too.

Added after reviews r640a and r640b (2026-12-20): taking in one marked item can leave the
baseline naming a block it lacks: a server added from outside names an added pool, or a
pool's new name under a marked rename, in its `pool` setting. The take-in is therefore one
fixpoint over renames and additions together, closed by the general check: while the
baseline, with the marks taken in and the write absorbed, names a block that it did not
already lack and that a marked rename (its new name) or a marked addition supplies, that
mark is taken in too, renames before additions. An added block that the user's own write
removes is not taken in, since the removal ends its mark, and no take-in notice names it.

## Consequences

- Spec 3 "Canvas behaviour", External edits, names this second exception, with a dated line.
- Seed 14 of the blocks run passes, and its `it.fails` row is removed.
- The session tests check the take-in and the notice's words.
- A fourth run of the review sequences adds blocks that name each other (reviews r640a and r640b);
  each known seed's row asserts #515's shape, every missing name one an outside rename took
  away, not only that the seed fails (review r640c).
- A disconnect from an added block takes nothing in: the write builds on an added block only
  where it leaves an item naming it (review r640c).

## Dependencies added

None.
