# A stock below zero is a finding, not a limit

## Status

Reading (reversible), 2026-12-25, M23a, #818.

## Context

A warehouse of 100 with sales of 15 a day ended at -350 with no message (expert council, SYS-5).
The issue asks for a finding that names the stock and the time, silent for a stock marked as
allowed to be negative. It leaves open the mark's name and which step counts. The council also
proposes a setting that stops the outflows at zero and reports the demand not met.

## Decision

- **The mark is `can_be_negative` on the stock,** false when absent, in format 0.22. Most stocks are
  things that cannot be negative, so the mark is for the exception (a debt, a temperature, a
  difference).
- **The first step below zero counts,** not the first record, since a stock can dip between two
  records. The time given is that step's, so it is at most one step late.
- **Less than 1e-9 of the stock's largest size until then is rounding** and is not below zero.
- **The run's numbers do not change.** A setting that limits the outflows would change them, and
  is left for an issue of its own.
- **It is a finding and not a warning of the run** (a W code): one message, in the place where
  the results are read. The time stands in `summary.json`, because findings compute nothing.

## Consequences

`summary.json` has `below_zero` for a scenario only when a stock fell below zero, so the summaries
of other runs are as before. Models saved before 0.22 get the finding too.

## Dependencies added

None.
