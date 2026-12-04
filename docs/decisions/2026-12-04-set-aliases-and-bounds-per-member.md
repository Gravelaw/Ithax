# Set aliases, a term's index and table bounds, in format 0.4

## Status

Accepted, 2026-12-04, M20 (#258). A reading (guide rule 5); reversible. The minor number,
0.4, is sequenced at merge with M19's format change (owner instruction of 2026-12-04 on
parallel milestones): whichever merges second takes the next free minor.

## Context

The guide's M20 row: "Sets take aliases, and bounds and tables per member (M10-30, M10-31)".
AKS-123's readings 2 and 3 (`docs/DECISIONS.md`, M10) left two limits: sets bind by name, so
a variable cannot be over one set twice ("a flow between members of one set waits for
aliases"), and a variable's bounds are one number for every member, while tables hold
complete plain numbers.

An alias alone does not write a network: with sets bound by name, a constraint for `nodes`
binds the `nodes` place of `flow[nodes,to]`, so it can sum the flow out of a node but never
the flow into it, `flow[j,i]`. Modelling languages solve this by naming, at each use, which
index fills which place (GAMS's aliases and index lists; AMPL's dummy indices).

## Decision

- **An alias** is a set written `{"alias": "<set id>"}`: the named set's members under its own
  id. It names a set that lists its members; an alias of an alias, or of no set, is E176.
- **A term's `index`**: optional, one set id per place of the variable's `over`, each that
  place's set or an alias of the same set. It reads `flow[j,i]` as
  `{"variable": "flow", "index": ["to", "nodes"]}`. A wrong count, a repeat or a set of other
  members is E178; a set not in `sets` is E176. Binding by name is unchanged: a set the
  constraint's `for` names takes its member, the others are summed.
- **Bounds per member**: a variable's `lower` and `upper` may be `{"$table": ...}` over sets of
  its `over` (E178 otherwise, E176 for no such table). A member whose bounds cross is E123 at
  `lower`, naming the first such member.
- **"Tables per member"** is read as these table bounds. Tables keep plain, complete numbers:
  a default for missing members, or tables of other values ("tables of more than numbers" in
  the Phase 1 review's M10-31 line), would be a separate change, not made here.
- The reader becomes 0.4; a file of 0.0 to 0.3 that uses any of the three is E100 at it.
  No new validation code is needed. The tests that pinned "0.3" as the reader's version now
  follow `FORMAT_VERSION`, except one pin per test file, so the next minor changes one line
  each.
- Benchmark: the shortest path of CLRS 3rd edition, Figure 24.6 (s to x, length 9), as a flow
  over `nodes` and its alias `to`, with each arc's capacity a table bound.

## Consequences

- Spec 1 1.8 ("Top-level keys", "Indexed optimization", "Versioning", E176 and E178) and spec
  2 1.4 ("Indexed problems", "Benchmarks", "Benchmark definitions").
- `ithax.model`: `IndexedProgram.aliases`, `Term.index`, table bounds in `IndexedVariable`;
  `indexed.bound_of`; the loader's `set_members`, `variable`, `term_index` and `bound`.
- The interface's Table and Diagram views do not edit indexed models (M21, D14); they are
  not changed.

## Dependencies added

None.
