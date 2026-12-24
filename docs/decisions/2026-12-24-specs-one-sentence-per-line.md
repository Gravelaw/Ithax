# Specs 1 to 4 keep one sentence per line, and two checks find a statement left beside its replacement

## Status

Accepted, 2026-12-24, M23h. Reading (reversible), for #578.

## Context

Specs 1 to 4 hold one paragraph per line, so a diff does not show what a sentence replaced, and
two pull requests that touch one paragraph conflict (plan review of 2026-12-17, F6). #578 asks for
a reflow of each with no wording change, and for two checks. It leaves open whether the script
stays, and what "a target", "is refused" and "has a decision record" mean to a check.

## Decision

- **The script stays**, `scripts/reflow_specs.py`: the test that a spec keeps the form uses it, and
  so does every test that reads a paragraph as a whole. It uses the standard library only. Each
  spec is wholly in one form or the other, so the check holds before and after each reflow.
- **Where a sentence ends.** Not inside a code span, a link, parentheses or quotation marks. A
  table row and a code block are left alone. A wrong guess changes no word and no rendered text.
- **Built and refused.** The check reads a whole paragraph, since the two statements are two
  sentences. A name in a code span is contradicted when the paragraph says that it is built at, or
  runs from, a milestone and that it is refused. A refusal under a condition ("when no host is
  set") is none; "until it is built" is no such condition. The paragraph F6 quotes from spec 1
  fails it. "Built in Phase 4" is a plan, not a milestone reached.
- **Decided.** An issue has a decision record when the "Status" section of a file in
  `docs/decisions/` names it. A mention elsewhere in a record decides nothing.
- **Specs 6 and 7 are left out of the second check.** There "Proposed" is a section's state, which
  stays until its Phase 3 milestone starts though its owner decision is made (guide "Known gaps").
- **The change log is not read** by either check: it says what was true at its date.

## Consequences

- `tests/test_docs.py` holds the three checks. Spec 1 no longer calls the limit of #702 proposed.
- Spec 3's change log gained a missing blank line: the heading of version 0.4 was shown as part of
  the list item above it.
- The four reflows follow, one pull request each. Notes in `docs/research/` that cite a spec's line
  number cite the spec as it was at the note's date, and are not changed.

## Dependencies added

None.
