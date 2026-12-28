"""A project's imported data files and their column index (spec 3 "Endpoints", the data rows
and notes, and "Project folder"; AKS-113).

``DataStore`` is what the data routes call:

- **Importing.** ``upload`` checks the name (``ithax.model.data_files.file_name_problem``),
  reads the bytes (``read_table``: E189 for content that cannot be used; a CSV in the
  ``encoding`` and at the ``delimiter`` the request chooses, ``parse_options``, each found
  from the bytes when not chosen, and recorded in the entry; #260), checks the
  declared units against the columns read (E184), and saves the file unchanged and its
  entry in ``data/index.json`` together (``ithax.service.commit``: the file, then the index,
  as one change: a failure before its commit record changes nothing, and one after it is
  finished on the next use of the project, E186 either way; #71). A name already in the index
  is imported again in its place; one that differs from an indexed name only in letter
  case is E184, since Windows takes the two as one file. The save holds the project's
  write lock (``ModelStore.locked``), so no model write or run creation meets half an
  import.
- **Listing** the index's files in the order first imported.
- **Changing units** (#261): ``change_units`` rewrites one entry's declared units in the
  index, the file and its hash unchanged, through the same commit and lock; the next
  validation and run read the values with the new units.
- **Removing** a file: its entry is removed from the index (the commit), then the file. A
  file the model names may be removed; validation then reports E162.
- **Fitting** a column (``ithax.model.fit``) from the file's bytes as they are now, which
  must still have the hash recorded at import (E189 otherwise), read with the recorded
  encoding and delimiter (E189 for one the lists lack), with the column's histogram
  for the Data screen's chart (AKS-120).

Errors are spec 3 bodies: 404 with E185 (no such project or file), 400 with E184, E186 or
E189; never exception text.
"""

from __future__ import annotations

import dataclasses
import hashlib
import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ithax.files import remove
from ithax.model.data import (
    INDEX_FILE,
    ColumnProblem,
    DataFile,
    DataIndex,
    index_bytes,
    new_entry,
    read_column,
    read_data_index,
    table_of,
    time_units,
)
from ithax.model.data_files import (
    DELIMITERS,
    ENCODINGS,
    PREVIEW_CELLS,
    PREVIEW_RECORDS,
    PREVIEW_TEXT_BYTES,
    Table,
    UnknownSheet,
    UnreadableData,
    cut_preview,
    file_format,
    file_name_problem,
    normal_file_name,
    read_table,
)
from ithax.model.issues import Issue, pointer
from ithax.service.commit import CommitFailed, Planned, replace_in_order
from ithax.service.errors import MALFORMED, NOT_FOUND, PROJECT_FOLDER, ServiceError, malformed
from ithax.service.model_store import ModelStore
from ithax.strict_json import read_json

__all__ = ["DATA_FOLDER", "MOST_RECORDS", "UNUSABLE", "DataStore", "parse_units", "read_columns"]

_log = logging.getLogger(__name__)

#: The project folder's folder of imported files (spec 3 "Project folder").
DATA_FOLDER = "data"
#: Spec 1: a data file that cannot be imported, or a column that cannot be fitted (400).
UNUSABLE = "E189"
#: The most records of a file read into a calculator's lists, whose longest is as long (#951).
MOST_RECORDS = 5000


def _issue(code: str, path: str, message: str, hint: str) -> Issue:
    return Issue(code=code, component=None, path=path, message=message, hint=hint)


def _unusable(path: str, message: str, hint: str) -> ServiceError:
    return ServiceError(400, UNUSABLE, message, [_issue(UNUSABLE, path, message, hint)])


def _bad(path: str, message: str, hint: str) -> ServiceError:
    return malformed([_issue(MALFORMED, path, message, hint)])


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_units(text: str | None) -> dict[str, str | None]:
    """The ``units`` part of an upload: a JSON object mapping column names to a Phase 1
    time unit or ``null``; E184 at ``/units`` or ``/units/<column>`` otherwise."""
    if text is None:
        return {}
    hint = 'Send a JSON object of column names and units, such as {"gap_min": "min"}.'
    try:
        document = read_json(text.encode("utf-8", "surrogatepass"))
    except ValueError:
        raise _bad("/units", "The part 'units' is not a JSON object.", hint) from None
    if not isinstance(document, dict):
        raise _bad("/units", "The part 'units' is not a JSON object.", hint)
    return checked_units(document)


def checked_units(document: Mapping[str, object]) -> dict[str, str | None]:
    """``document``, column names mapped to a Phase 1 time unit or ``null``, checked; E184
    at ``/units/<column>`` for any other value. An import's ``units`` part and a unit change
    (#261) take the same."""
    units: dict[str, str | None] = {}
    for column, unit in document.items():
        if unit is not None and (not isinstance(unit, str) or unit not in time_units()):
            raise _bad(
                pointer("units", column),
                f"The unit of the column '{column}' is not one of "
                f"{', '.join(time_units())} or null.",
                "Declare a time unit (s, min, h or d), or null for plain numbers.",
            )
        units[column] = unit
    return units


@dataclass(frozen=True)
class ReadOptions:
    """How an upload is read (#260): a CSV's encoding of ``ENCODINGS`` and delimiter of
    ``DELIMITERS``, each ``None`` when the request does not choose one (found from the
    bytes: a byte order mark or UTF-8, and ``csv.Sniffer``); a workbook's worksheet by
    name, ``None`` for its first."""

    encoding: str | None = None
    delimiter: str | None = None
    sheet: str | None = None


def parse_options(
    encoding: str | None, delimiter: str | None, sheet: str | None = None
) -> ReadOptions:
    """The upload's parts ``encoding`` and ``delimiter`` checked against the lists; E184
    at the part for another value, which the message does not repeat (it may be long).
    ``sheet`` is any worksheet name, checked against the workbook when it is read."""
    if encoding is not None and encoding not in ENCODINGS:
        raise _bad(
            "/encoding",
            "The part 'encoding' does not name an encoding a CSV file is read with.",
            "Choose one of: " + ", ".join(ENCODINGS) + ".",
        )
    if delimiter is not None and delimiter not in DELIMITERS:
        raise _bad(
            "/delimiter",
            "The part 'delimiter' is not a delimiter a CSV file is split at.",
            "Choose a comma, a semicolon, a tab or a vertical bar.",
        )
    return ReadOptions(encoding, delimiter, sheet)


def _read_upload(
    name: str, raw: bytes, options: ReadOptions, preview: int = PREVIEW_RECORDS
) -> Table:
    """The upload ``raw`` of the file ``name`` read with ``options``: E189 at ``/file`` for
    content that cannot be used, E184 at ``/sheet`` for a worksheet the workbook lacks or
    a ``sheet`` sent with a CSV."""
    form = file_format(name)
    if options.sheet is not None and form != "xlsx":
        raise _bad(
            "/sheet",
            "The part 'sheet' names a worksheet, which only an Excel workbook has.",
            "Send 'sheet' only with an .xlsx file.",
        )
    try:
        return read_table(
            raw,
            form,
            encoding=options.encoding,
            delimiter=options.delimiter,
            sheet=options.sheet,
            preview=preview,
        )
    except UnknownSheet as unknown:
        raise _listing(_bad("/sheet", unknown.message, unknown.hint), unknown) from None
    except UnreadableData as unreadable:
        refusal = _unusable("/file", unreadable.message, unreadable.hint)
        raise _listing(refusal, unreadable) from None


def read_columns(name: str, raw: bytes, options: ReadOptions) -> dict[str, Any]:
    """Every cell of the file ``name``, by column, for a calculator's lists (#951); E189 when it
    has more than they take. Text too long is cut, which its column says: two names cut alike
    are not one group. Nothing is kept."""
    name = normal_file_name(name)
    # Nothing is stored under the name, so only its ending matters: "times (1).csv" is read.
    if file_name_problem(f"file{name[name.rfind('.') :]}" if "." in name else "file") is not None:
        raise _bad(
            "/file",
            "The file is not a CSV, an Excel or a Parquet file: its name does not end in .csv, "
            ".xlsx or .parquet.",
            "Save it as one of them, for an older Excel workbook as .xlsx.",
        )
    table = _read_upload(name, raw, options, MOST_RECORDS)
    cells = table.records * len(table.columns)
    # A workbook's or a Parquet file's reader leaves out records its answer has no room for.
    rows = cut_preview(table.preview, PREVIEW_TEXT_BYTES) if cells <= PREVIEW_CELLS else []
    if table.records > MOST_RECORDS or len(rows) < table.records:
        raise _unusable(
            "/file",
            f"The file has {table.records:,} records and {cells:,} cells: a "
            f"calculator takes at most {MOST_RECORDS:,} records and {PREVIEW_CELLS:,} cells.",
            "Keep only the rows and columns the calculator needs.",
        )
    cells_of = [[row[at] for row in rows] for at in range(len(table.columns))]
    return {
        "name": name,
        "sheet": table.sheet,
        "sheets": list(table.sheets),
        "records": table.records,
        "first": table.first,
        "rows": list(table.rows),
        "columns": [
            {
                "name": column.name,
                "type": column.type,
                "values": values,
                "cut": any(isinstance(cell, str) and cell.endswith("…") for cell in values),
            }
            for column, values in zip(table.columns, cells_of, strict=True)
        ],
    }


def _listing(error: ServiceError, refused: UnreadableData) -> ServiceError:
    """``error`` with ``sheets``, every worksheet of a workbook of more than one, when
    ``refused`` names them (spec 3 "Endpoints"; review of PR #489)."""
    if refused.sheets:
        error.extra["sheets"] = list(refused.sheets)
    return error


def _sentence(text: str) -> str:
    """``text`` with its first letter in upper case, to stand as a sentence."""
    return text[:1].upper() + text[1:]


def _changed(name: str, hint: str) -> ServiceError:
    """E189 for a file that is not the one that was imported."""
    message = f"The file '{name}' is missing or has changed since it was imported."
    return _unusable("/file", message, hint)


def _unchanged(entry: DataFile, stored: bytes | None, changed: ServiceError) -> bytes:
    """``stored``, or ``changed`` raised when they are not the bytes ``entry`` lists."""
    if stored is None or hashlib.sha256(stored).hexdigest() != entry.sha256:
        raise changed
    return stored


def _file_problem(problem: ColumnProblem, changed: ServiceError) -> ServiceError:
    """The refusal of a file listed as imported that is not read now."""
    if problem.kind == "unreadable":  # the bytes read as imported: a changed reader
        return changed
    # The reader, not the file (#561, #655), or options that the index should not hold.
    return _unusable("/file", _sentence(problem.message), problem.hint)


#: What is wrong with a list of files that cannot be used, and what to do (``DataIndex``).
_LIST_PROBLEMS = {
    "unread": "cannot be read just now. Nothing was changed; try again.",
    "damaged": "is damaged. Nothing was changed. Put back a copy of it, or move it away and "
    "import the files again; they are beside it.",
    "newer": "was written by a newer version of Ithax. Update Ithax to change the project's data.",
}


def _not_listed(folder: Path, index: DataIndex) -> ServiceError:
    """The E186 answer about the index of ``folder``, whose ``problem`` is set."""
    assert index.problem is not None
    file = folder / INDEX_FILE
    message = f"The list of imported files, '{file}', {_LIST_PROBLEMS[index.problem]}"
    return ServiceError(400, PROJECT_FOLDER, message)


class DataStore:
    """The data files of the registered projects, through the model store's projects and
    write locks."""

    def __init__(self, models: ModelStore) -> None:
        self.models = models

    @staticmethod
    def _folder(root: Path) -> Path:
        """The ``data/`` folder of the project folder ``root`` (made when it is missing)."""
        folder = root / DATA_FOLDER
        try:
            folder.mkdir(exist_ok=True)
        except OSError:
            raise ServiceError(
                400,
                PROJECT_FOLDER,
                f"The data folder '{folder}' cannot be made, so the project's data cannot be used.",
            ) from None
        return folder

    def files(self, pid: str) -> list[dict[str, Any]]:
        """The imported files of project ``pid``, in the order first imported; E186 when the
        index that lists them cannot be used (#1028)."""
        with self.models.settled(pid) as (root, _record):
            folder = self._folder(root)
            index = read_data_index(folder)
        if index.problem is not None and not index.files:
            raise _not_listed(folder, index)
        return [entry.as_dict() for entry in index.entries()]

    @staticmethod
    def _writable(folder: Path) -> DataIndex:
        """The index of ``folder``, to be written again; E186 when that would lose what it
        lists (#1028)."""
        index = read_data_index(folder)
        if index.problem is not None:
            raise _not_listed(folder, index)
        return index

    def check_project(self, pid: str) -> None:
        """404 with E185 or 400 with E186 unless project ``pid`` can be used; before an
        upload is read."""
        with self.models.settled(pid) as (root, _record):
            self._folder(root)

    # --- importing ---------------------------------------------------------------------

    def upload(
        self,
        pid: str,
        name: str,
        raw: bytes,
        units: Mapping[str, str | None],
        options: ReadOptions = ReadOptions(),
        client: str = "script",
    ) -> dict[str, Any]:
        """Imports the file ``name`` with bytes ``raw``, a CSV read with ``options`` (an
        encoding and a delimiter, each found when not chosen); the entry and its
        ``preview``. The name is stored
        composed (``normal_file_name``; #260)."""
        name = normal_file_name(name)
        problem = file_name_problem(name)
        if problem is not None:
            hint = "Rename the file, for example to 'arrivals.csv', and import it again."
            raise _bad("/file", problem, hint)
        table = _read_upload(name, raw, options)
        _check_units(table, units)
        entry = new_entry(name, raw, table, units, _now())
        with self.models.settled(pid) as (root, _record):
            folder = self._folder(root)
            current = self._writable(folder)
            clash = next(
                (
                    other
                    for other in current.files
                    if other != name and other.casefold() == name.casefold()
                ),
                None,
            )
            if clash is not None:
                raise _bad(
                    "/file",
                    f"The project already has the file '{clash}', whose name differs from "
                    f"'{name}' only in letter case; Windows takes them as one file.",
                    f"Import it as '{clash}' to replace it, or under another name.",
                )
            files = dict(current.files)
            files[name] = entry  # in place when it was imported before
            stored = entry.name  # composed; the name the file is written under
            self._save(
                folder,
                [Planned(folder / stored, raw)],
                files.values(),
                "imported",
            )
        self.models.events.data_changed(pid, entry.name, "imported", client)
        # A workbook's worksheets, so another can be chosen; ``None`` for a CSV (#260).
        sheets = list(table.sheets) if table.format == "xlsx" else None
        preview = [list(row) for row in table.preview]
        return {**entry.as_dict(), "sheets": sheets, "preview": preview}

    def _save(
        self, folder: Path, planned: list[Planned], files: Iterable[DataFile], what: str
    ) -> None:
        """Saves ``planned`` and then the index listing ``files`` as one change; E186 when
        the folder cannot be written."""
        index = folder / INDEX_FILE
        try:
            replace_in_order([*planned, Planned(index, index_bytes(files))])
        except CommitFailed as failed:
            if failed.pending:
                raise ServiceError(
                    400,
                    PROJECT_FOLDER,
                    f"The data folder '{folder}' could not be written to the end. The change "
                    "is recorded, and it is finished the next time the project is used.",
                ) from None
            raise ServiceError(
                400,
                PROJECT_FOLDER,
                f"The data folder '{folder}' cannot be written, so the file was not {what}.",
            ) from None

    # --- removing ----------------------------------------------------------------------

    def _entry(self, folder: Path, name: str) -> tuple[DataIndex, DataFile]:
        current = read_data_index(folder)
        entry = current.file(name)
        if entry is None:
            raise ServiceError(404, NOT_FOUND, f"The project has no imported file '{name}'.")
        return current, entry

    def delete(self, pid: str, name: str, client: str = "script") -> list[dict[str, Any]]:
        """Removes the file ``name`` and its entry; the files that remain. A ``data`` event
        names the file as stored once the index is written (#266)."""
        with self.models.settled(pid) as (root, _record):
            folder = self._folder(root)
            self._writable(folder)
            current, removed = self._entry(folder, name)
            stored = removed.name  # as stored, whatever the spelling (review of PR #480)
            remaining = [entry for entry in current.entries() if entry.name != stored]
            self._save(folder, [], remaining, "removed")
            self.models.events.data_changed(pid, stored, "removed", client)
            try:
                remove(folder / stored)
            except OSError:
                # The index no longer lists it, so it is not part of the project.
                _log.warning("The file %s could not be removed.", folder / stored, exc_info=True)
            return [entry.as_dict() for entry in remaining]

    # --- changing units (#261) ----------------------------------------------------------

    def change_units(
        self, pid: str, name: str, units: Mapping[str, str | None], client: str = "script"
    ) -> dict[str, Any]:
        """Changes the declared unit of each column ``units`` names in the entry of the file
        ``name``; the file and its hash are unchanged, and a column left out keeps its unit.
        The entry as listed, and a ``data`` event with ``units`` once the index is written
        (#266). E185 for a file not imported, E184 for a column the file does not have or
        that does not hold numbers; nothing changes then."""
        with self.models.settled(pid) as (root, _record):
            folder = self._folder(root)
            self._writable(folder)
            current, entry = self._entry(folder, name)
            _check_declared(entry, units)
            changed = dataclasses.replace(
                entry,
                columns=tuple(
                    dataclasses.replace(column, unit=units[column.name])
                    if column.name in units
                    else column
                    for column in entry.columns
                ),
            )
            files = [changed if item.name == entry.name else item for item in current.entries()]
            self._save(folder, [], files, "changed")
            self.models.events.data_changed(pid, changed.name, "units", client)
            return changed.as_dict()

    # --- reading a file again ------------------------------------------------------------

    def _listed(self, pid: str, name: str) -> tuple[DataFile, bytes | None]:
        """The entry of the file ``name`` and its bytes; ``None`` when they cannot be read."""
        with self.models.settled(pid) as (root, _record):
            folder = self._folder(root)
            current, entry = self._entry(folder, name)
            path = current.path(name)  # the stored name (review of PR #480)
            try:
                raw = None if path is None else path.read_bytes()
            except OSError:
                raw = None
        return entry, raw

    def preview(self, pid: str, name: str) -> dict[str, Any]:
        """The first records of the file ``name``, as its import's answer gave them (#888)."""
        entry, stored = self._listed(pid, name)
        changed = _changed(name, "Import the file again to see its first rows.")
        table = table_of(entry, _unchanged(entry, stored, changed))
        if isinstance(table, ColumnProblem):
            raise _file_problem(table, changed)
        # By name, as a fit reads a column: an edited index may list them in another order.
        places = {column.name: at for at, column in enumerate(table.columns)}
        if not all(column.name in places for column in entry.columns):
            raise changed
        order = [places[column.name] for column in entry.columns]
        return {"file": entry.name, "preview": [[row[at] for at in order] for row in table.preview]}

    # --- fitting -----------------------------------------------------------------------

    def fit(self, pid: str, name: str, column: str) -> dict[str, Any]:
        """The candidates fitted to column ``column`` of file ``name``."""
        entry, stored = self._listed(pid, name)
        declared = entry.column(column)
        if declared is None:
            raise _bad(
                "/column",
                f"The file '{name}' has no column '{column}'.",
                "Name one of the columns that GET .../data lists for the file.",
            )
        if declared.type != "number":
            words = "text" if declared.type == "text" else "no values"
            raise _unusable(
                "/column",
                f"The column '{column}' of '{name}' holds {words}, so no distribution can be "
                "fitted to it.",
                "Choose a column of numbers.",
            )
        changed = _changed(name, "Import the file again, then fit the column.")
        values = read_column(entry, _unchanged(entry, stored, changed), column)
        if isinstance(values, ColumnProblem):  # one reader for every caller (#484)
            if values.kind in ("unreadable", "stopped", "busy"):
                raise _file_problem(values, changed)
            raise _unusable("/column", _sentence(values.message), values.hint)
        # Imported where the fit runs, so this module does not bring scipy.stats into every
        # service start (#571; the other layers' imports of it are #658).
        from ithax.model.fit import SCORE, fit_column, histogram

        candidates = fit_column(values, declared.unit)
        return {
            "file": name,
            "column": column,
            "unit": declared.unit,
            "values": int(values.size),
            "score": SCORE,
            "candidates": [candidate.as_dict() for candidate in candidates],
            "histogram": histogram(values),
        }


def _check_declared(entry: DataFile, units: Mapping[str, str | None]) -> None:
    """E184 for a unit change that names a column the file does not have, or one that does
    not hold numbers, as an import's ``units`` would be (#261)."""
    kinds = {column.name: column.type for column in entry.columns}
    for column, unit in units.items():
        if column not in kinds:
            raise _bad(
                pointer("units", column),
                f"The file '{entry.name}' has no column '{column}'.",
                "Name only columns that GET .../data lists for the file.",
            )
        if unit is not None and kinds[column] != "number":
            raise _bad(
                pointer("units", column),
                f"The column '{column}' does not hold numbers, so it takes no unit.",
                "Declare units only for columns of numbers.",
            )


def _check_units(table: Table, units: Mapping[str, str | None]) -> None:
    """E184 for a unit declared for a column the table does not have, or for one that does
    not hold numbers."""
    kinds = {column.name: column.type for column in table.columns}
    for column, unit in units.items():
        if column not in kinds:
            raise _bad(
                pointer("units", column),
                f"The part 'units' names the column '{column}', which the file does not have.",
                "Name only columns of the file's first row.",
            )
        if unit is not None and kinds[column] != "number":
            raise _bad(
                pointer("units", column),
                f"The column '{column}' does not hold numbers, so it takes no unit.",
                "Declare units only for columns of numbers.",
            )
