# A value typed while another is saved waits its turn

## Status

Accepted, 2026-12-25, M23i. Reading (reversible), #795. Narrows the one-write rule of AKS-136
(`docs/DECISIONS.md`; spec 3 "Canvas behaviour", Save) for the fields named below; the rule holds
everywhere else.

## Context

A tester typed on in a plan and lost values: a Gap limit typed while the Time limit was being saved
was emptied, with a notice that named no field; and after a rename the row was drawn anew, so the
focus fell out of it and the next value went into the Name field.
The rule since the review of PR #45 is that nothing is queued, because actions computed against a
model that queued writes would still change gave seven findings in three rounds.
On a plan of 100 warehouses by 1,000 customers a save takes long enough to type the next value.

Options: (a) keep refusing, and name the field and the value; (b) queue every action; (c) queue
only what is typed or chosen in a field of a table; (d) one write that gathers all typed values.

## Decision

Option (c), in `CanvasSession.commit` and `ui/src/canvas/waiting.ts`.

- Only a text or a choice in a plan's Table view or the Parameters panel waits, and a new
  parameter's form. Buttons, the drawing, a block's settings and the other screens do not.
- What waits is not an edit but how to make one: it is built when its turn comes, from the model as
  it then is, so the findings of PR #45 cannot return. There is still one write at a time, each
  its own undo step.
- It names its row by its place, and follows it through each write the canvas makes (`followRows`):
  an entry is known by its id, and in a list as long as before a new id at the same place is a rename.
  The rows' keys on the screen use the same function, so the focus and what is typed stay with a row.
- After another client's change nothing that waited is made: it was typed for the model shown
  before. Each value is told with its field and the reason, as is one the service refuses and one
  whose row was removed, until it is dismissed or the field is saved.

(a) still makes the user type the value again; (b) brings back actions such as Remove and Undo that
mean something else once the model has changed; (d) makes one refusal lose several values and one
undo step take back several.

## Consequences

Spec 3 "Canvas behaviour", Save, and `docs/design/canvas-interactions.md` "Saving" say so.
`ui/src/canvas/waiting.test.tsx` and `ui/e2e/plan-typing.spec.ts` hold it.
A field elsewhere that should wait takes `keeps` on its `CommitInput` and gives the session a
`Commit`; a block's settings and the Experiment screen still refuse as before.

Added the same day, after a review of pull request 862: `followRows` guessed from the ids, so a limit
that Reject all put at the place of another took the value typed for it, and two rows of one name
were confused.
Each row now has a key from when it is first shown (`ui/src/canvas/rows.ts`), which the session
carries through its own edits by what they did, and through their undo and redo; a whole model is
followed by ids that one row has.
A value names its row by that key, and the screen draws the row by it.
A field that is taken off the screen while it is typed in counts as left: its value is saved, or
told with the true reason when its row was removed or another client changed the model.
A notice is likewise kept and cleared by the row's key and the field, not by the field's words, which
two rows of one name share.
In the place of a row that has gone, only the same value answers it: another may be meant for the other
row of that name, and a notice that stays can be dismissed, but a lost value nobody tells of cannot be seen.

## Dependencies added

None.

## Added 2026-12-28, for issue 872

A block's settings, its id, label, place and size, and the fields of
the Experiment screen wait too, by the same `Commit`, and `CommitInput` now needs `keeps`.
A block is found by its row's key, and so now is each row of a list inside a block or an experiment (a
schedule's shifts, a population's states, scenarios, objectives): a removal there writes the whole
list, so after each write its rows are followed by name, or by all that they hold (`matched` in
`rows.ts`). The screen draws the rows by those keys, so a value still being typed when a row before it
goes stays with its own. Of rows that hold the same, which one was removed cannot be told, so what was typed in any of
them is told, not saved; an undo puts it back as the last of them.
A unit picked waits, since it is part of a number just typed; the other choices
of a block or an experiment are still refused while a write is answered: many change which
fields there are, so what was typed next would be meant for fields not yet drawn.
