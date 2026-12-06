# M21: the data import (research note)

Issues #260 (encodings, delimiters, a sheet, non-ASCII file names; M6-54, M6-55), #261 (a
column's unit changed without importing again; M6-53, M9-61) and #117 (wider table formats
with a progress bar; D6). Written before the code (guide rule 2). Each proposal below is a
reversible reading; the ones the code takes are recorded under `docs/decisions/` as they
land, and spec 3's "Endpoints" data notes change in the same PRs.

## What the import does today

`POST /v1/projects/{pid}/data` (spec 3 "Endpoints", the data notes; `ithax.model.data_files`,
`ithax.service.data_store`) takes one `file` part and an optional `units` part. A CSV is UTF-8
with or without a byte order mark, comma separated, `"` quotes; an `.xlsx` is read from its
first worksheet with openpyxl. The file name is 1 to 100 ASCII letters, digits, space, `.`,
`_`, `-`, ending `.csv` or `.xlsx`, not a Windows device name, unlike the others in letter
case. Every problem is E189 (content) or E184 (the request), and nothing is saved. The
column index (`data/index.json`, spec 1 "Data references") records each column's declared
unit; the loader converts a column's numbers with it (spec 1, "How a `data` column is read").

## 1. Encodings (#260)

**Options.** (a) Detect with a library: charset-normalizer (MIT) or chardet (LGPL) guess
from byte statistics; a guess can be wrong on short files and is not repeatable across
library versions. (b) Detect only what is certain, and let the user say the rest.

**Proposal: (b), no new dependency.** A byte order mark decides (UTF-8, UTF-16 LE or BE);
otherwise bytes that decode as strict UTF-8 are UTF-8. Anything else needs an `encoding`
part, one of a short list Python's codecs read exactly: `utf-8`, `utf-16-le`, `utf-16-be`,
`windows-1252`, `iso-8859-1`, `iso-8859-15`, `shift_jis`, `gb18030`. UTF-16 is offered by
byte order, not as Python's `utf-16`, which without a byte order mark takes the machine's
byte order and so reads the same file differently on another platform; a byte order mark,
when there is one, decides over the choice. Without a choice, the E189 names the
choice ("This file is not UTF-8 text. Choose its encoding; a file saved by Excel on Windows
is usually Windows-1252."), and the interface offers the list, so nothing is guessed
silently (guide rule 5). The column index records the encoding used, so a re-read (a unit
change, a run) reads the same text. A wrong choice is not always an error: `iso-8859-1`
and `windows-1252` decode almost every byte, so a UTF-8 or Shift-JIS file read with them
gives mojibake (`Ã©` for `é`), not E189. The preview of the first records, shown before the
import is saved, is how the user sees it; the interface puts the encoding choice beside the
preview so the file can be read again with another.

## 2. Delimiters (#260)

**Proposal.** An optional `delimiter` part: `,`, `;`, a tab or `|`. Without it, the first
64 KiB are offered to `csv.Sniffer` restricted to those four; a sniff that fails, or a file
of one column, is comma separated. The response says which delimiter was used, and the
interface shows it beside the preview with a choice to read the file again with another.
Semicolons are the common case: Excel writes `;` where `,` is the decimal separator. A
decimal comma (`3,5`) stays text, as today: spec 1's number grammar has a point; a column
of such cells is `text`, and the hint says so. **This is a known gap, kept out of M21's
scope**: a `;`-separated file with `3,5` cells imports its numbers as text columns. It is
listed under "Left" in the M21 session summary; reading a decimal comma needs a choice of
decimal separator per file, which would change spec 1's number grammar for data.

## 3. A sheet (#260)

**Proposal.** An optional `sheet` part, a worksheet's name; without it, the first sheet as
today. The response of an `.xlsx` lists `sheets`, every worksheet's name in order, so the
interface can offer them; a name the workbook lacks is E184 at `/sheet`. The index records
the sheet, so the column index names what was read.

## 4. Non-ASCII file names (M6-54)

**Proposal.** A name is 1 to 100 characters after Unicode NFC normalisation, of letters,
marks and numbers in any script (Unicode categories L*, M* and N*), space, `.`, `_` and
`-`, starting with a letter or a number; no control or format characters (Cc, Cf), no other
space or punctuation, so none of `/ \ : * ? " < > |`; not a Windows device name
(as today); two names that are equal after `casefold()` are one name (as letter case is
today). Marks matter: `str.isalnum` is false for combining marks (Mn, Mc), and NFC does not
compose most of them, so names in Hindi (`डेटा.csv`, vowel sign U+0947), Thai, Tamil or
Arabic with harakat would be refused by a letters-and-digits rule. The name tests carry one
Devanagari, one Thai and one Arabic-with-marks name, and a decomposed macOS name that is
equal to its composed form after NFC. NFC, because macOS file pickers hand over decomposed names (`é` as `e` + U+0301)
while Windows and Linux keep what was typed; the stored name is the NFC one, and a model's
`data.file` is compared after NFC too. The data folder already lives under the project
folder, which the service opens by path; Python's file system encoding on Linux is UTF-8.

## 5. Parquet (#117, D6)

**Proposal.** `.parquet` files, read with `pyarrow.parquet` (pyarrow is a dependency since
M3; no new dependency). Columns of integer, float or decimal types are `number` (a null is
empty; NaN and infinities are refused, as today); string types are `text`; booleans, dates,
times and timestamps are `text` written as today's Excel ones (`TRUE`, ISO 8601). Nested
types (lists, structs, maps) are E189 at the column. The same limits apply: 64 MiB of file,
1,048,576 records, 10,000,000 cells; the row count is read from the footer before any data,
so a file over a limit is refused without decoding it. Arrow IPC and Feather can follow the
same reader later; Parquet is the format D6 names.

## 6. The progress bar (#117)

**Proposal.** The interface sends the file with `XMLHttpRequest`, whose `upload.onprogress`
gives bytes sent (`fetch` has no upload progress in browsers today), and shows a progress
bar with the percentage; once the bytes are sent, the bar says "Reading the file…" until the
answer. The service reads a 64 MiB file in seconds, so a server-side progress stream would
add a protocol for little; it is not proposed.

## 7. A column's unit changed without importing again (#261)

**Proposal.** `PATCH /v1/projects/{pid}/data/{file}` with `{"units": {<column>: <unit or
null>}}` changes the declared units of the named columns in the index; the file and its
hash are unchanged. The same rules as an import's `units` apply (a unit for a column the
file lacks, or for one that is not `number`, is E184). The index is written as an import
writes it (one atomic write that commits), under the same one-at-a-time rule as model
writes, and the project's events carry a `data` event (#266), so every screen reads it
again. The model is not changed, but its loaded values are, so the next validation reads the
new units. Undo is the interface sending the previous units back. A test imports a file
with `min`, changes it to `h` with the PATCH, and compares the loaded values with a fresh
import with `h`.

A run must still say what it read. Today a run's manifest lists each data file it used as
`{component, setting, file, column, sha256}`; after this change one SHA-256 can stand for
different values (the same bytes read in `min`, then in `h`). The entry gains additive
fields for what the read used: the column's declared `unit`, and the file's `encoding`,
`delimiter` and `sheet` (each `null` where it does not apply). Spec 1 changes in that PR,
with a compatibility test (`tests/compat/`) that an older manifest without them still
reads, so two runs with identical entries cannot differ.

## Order of the PRs

1. Non-ASCII file names (small, service and spec).
2. Encodings and delimiters (service, spec, fixtures; the interface's choices).
3. A sheet (service, spec, fixture; the interface's choice).
4. The unit change (#261: route, spec, interface).
5. Parquet (service, spec, fixtures).
6. The progress bar (interface).

Each keeps "no input makes a loader raise" (`tests/properties/`): every new reader path is
added to the property tests' inputs.
