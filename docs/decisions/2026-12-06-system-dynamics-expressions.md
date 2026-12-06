# How system dynamics expressions are checked

## Status

Accepted, 2026-12-06, M23 (#438, under #285). Readings (reversible, guide rule 5) of spec 5
"System dynamics", Expressions, which say what an expression may hold and which codes apply
(E403, E404, E405) but not every case.

## Context

A `stock`'s `initial`, a `flow`'s `rate` and an `auxiliary`'s `equation` are strings that
Ithax parses itself (`ithax.model.sd_expressions`). Spec 5 leaves open how some errors are
reported.

## Decision

1. **A syntax error is E404 at the setting**, when the model loads, naming the character
   where parsing stopped (counted from 1) and what was found there. Like any load error,
   it stops the checks across the model until it is fixed.
2. **A call to a name that is not a function** (`sqrt(x)`) is E404, not E403. E403 is kept
   for an operand naming something that is not a stock, flow or auxiliary. A misspelled
   function cannot be told from a misplaced id followed by a parenthesis.
3. **Nesting deeper than 64 levels** (parentheses, calls, unary minus, powers) is E404, as
   JSON nesting deeper than 64 is E100 (#290). The parser never raises, whatever the text
   (a property test).
4. **Parameters in expressions are plain numbers.** A `$parameter` whose `type` is
   `quantity` is E152; an expression's numbers are plain, a rate per the model's
   `time_unit`. A parameter that is not in `parameters` is E150.
5. **A flow's end.** `from` and `to` name a stock (E124 for an unknown id or a component
   of another type, as for any setting that names a component) or are `null`, outside the
   model. A null end is left out of the loaded component's settings.
6. **Loops.** E405 is reported at the first component of the loop found in each graph,
   naming the whole loop; one loop per graph, since breaking it may break others. The
   graph before the first step holds only what stocks' `initial` expressions need,
   directly or not. A loop among auxiliaries that no `initial` names is only an in-step
   loop.
7. **Reserved words.** `time` and the six function names are E112 as component ids in
   this domain.

## Consequences

- Spec 5 version 0.4 and spec 1 version 1.30 record these.
- The adapter (#440) parses each expression again and renders it as XMILE, so the file it
  writes holds exactly the tree that was checked.

## Dependencies added

None.
