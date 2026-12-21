# Undo restores the baseline's items, not its list order

## Status

Accepted, 2026-12-20, M21 stabilisation. Reading (reversible).

## Context

The review of PR 640 (r640a) found that an exact action-then-undo check fails on some seeds
after the Reject of an outside change to a connection is undone. The baseline's connections
come back with the same items in a different order. A seeded sequence reproduces it:

1. An outside write moves `arrivals.out → till.in` to the end of `connections` and changes
   it.
2. The Reject of that change writes the model shown with the item as the baseline holds it,
   in its place in the model's list (spec 3 "External edits": "Reject of any other item
   writes the model shown with that item as in the baseline"). So the connection stays
   after `till.out`.
3. Nothing is marked after the Reject, so the baseline is the model shown, in the model's
   order.
4. The undo restores the baseline item by item (#511). The items are restored, but not the
   order before the outside write.

The question was whether list order matters: a later Reject all writes the baseline, so the
file's connection order would follow the outside write's.

## Decision

List order is not part of the review, and undo restores items, not their order. Spec 3
already says the marks compare items by stable id and that "key order and list order are
not changes". The process engine connects each output port once, keyed by the connection's
`from` end (`ithax.engines.process.replication`), so connection order changes no result. A
Reject all after such an undo writes the same items, in the order the outside write left
them.

## Consequences

- The undo property test in `ui/src/canvas/session.test.ts` draws outside connections and
  disconnections and the user's own connect and disconnect writes, runs 200 seeds, and
  compares the model and the marks exactly and the baseline with its lists in id order
  (review r645a). Compared exactly, the baseline fails at seed 43, turn 7, as this reading
  expects.
- No code change. Spec 3 "Canvas behaviour", External edits, states the reading in one
  sentence, with a line under "Unreleased" (review r645a). If the owner wants undo to
  restore list order too, the replay in `replayedBaseline` would have to record each list's
  order, and this record would be superseded.

## Dependencies added

None.
