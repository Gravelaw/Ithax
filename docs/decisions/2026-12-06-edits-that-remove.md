# Three edits remove what the set edits set

## Status

Accepted, 2026-12-06, M21 (#262; M6-28, M9-24). Reading (reversible). The owner may
overrule it.

## Context

The model edits could set a component setting (`set_setting`) or an experiment field
(`set_experiment`) but not remove one, so the interface cleared an optional setting or
field by writing the whole model, and an assistant over MCP could not clear one at all.

## Decision

- `remove_setting {id, path}` removes the value at `path` in a component's `params`, the
  same pointer `set_setting` takes; it must exist (E180 otherwise), and an array item
  closes the gap.
- `remove_experiment_field {id, field}` removes one of the fields `set_experiment` sets;
  the experiment must hold it.
- `remove_parameter_field {id, field}` removes a parameter's `min` or `max`; `value` and
  `type` are what a parameter is, and are not removed.
- A required setting may be removed: the batch passes the schema pass and validation
  afterwards reports the missing setting, as for any value it refuses. A required
  experiment field fails the schema pass (E180), as the schema requires it.
- The Canvas (settings and parameters) and the Experiment screen clear with these edits,
  so the write is one edit and one undo step. No screen writes a whole model: only the
  session's undo, redo, Reject and Reject all restore one, and
  `ui/src/canvas/wholeModel.test.ts` fails when another file sends or builds one.

## Consequences

- The MCP `edit_model` tool lists the three kinds; its description stays within the trial
  assistant's 4,096 characters.
- `tests/compat/` is unchanged: the kinds are added, none is changed.

## Dependencies added

None.
