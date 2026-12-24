# The issues of one model hold at most 1,048,576 characters together

## Status

Accepted, 2026-12-24, M23h. Reading (reversible), for #702. Supersedes the 65,536 characters of
`2026-12-23-repeated-json-keys.md`; the rest of that record stands.

## Context

Each issue's `path`, `component` and message repeat the names above its place, so many issues
under one long name cost the square of the file: 109 KB with 1,000 unknown keys under one
parameter gave 196 MB, from `PUT` and `validate`. Memory was spent before any answer was made,
also on descriptions the checks prepare for values that have no issue. #688 bounded only the keys
written twice.

## Decision

- **One limit, where issues are made.** Loading, the schema pass, the meaning pass and `validate`
  with the adapter's checks each run inside `ithax.model.issues.issue_limit`; the outermost one
  counts. An issue that does not fit keeps only its code. Trimming the answer at the end was not
  taken: the memory is spent by then.
- **1,048,576 characters**, some 3,000 issues of the usual length, and no limit on their number: a
  number would cut a large model's list, whose size is in proportion to the file.
- **Which are kept.** The first, up to the first that does not fit: a shorter one after it is not
  listed, so nothing is missing without a word. The schema pass sorts its problems by place before
  it makes issues of them.
- **The last issue** counts the rest, at the whole file. Its code is E100 when an E100 or E101 was
  left out, since `PUT` refuses by those codes; else E199 when an error was, so the severity of the
  list and `model: null` still say that the file has errors; else W205. One code for all three
  was not taken: E100 would refuse to save a model whose errors are only in its meaning.
- **Names in messages** are cut after 200 characters; an identifier has at most 64. A `path` is
  never cut, since it would name a place the file does not have, nor a `component`.
- **What clients see.** `/v1` responses keep their fields: the last issue is an issue like any
  other. MCP passes it on, and marks the result an error by its severity as before. The interface
  lists it with the others. Only its counts change (below).
- A key written twice follows the same rule. `strict_json` still finds the place of the first 100
  only, and the others are counted in the last issue.

- **Who reads the issues** (review of PR #723). Past the limit one code stands for several, so
  nothing decides by the codes, paths or number of what is listed:
  - a run's summary took the E162 issues out of the meaning pass by their code, so a valid model
    with some 3,300 `data` references had no summary (404). `meaning_pass(model, None)` now
    leaves that check out;
  - the finding `unstable` reads the W201 issues of `summary.json`. When W205 says that some were
    left out, it takes them from the same check of the model that ran;
  - a refused run says how many errors the model has, those left out included, and that not all
    are listed;
  - the range checks that skip a value which already has an issue compare the place the issue was
    made for, kept when it is left out; by its `path` they counted such a value twice;
  - the interface says "At least 3,001 errors" for a list that was cut. The marks on blocks and
    fields still show the listed issues only.

## Consequences

- A model whose issues are within the limit gets the same ones as before, byte for byte, unless a
  name is longer than 200 characters.
- A model with warnings listed and errors left out shows the errors as a count until the warnings
  are dealt with. It takes over a million characters of warnings.
- The last issue of a file with more than 100 keys written twice has the general wording.

## Dependencies added

None.
