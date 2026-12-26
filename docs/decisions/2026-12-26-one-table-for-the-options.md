# The options of a run share one table, below the charts

## Status

Accepted, 2026-12-26 (M21a, #593). The order of the page is a finding of the adversarial council
(AUX-10); the rest is a reading of #593 (guide rule 5), which can be changed later.

## Context

Results listed every measure of every option in a table of its own, then the differences in more
tables, then the charts. At 1440 × 900 the first chart began 826 to 1,208 px down the page. One
wait could be read in minutes in a table and in hours in its chart, a rate was per hour however long
the run was, a difference of exactly 0 read "Told apart? Not yet", and a plan's goal was a number
with no meaning.

## Decision

1. **The order** is the answer, the findings, the main charts, then the numbers. "The answer
   first" (planned for M21c) had the comparison before the charts; the charts now come first.
2. **One table** holds a row for each measure, a column for each option and a column for the
   difference of each other option from one of them: the first, or with more than two options any
   that the user picks. The run holds every pair, so picking another only turns pairs round.
3. **A measure has one unit on the page**, in the findings too: the largest that any option's
   average reaches, or that of any setting a search tried for it, and in which none of them reads
   below 0.01. Beside a wait of 0.111 s, one of 1.26 h is 4,540 s. A wait's percentiles and its
   longest go with its average. A chart's axis has one unit for all its stations, and the value
   written at a row's end and in its table is in the measure's own, so that 14.6 s is not 0.00406 h
   beside a wait of 2 h.
4. **Rates** are per hour in a run of up to a day and per day in a longer one, in the findings too.
5. **What did not happen is folded**: an average wait, a queue length, or items that left a queue or
   were discarded of exactly 0, or an availability or scheduled share of exactly 100%, in every
   repeat run of every option. Any other 0 stays, since it is an answer: a station that nothing
   reached, no stockouts, nobody infected at the end.
6. **A difference of shares** is in points: 50% and 55% differ by "+5 points".
7. **A chart of one bar** is not drawn.
8. **The goal of a plan** is told in words from the model that ran ("the most 45 chairs + 80
   tables"), in the evidence of `optimization_result`, so that the assistant has it too. A goal of
   more than four parts, or with a nonlinear one, is "the objective in the model".

## Consequences

The findings' texts of runs longer than a day change from "30 per hour" to "720 per day". No file
and no `/v1` field changes; `goal` is new in the evidence. The report keeps a list for each option,
in the same units.

## Dependencies added

None.
