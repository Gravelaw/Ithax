# Choosing a workbook's worksheet on the Data screen

## Status

Reading (reversible), 2026-12-15, M21, #260.

## Context

#260 asks that the user can choose a sheet. The service reads the worksheet a `sheet` part
names and answers with `sheets`, every worksheet's name (PR #489); a refusal of a workbook
names them too. The Data screen sent no `sheet` and dropped `sheets`, so a workbook was read
from its first worksheet only. `GET .../data` lists the worksheet read, not the others.

## Decision

- **Where.** Beside the preview, under "Read from", as a CSV's encoding and delimiter are
  under "Read as": a select, "Worksheet", of the worksheets the import named, the one read
  chosen. Choosing another imports the file again from it, under the same rules as "Read
  as" (the file picked in that window; units sent again when their columns come back as
  numbers).
- **A workbook imported elsewhere.** The listing does not name its other worksheets, so the
  screen names the worksheet read and says that importing the file again in this window
  lets another be chosen; it does not read the file to find them.
- **A refused workbook.** A refusal that names the worksheets (E189 at `/file` for a
  workbook of more than one whose worksheet cannot be read, E184 at `/sheet` for one it
  lacks) offers them as "Read <file> from", with no worksheet chosen when the one sent is
  not among them. A refusal that names none offers nothing, as no worksheet changes it.
- **How long.** The worksheets, the preview and the file picked are what this window's
  import gave; they last while the listing shows that import (its hash and time), so
  another window's import of the file or its removal ends them (`useFileDraftMap`; review
  of PR #534).

## Consequences

- The choice is the same control and rules as "Read as", so focus, undo of units and the
  offer's lifetime behave alike for both kinds of file.
- Listing every worksheet of a file imported elsewhere would need the service to record
  them in the index; it is left until asked for.

## Dependencies added

None.
