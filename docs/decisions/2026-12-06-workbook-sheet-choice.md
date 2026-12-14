# A workbook's worksheet is chosen by its exact name, and recorded

## Status

Accepted, 2026-12-06, M21 (#260). Reading (reversible), proposed in
`docs/research/m21-data-import.md` section 3. The owner may overrule it.

## Context

An `.xlsx` file was read from its first worksheet only. A workbook often holds the data on
another sheet, and the column index recorded the sheet read, but a fit or a run re-read
the first sheet whatever was recorded.

## Decision

- `POST .../data` takes an optional text part `sheet`, a worksheet's name as Excel shows
  it, compared exactly (case and spaces count, as Excel keeps them). Without it the first
  worksheet is read, as before.
- A name the workbook lacks is E184 at `/sheet`: the request named something the file does
  not hold, as a unit for a missing column is. The refusal lists the workbook's worksheets
  (at most 20 names, then how many more). A `sheet` with a CSV is E184 at `/sheet` too.
- The import's response gives `sheets`, a workbook's worksheets in order (`null` for a
  CSV), so the interface can offer them; the index does not record the list.
- `read_column` reads the worksheet the index records, and the run manifest's `data_files`
  entry gains `sheet` (`null` for a CSV), so a run says what it read.

## Consequences

- A workbook entry written before this change records its first sheet's name, which is
  the sheet it was read from, so it reads as before.
- The interface's choice of worksheet follows in its own pull request.

## Dependencies added

None.
