# How a plan takes formulas, parameters, scenarios and planning words

## Status

Accepted (a reading, #852, M26a); the owner may change it.
The guide's row M26a asks for each of these and leaves their form open.

## Context

A plan's numbers are plain: no coefficient, limit, bound or table cell can name a parameter, and a plan has no scenarios (#835).
An `expression` holds single variables only, so one over sets must be written out name by name, and under a `for` it is the same in every limit (#853).
Months, routes that do not exist, and limits that depend on a yes or no are written with tables of 0 and 1 and large numbers chosen by hand (#1158).

## Decision

Every change is an addition to format 0.23, which no pre-release has yet (spec 1 "Versioning").
An existing file gives the same numbers.

- **A number of a plan** is a plain number, `{"$table": "<id>"}`, `{"$param": "<id>"}`, or `{"product": [...]}` of these, so that "today's demand times a growth of 1.1" keeps the table as it is.
  It is taken in `linear`, in a term's `coefficient`, in `rhs`, `lower` and `upper`, and, but for a table, in a table's cells.
  A number names a parameter of type `number` or `integer`, and one of type `quantity` is refused where it is named, since a plan has no units of its own to convert.
  A `quantity` parameter that nothing names loads as today.
- **Scenarios** are a top-level list `scenarios` of `{id, set}`, as an experiment's are, and not an `experiments` list, whose length, warm-up and repeats a plan lacks.
  A run solves the model as written and then each scenario, and its summary keeps today's keys for the first, so every reader of a summary goes on working.
- **An expression over sets** gains `{"variable": "<id>", "index": [...]}`, `{"$table": "<id>"}`, `{"$param": "<id>"}` and `{"sum_over": {"sets": [...], "of": <expression>}}`.
  It is written out to today's tree before an engine sees it.
- **A typed formula** is read by the interface, which holds the model and can mark the character at fault, and is saved as the tree.
  The file has one form, and an assistant writes the tree as today.
- **Planning words** are written out into plain limits before an engine sees them.
  - A filter is a set of pairs, in `sets`: `{"over": ["depots", "customers"], "members": [["north", "city"], ...]}`.
    A term, a `sum_over` and a constraint name it in `where`, and take only the combinations it has.
  - A lag is an entry of a term's or an expression variable's `index`: `{"set": "months", "lag": 1}` reads the month before, in the order of the members, and -1 the month after.
    Beside `index`, `outside` is the number read before the first member or after the last, 0 when it is left out.
  - A soft limit has `soft`, `{"penalty": <number>}`, for each unit missed; its result says by how much it was missed.
  - A limit that depends on a yes/no decision has `when`, `{"variable": "<id>", "is": 0 or 1}`.
  - A decision that is 0 or within its bounds has `or_zero`, true.
  The large number of such a limit is worked out from the bounds of its decisions, and a decision without the bound it needs is an error, never a guess.
- **A plan in a chain** (#1159) has no `experiment`; with scenarios, it passes on the answer of the model as written.
  A link's `from` names `"metric": "objective"`, or a decision in a key of its own, `"variable": "<name>"`, since a decision may be called `objective`.
  A decision of whole numbers may feed an `integer` parameter; no other number may, as today.
- **A starting plan** (#1161) is a field of the run's request, `start_from`, a run's id, and not of the model file: the model is the same whatever it starts from.
  The run's results name it.
- **Units** (#939) are text on a variable and a table, compared and never converted.
- **Pyomo leaves** (#1156).
  #936, the best schedule over time, was weighed: its steps are limits that read the step before, which the lag writes, so it does not need Pyomo.DAE.

## Consequences

A summary with scenarios is larger than one without, by one plan for each.
Work that needs a parameter with a unit in a plan waits for a need.

## Dependencies added

None; Pyomo is removed in #1156.

Added on 2027-01-02 (#1158): a `when` may also name one member's decision, as `open[north]`; `outside` is any number of a plan, a table's included; a soft limit that is missed is told as fully used, with no room left; and a `when` on a limit with a formula is refused, since the most that a formula can be is not worked out.

Added on 2027-01-02 (#1159): a plan with a trade-off passes on its best plan for the main goal; a routing model, which is solved once too, is a member by the same rule and passes its `objective`; and the chain's record keeps what each model was given, so that Results can say it.

Added on 2027-01-02 (#1160): a trade-off on SCIP is solved to a tolerance of 1e-9, every point with a goal of weight 0 twice, and two points closer than 1e-3 of a goal's spread are one; the goals are added on the Plan screen, which showed none before.
