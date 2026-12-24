# A program with an indexed name of more than 200 characters is not expanded

## Status

Accepted, 2026-12-24, M23h. Reading (reversible), for #727.

## Context

`expand` writes an indexed variable's or constraint's id, and the members of its sets, once for
each combination of members. An identifier has at most 64 characters (E111), but E111 comes from
the meaning pass, after the expansion: 115 KB with an id of 80,000 characters over 4,000 members
took 322 MB.

## Decision

- A program is left as declared when an indexed variable's or constraint's id, or a member of a
  set, has more than 200 characters (`MAX_NAME_SHOWN`, where a message cuts a name). E111 still
  names it.
- The limit is not 64. An id of 65 to 200 characters is expanded as before, so its file gets every
  issue it had, and a name of 200 characters cannot make the model large.
- A long id of a variable or constraint without sets is written once, so its program is expanded.
- Short stand-ins for the long names were not taken: `linear` names expanded variables, so each
  check of the expanded program would have to know of them.

## Consequences

- For such a file, the checks that need the expanded program say nothing until the name is
  shortened: E175 for a name in `linear` or an expression, E521 for the sums of a trade-off, E123
  and E197 for the sum of a term's coefficients, and E523 for what the engine does not solve.
- Every other file loads as before, with the same issues.

## Dependencies added

None.
