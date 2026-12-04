# The meaning pass is a package with one module per group of rules

## Status

Accepted, 2026-12-04, M17. Reading (reversible), for #245 (retrospective P16 item 1).

## Context

P16 asks to split `model/validation.py` (2,756 lines at the split) "by the rule groups its own
docstring lists, one module per group under `model/validation/`", keeping the public names
where callers import them, before new validation rules are added. The docstring lists 13
groups plus the warnings; one module per group would give modules of 30 lines next to
modules of 700.

## Decision

`ithax.model.validation` becomes a package of eight modules, by the file's own section
headers:

- `engines.py`: E102;
- `structure.py`: identifiers, settings that name components, connections (part A);
- `values.py`: parameters, references, the smallest values, distributions, data (part B);
- `experiments.py`: experiments, searches and metric names;
- `warnings.py`: W200 to W204, with the flow rates and distribution means they use;
- `program.py`: the `optimization` checks, E175, crossed bounds and E179;
- `_common.py`: whatever more than one of them uses (identifier patterns, the cases a
  parameter's values give, the values of settings, the wording helpers);
- `__init__.py`: the docstring, `meaning_pass`, `value_issues` and every public name, so no
  caller changes.

The group modules import only from `_common`, so no import cycle can form. The move is
mechanical: a script assigned each top-level statement by its section header and moved
anything used across modules to `_common`; every statement's text is unchanged, which a
second script checked (112 statements, each found verbatim in exactly one module).

## Consequences

- `tests/test_function_length.py` names the functions it allows by their new modules.
- `model/loading.py` is split next, in its own change (P16: reading, building, entry points).

## Dependencies added

None.
