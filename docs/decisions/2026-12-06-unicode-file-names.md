# Imported file names take letters of any script, stored composed

## Status

Accepted, 2026-12-06, M21 (#260; M6-54). A reading; reversible.

## Context

An imported file's name was 1 to 100 ASCII letters, digits, space, `.`, `_` and `-`
(AKS-113), so `zeitä.csv` or `日本.csv` could not be imported. The M6 summary left non-ASCII
names to Phase 2 (M6-54). macOS file pickers hand over names decomposed (`e` + U+0301),
while Windows and Linux keep what was typed, so one name can arrive in two forms.

## Decision

A name is judged and stored composed (Unicode NFC): 1 to 100 characters of letters,
marks and numbers of any script (Unicode categories L*, M*, N*), space, `.`, `_` and `-`, a letter or number first,
ending in `.csv` or `.xlsx`, not a Windows device name. No control, format or other space
character is taken (a zero-width space, a no-break space, a direction mark). Marks are
taken because NFC does not compose most combining marks, and Hindi, Thai, Tamil or Arabic
with harakat need them (review of PR #479; `str.isalnum` refuses them). Names are
compared composed and case-folded, so two forms of one name are one file, and a model's
`data.file` finds the file whichever form it is written in. The reading is in
`docs/research/m21-data-import.md`, section 4.

## Consequences

- Spec 3's data notes say so (version 1.14 in the PR, renumbered at merge).
- `ithax.model.data_files.normal_file_name` is the one place a name is composed.

## Dependencies added

None.
