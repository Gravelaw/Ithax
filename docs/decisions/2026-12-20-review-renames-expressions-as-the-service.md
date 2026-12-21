# The review renames inside an expression as the service does

## Status

Accepted, 2026-12-20, M21 (#642). Reading (reversible), on the orchestrating session's split of
review r641b's finding 2 from #641.

## Context

When the canvas review takes a rename into its baseline (decision B, #515) or accepts one
(judge's decision (owner-delegated), 2026-12-20), it renames every other baseline item that
names the old block, as the service's `rename_component` renamed them. Inside a system
dynamics expression the service renames by parsing (`ithax.model.sd_expressions.renamed`): a
text that does not parse is left as written. #641 kept such an expression as written only
where the model shown kept it so; where the model shown had no counterpart, or the outside
write had changed its expression, the rename was applied by text, and Reject or Reject all
could write a text the service never wrote (review r641b). The interface had no expression
parser.

## Decision

The interface gets a port of the service's tokenizer and recursive descent,
`ui/src/canvas/sdExpression.ts`. It mirrors the service's grammar rule for rule (tokens and
Python's whitespace, operator precedence, unary minus, the right-binding power, the six
functions and their arity, `if_then_else`'s comparison, `time`, parameters, the nesting limit
of 32, a number too large), but builds no tree: it keeps whether the text parses and where
each component name starts, which is all `renamed` needs. `renamedItem` renames an expression
through it, so the model-shown rule (`keptExpressions`) and its stated limit are removed.
The rename's group reads an expression the same way (review r643a): an expression is
explained by the rename only when it is exactly what the service's rename writes, so one
the rename would rewrite but the model shows unrenamed is the outside write's own change,
not the rename's.

The guard against drift is the shared fixture `tests/fixtures/sd_rename_cases.json`,
written by `scripts/sd_rename_cases.py` from `sd_expressions.renamed`: 47 named cases and a
generated batch of every sequence of up to three tokens from a 14-token alphabet (2,954
texts), 3,001 in all. `tests/model/test_sd_rename_cases.py` checks
every case against the service, and that the file is exactly what the script writes now;
`ui/src/canvas/sdExpression.test.ts` checks every case against the port. So a change on
either side fails until the file is written again and the other side agrees. Every grammar rule listed above has at
least one case, among them at least one that parses and one that does not where the rule can
fail (a trailing comma, a missing argument, an unknown character, a leading zero, a decimal
point with no digits, `1e999`, a no-break space, a byte order mark), and the nesting limit
at 32 and 33 levels for each kind that counts toward it: brackets, unary minus, powers and
calls (review r643a).

## Consequences

- Spec 3 "Canvas behaviour", External edits, says an expression is read by the service's
  own parse, with a line under "Unreleased".
- #641's four pinned session tests (an outside removal of the item and an outside edit to
  "a + +", each through B's take-in and through Accept) now give the service's result,
  "a +".
- A new rule of the service's expression grammar needs a case in the fixture; its Python
  check fails otherwise only if the rule changes an existing case's result, so the
  grammar's module docstring and this record name the port.

## Dependencies added

None.
