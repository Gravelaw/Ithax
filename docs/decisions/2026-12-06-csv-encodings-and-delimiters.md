# A CSV's encoding and delimiter: chosen or found for certain, and recorded

## Status

Accepted, 2026-12-06, M21 (#260). Reading (reversible), proposed in
`docs/research/m21-data-import.md` sections 1 and 2 and approved by the orchestrating
session with three conditions (the manifest records both; a recorded value outside the
lists is E189, never a fallback; spec 3's data notes list the new parts). The owner may
overrule it.

## Context

The import read a CSV only as UTF-8 at a comma. A file saved by Excel on Windows is usually
Windows-1252, and where `,` is the decimal separator Excel writes `;` between fields; both
were E189 or one wide column. Detecting an encoding from byte statistics (charset-normalizer,
chardet) guesses, and a guess can change between library versions, which guide rule 5
forbids doing silently.

## Decision

- `POST .../data` takes optional text parts `encoding` (`utf-8`, `utf-16-le`, `utf-16-be`,
  `windows-1252`, `iso-8859-1`, `iso-8859-15`, `shift_jis`, `gb18030`) and `delimiter`
  (`,`, `;`, a tab, `|`); another value, or a part sent twice, is E184 at the part.
- A byte order mark decides the encoding; otherwise the choice, or strict UTF-8. No guess.
  Without a choice, `csv.Sniffer` picks among the four delimiters, a comma when it cannot.
- The column index entry records the `encoding` and `delimiter` used (both `null` for an
  Excel file); `GET .../data` and the import's response give them. `index_version` stays 1:
  the keys are optional, and an entry without them reads as UTF-8 and a comma, as every file
  was read before.
- A fit and a run read the file with the recorded values. A recorded value outside the
  lists (an index edited by hand) keeps the entry and is E189 at the column when the file is
  read; it is never replaced by UTF-8 or a comma.
- The run manifest's `data_files` entry gains `encoding` and `delimiter`, so two runs with
  equal entries read the same values; a manifest without them still reads.
- No new code.

## Consequences

- A wrong choice of a single-byte encoding gives mojibake, not E189; the preview in the
  import's response is where the user sees it. The interface's choice of encoding and
  delimiter beside the preview follows in its own pull request.
- A decimal comma (`3,5`) stays text (spec 1's number grammar); left out of M21, listed under
  "Left" in the session summary.

## Dependencies added

None: the codecs are Python's own, and `csv.Sniffer` is in the standard library.
