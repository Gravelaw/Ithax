# A spec's change notes are files until a milestone closes

## Status

Accepted, 2026-12-26, M35 (#902), from the expert council's second round, whose findings the owner asked to
have built. The names and the script are a reading (reversible). It changes one point of
`2026-12-17-replan-process-rules.md`: where the unreleased lines stand.

## Context

105 of the 215 conflicted merges since 4 December conflicted only in a spec's version line, its change list or
`docs/TREE.md` (`docs/research/council-2026-12-25/coverage/lanes.md`, LAN-1). Every pull request wrote its line
at the same place, the head of "Unreleased".

## Decision

- **A note is a file**, `docs/specs/changes/<spec>/<issue>.md`, or `<issue>-<slug>.md` when an issue has several
  pull requests. `<spec>` is the spec's file name without `.md`; a domain's spec (`docs/specs/domains/`) goes by
  its own name.
- **The closing pull request folds them in** with `python scripts/spec_changes.py "M35 closed (#901)"`: it raises
  the version of each spec that has notes, writes them under that version at the head of the list, and removes the
  files. Notes of a milestone still in progress are folded in with them, as the unreleased lines were.
- **`docs/TREE.md` and `docs/STATUS.md` change only in a closing pull request.** The exception, for `docs/STATUS.md`,
  is one line that says a milestone started or records an owner's decision about the plan: without it the page would
  name the wrong work in progress for days.

## Consequences

- `tests/test_docs.py` fails when a spec has an "Unreleased" list again, and when a note's name or form is wrong.
- The lines that stood under "Unreleased" moved to files, unchanged.
- `CHANGELOG.md` keeps its own "Unreleased" part, which its format asks for.

## Dependencies added

None.
