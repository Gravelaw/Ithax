# The service tells what a write renamed

## Status

Accepted, 2026-12-28, M21b (#506, #507, #508). Option (c) of #498, which its decision deferred.

## Context

The review of an outside change found a rename only by comparing the two models: a removed block that,
renamed, is exactly one added block. A block renamed and edited by one write stayed a removal and an
addition. A parameter's rename was never found, and no edit renamed a parameter, though #508 speaks
of one.

## Decision

- The `model` event of a batch of edits has `renames`, one `{kind, from, to}` for each
  `rename_component` and `rename_parameter`, in their order. The field is absent where nothing was
  renamed, so every other event is as it was.
- `rename_parameter` is a new edit kind. It uses the service's one walk of references, and keeps the
  parameter's place among the others.
- The interface composes the renames of the writes since the baseline. It goes by them only where
  every write in between was announced; else, and for a `PUT` or an edit of the file, it compares
  the models as before.
- Where a rename was told, whatever else its write changed in the block or parameter is shown with it.
  Reject sends edits that set it back, then the rename back: one batch, one undo step. The interface
  still writes no reference that it found itself. Where no edit sets a difference back (a block's
  type), Reject writes the restored model, as for any other change.
- A Reject that would leave the model naming a missing parameter is refused, as for a missing block;
  so is a Reject of a rename that also sets such a change back.
- An own change that uses a renamed parameter takes the rename into the baseline, as decision B does
  for a block; what else changed in the renamed block or parameter stays marked. No field of the
  interface renames a parameter, so the notice names Undo as the way back.

## Consequences

An assistant can rename a parameter in one edit. Two renames that swap names are shown as two
changed blocks, as before: neither name is gone.

## Dependencies added

None.
