# The sets and tables of an indexed plan are edited in the Table view

## Status

Accepted, 2026-12-28. Records owner decision #546 (option A) and the reversible readings (guide
rule 5) made while building it in #118.

## Context

An indexed plan opened on the Model screen could only be read: a depot could not be renamed, a
customer added or a cost changed without the model file or an assistant. #546 asked how much of it
to edit there. Option A is the members of the sets, the cells of the tables, and the bounds and the
kind of an indexed decision. The terms, and the Diagram view, are #618.

## Decision

- **Option A of #546**, with `set_path` and `remove_path`, which already reach `/sets` and
  `/tables`. They now reach `/trade_off` too, whose goals may name a member's decision: without it
  such a plan refused every rename and removal. The model format stays as it is.
- **A new member's cells are left empty.** The check of #546 says that adding a member "adds that
  member's cells". They are drawn, as cells to fill in, and hold no number: a 0 would let the plan
  run with a cost of nothing, which nobody chose. This follows #600. So E177 joins the list of
  what is "to fill in", for a member that a table lacks and for a set with no members. A key that
  is no member, and a value of the wrong shape, stay errors. (An entry missing from a branch's
  weights stays an error too, as `2026-12-27-to-fill-in.md` says: its table is given with the
  block.)
- **A typed name becomes an identifier**, as "Try a change" makes one: "New York" is `new_york`.
  A name that another member has is refused, since the numbers of the two could not be told apart.
- **A rename reaches every use of a member**: the set, the tables over it or an alias of it, and
  the coefficients and expressions that name an expanded decision. A removal takes out the numbers
  and the coefficients, and leaves an expression, since taking a part out of a formula would change
  what it says.
- **A paste moves no number to another member.** Names pasted into a set rename by place. A block
  that holds a member's name in another place is refused, since every number would shift with it.
- **Sets and tables are added in the file.** An empty set or table does nothing without terms that
  use it, which are #618.
- **The last set of a table is across.** It is the innermost level of the file's `values`, so that
  a table reads as the file has it.

## Consequences

A table is filled by typing or by pasting from a spreadsheet; one that follows an imported data
file is not part of this. A large table is read a page at a time: 25 rows of 10 columns.

## Dependencies added

None.
