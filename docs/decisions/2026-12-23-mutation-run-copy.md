# What the weekly mutation run's copy holds, and the check that it is enough

## Status

Accepted, 2026-12-23, M23h. Reading (reversible), for #675.

## Context

mutmut runs the selected tests in `mutants/`, a copy of some folders, with each function of the
model wrapped. The run stops when one test fails there before any change is made. Three did,
found by running mutmut 3.8.1 on `250f98a`:

- `tests/model/test_sd_rename_cases.py` imports from `scripts/`, which was not copied.
- `test_rename_cases.py::test_the_cases_show_every_form_a_component_is_named_in` read the source
  of `references` from `references.__code__.co_filename`. mutmut's wrapper is what has that name
  in the copy, so it read mutmut's own `mutation/trampoline.py`, which builds no `Reference`: the
  empty set of run 50613089622.
- `test_sd_expressions.py::test_the_parser_stays_within_its_stack_budget` counts the parser's
  stack frames, and mutmut's wrappers add their own.

## Decision

- `scripts/` is in `also_copy`.
- The second test reads the file of the module, leaving out the changed copies mutmut keeps in it.
- The third is skipped under mutmut, and only there (`MUTANT_UNDER_TEST` is set).
- `tests/mutation_tree.py` runs in every pull request. It records what each selected test opens
  or imports in its own process, and fails the test when the copy would not hold the file. Imports
  are read from the `import` statements of the test's module, and of the modules under `tests/`
  it imports, since a module that is already loaded opens no file (the review of #681).

## Consequences

- Not seen: a file only a child process opens, one only asked about (`Path.exists`), and a module
  imported by a computed name or by a `conftest.py` when another test had imported it before.
- A selected test that depends on a function not being wrapped still shows only in the weekly
  run. Running mutmut's first pass in the gate would find it, and takes some two and a half
  minutes on a loaded machine; that is left until it happens again.

## Dependencies added

None.
