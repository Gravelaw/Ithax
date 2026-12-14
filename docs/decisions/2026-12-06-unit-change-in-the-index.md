# A column's unit is changed in the column index, not by importing again

## Status

Accepted, 2026-12-06, M21 (#261). Reading (reversible), proposed in
`docs/research/m21-data-import.md` section 7. The owner may overrule it.

## Context

A number column's declared unit was chosen at import, and changing it meant importing the
file again (M6-53, M9-61): the interface had to hold the picked file, so a file imported in
another window, or before a restart, could not have its unit changed at all.

## Decision

- `PATCH /v1/projects/{pid}/data/{file}` takes `{"units": {<column>: <unit or null>}}` and
  changes those columns' declared units in the file's index entry. A column left out keeps
  its unit; the file, its SHA-256 and every other field are unchanged.
- The rules are an import's `units` rules (E184 at `/units/<column>` for a column the file
  lacks, one that is not `number`, or a unit not in the list), and the index is written as
  an import writes it, under the project's write lock. Nothing changes on a refusal.
- The values are converted at load with the declared unit, as before, so the next
  validation and run read the new unit; a test compares them with a fresh import in it.
- Undo is the interface sending the previous unit back; the change is not a model edit,
  so it is not on the model's Undo stack.
- The event that tells other screens a data change happened is #266's, not this change's.

## Consequences

- The Data screen changes a unit for any listed file, with no file picked.
- One SHA-256 can now stand for different values (the same bytes read in `min`, then in
  `h`), so the run manifest's `data_files` entry gains `unit`, the declared unit read with
  (`null` for plain numbers): two runs with equal entries read the same values. An older
  manifest without it still reads.

## Dependencies added

None.
