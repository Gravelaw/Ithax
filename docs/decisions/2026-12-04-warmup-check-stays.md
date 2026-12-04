# The warm-up check W210 stays for 0.x; MSER-5 is not added in M18

## Status

Accepted, 2026-12-04, M18 (#345). Reading (reversible), within owner decision E1 and the
guide's M18 row.

## Context

The guide's M18 row: "The warm-up check stays for 0.x (E1, M3-2): the comparison with MSER-5
on the templates is recorded with M17's note, and a replacement would need an owner decision."
M17's note `docs/research/spec-2-warmup-mser5.md` (#305) ran MSER-5 against W210 on the six
simulation templates, 27 series each, and proposed keeping W210 and showing MSER-5 beside it
as a suggested warm-up.

## Decision

- W210 is unchanged: its rule, threshold, wording and code stay as built.
- The comparison is the one in `docs/research/spec-2-warmup-mser5.md`, "Finding" and
  "Tested", from its trial script's `output.txt`; this record is where M18 records it, and
  the note's "Decision" points here. Its counts: W210 fired 0 times with the templates'
  warm-ups and 0 times with no warm-up; MSER-5 cut after the warm-up on 4 series as set and
  on 17 with none.
- MSER-5 is not added in M18, not even as a suggested number. The row asks only that the
  comparison be recorded; a suggested warm-up in the results is a new user-visible output,
  which the owner may ask for in a later milestone (the note's proposal stands for that).
- Replacing W210 by MSER-5, or letting MSER-5 warn, needs an owner decision.

## Consequences

No spec or code change. The note's "Decision" section gains a pointer to this record.

## Dependencies added

None.
