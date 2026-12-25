# A column that looks like an id is known at import

## Status

Reading (reversible), 2026-12-25, M23i, #694.

## Context

#694 asks that a column of distinct, evenly rising whole numbers is not fitted by default and
that fitting one says it looks like an id. The interface holds only the first ten rows of a
file, and only for a file imported in that window.

## Decision

- The import records `evenly_rising` for each column in the column index, and `/v1` lists it: a
  new optional field, `null` for a file imported before it was recorded. Such a file is fitted
  as before until it is imported again.
- Three values or more are needed, since any two numbers are evenly apart.
- An id with gaps, as in a filtered export, is not called an id: a rising whole number can also
  be a reading, and a wrong warning costs trust.
- A chosen id can still be fitted. The screen warns and does not refuse.

## Consequences

- The Data screen passes over such a column and warns when it is chosen.
- The unit offered in "Use for" also fits the column again. A change of unit drops the fit, and
  the user would otherwise have to press Fit again to see what the unit opened.

## Dependencies added

None.
