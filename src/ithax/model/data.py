"""The project's ``data/`` folder as the model layer sees it: an index of imported files.

Spec 1 "Distributions", ``empirical`` with ``data``: a distribution may name a column of a
file in the project's ``data/`` folder (``{"file": ..., "column": ...}``). Values are read
as numbers or as quantities per the column index's declared unit, and a missing or changed
file is E162. Spec 3 "Project folder": ``data/`` holds the imported files, unchanged, plus a
column index.

``DataIndex`` holds what validation checks (AKS-90): which files were imported, their
columns with each column's type and declared unit, and the SHA-256 of each file as
imported; it reads the folder only to hash a file now. The import endpoint (AKS-113) writes
the index as ``data/index.json`` (``INDEX_FILE``, ``index_bytes``), and ``read_data_index``
reads it back with the strict reader, every value of a declared kind and range; an index
that cannot be read is an empty index, so every ``data`` reference is E162 until the files
are imported again (spec 3 "Project folder", owner to confirm). ``new_entry`` makes the
entry of a file just read (``ithax.model.data_files``). No values are read here: a run
target reads them (``ithax.runs.snapshots``).
"""

from __future__ import annotations

import hashlib
import logging
import re
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal

import numpy

from ithax.files import open_read
from ithax.model.data_files import (
    COLUMN_TYPES,
    DELIMITERS,
    ENCODINGS,
    FORMATS,
    BusyReader,
    ColumnType,
    ColumnValues,
    FailedReader,
    StoppedReader,
    Table,
    UnknownSheet,
    UnreadableData,
    file_name_problem,
    normal_file_name,
    read_table,
)
from ithax.model.units import PHASE_1_UNITS, Dimension, QuantityError, parse_quantity
from ithax.strict_json import MAX_WHOLE, encode_json, read_json_file, real_in, whole_in

__all__ = [
    "EMPTY_DATA_INDEX",
    "INDEX_FILE",
    "INDEX_VERSION",
    "ColumnProblem",
    "DataColumn",
    "DataFile",
    "DataIndex",
    "columns_of",
    "file_sha256",
    "fits_in_seconds",
    "index_bytes",
    "new_entry",
    "read_column",
    "read_data_index",
    "table_of",
    "time_units",
]

_log = logging.getLogger(__name__)

#: The column index's file name in ``data/``, and its layout version.
INDEX_FILE = "index.json"
#: The most the column index may hold to be read (proposed; a project may come from anyone).
MAX_INDEX_BYTES = 32 * 2**20
INDEX_VERSION = 1

# A SHA-256 digest as lower-case hexadecimal, as ``hashlib`` writes it.
_SHA256 = re.compile(r"[0-9a-f]{64}")
_CHUNK = 1 << 20


@dataclass(frozen=True)
class DataColumn:
    """One column of an imported file: its name, its declared unit and its type.

    ``unit`` is the unit the column's values are written in (a Phase 1 unit symbol such as
    ``min``), or ``None`` when they are plain numbers (spec 1 "Distributions"). ``type`` is
    ``number``, ``text`` or ``empty`` (``ithax.model.data_files``). ``largest`` is the
    largest absolute value of a ``number`` column as the file holds it (``None`` for
    another type), so validation can tell whether every value fits in seconds without
    reading the file (``fits_in_seconds``; Codex on PR #37). ``evenly_rising`` says whether a
    ``number`` column numbers its rows, as an id does (``_evenly_rising``; #694); ``None`` for
    another type, and for a file imported before it was recorded.
    """

    name: str
    unit: str | None = None
    type: ColumnType = "number"
    largest: float | None = None
    evenly_rising: bool | None = None

    def as_dict(self) -> dict[str, Any]:
        """The column as the index and the API write it."""
        return {
            "name": self.name,
            "type": self.type,
            "unit": self.unit,
            "largest": self.largest,
            "evenly_rising": self.evenly_rising,
        }


@dataclass(frozen=True)
class DataFile:
    """One imported file of ``data/``: its name in the folder, its columns, and the
    SHA-256 of its bytes when it was imported (lower-case hexadecimal); with its format,
    the worksheet read (``None`` for a CSV or a Parquet file), its size in bytes, its number
    of records and when it was imported (spec 3 ``GET .../data``). A CSV's ``encoding`` and
    ``delimiter`` are the ones it was read with (``None`` for an Excel or Parquet file); an
    entry written before they were recorded has ``None``, read as UTF-8 and a comma. A value outside
    ``ENCODINGS`` or ``DELIMITERS`` is kept as written, and ``read`` refuses it (E189)."""

    name: str
    columns: tuple[DataColumn, ...]
    sha256: str
    format: str = "csv"
    sheet: str | None = None
    size: int = 0
    rows: int = 0
    imported: str = ""
    encoding: str | None = None
    delimiter: str | None = None

    def __post_init__(self) -> None:
        _check_name(self.name)
        if _SHA256.fullmatch(self.sha256) is None:
            raise ValueError(f"the SHA-256 of {self.name!r} is not 64 lower-case hex digits")

    def column(self, name: str) -> DataColumn | None:
        """The column called ``name``, or ``None``."""
        return next((column for column in self.columns if column.name == name), None)

    def unlisted(self) -> UnreadableData | None:
        """E189 when the index records an encoding or delimiter for this CSV that is not
        one of ``ENCODINGS`` and ``DELIMITERS``: the file is not read with another one."""
        if self.format != "csv":
            return None
        for kind, value, listed in (
            ("encoding", self.encoding, ENCODINGS),
            ("delimiter", self.delimiter, DELIMITERS),
        ):
            if value is not None and value not in listed:
                return UnreadableData(
                    f"the column index records the {kind} {value!r} for '{self.name}', "
                    "which is not one a CSV file is read with.",
                    "Import the file again, choosing its encoding and delimiter.",
                )
        return None

    def read_with(self) -> tuple[str | None, str | None]:
        """The encoding and delimiter this file is read with: the recorded ones, UTF-8 and
        a comma for a CSV that records none, ``None`` and ``None`` for an Excel file."""
        if self.format != "csv":
            return None, None
        return self.encoding or "utf-8", self.delimiter or ","

    def as_dict(self) -> dict[str, Any]:
        """The file as the index and ``GET .../data`` write it."""
        return {
            "name": self.name,
            "format": self.format,
            "sheet": self.sheet,
            "encoding": self.encoding,
            "delimiter": self.delimiter,
            "size": self.size,
            "sha256": self.sha256,
            "imported": self.imported,
            "rows": self.rows,
            "columns": [column.as_dict() for column in self.columns],
        }


@dataclass(frozen=True)
class DataIndex:
    """The column index of a project's ``data/`` folder.

    ``folder`` is the ``data/`` folder itself; ``files`` maps each imported file's name to
    its entry. An index with files needs its folder, so that a file can be hashed now and
    compared with the hash recorded at import.

    ``problem`` says that the index file holds more than ``files`` shows, so it must not be
    written over (#1028): ``unread``, it cannot be read just now; ``damaged``, its content is
    not an index; ``newer``, a later version of Ithax wrote it.
    """

    folder: Path | None = None
    files: Mapping[str, DataFile] = field(default_factory=dict)
    problem: Literal["unread", "damaged", "newer"] | None = None

    def __post_init__(self) -> None:
        for name, entry in self.files.items():
            if entry.name != name:
                raise ValueError(f"the index entry under {name!r} is for {entry.name!r}")
        if self.files and self.folder is None:
            raise ValueError("an index with files needs the data/ folder")
        object.__setattr__(self, "files", MappingProxyType(dict(self.files)))

    def file(self, name: str) -> DataFile | None:
        """The imported file ``name`` names, or ``None`` when the index has none. The name
        is compared composed and case-folded, as the import compares names (#260; review of
        PR #480), so a model's ``data.file`` written decomposed or in another case still
        names it. Every use of a file's bytes goes through here and ``path``."""
        wanted = normal_file_name(name).casefold()
        return next(
            (entry for stored, entry in self.files.items() if stored.casefold() == wanted), None
        )

    def path(self, name: str) -> Path | None:
        """The file ``name`` names, at its stored name in ``data/`` (``file``), or ``None``
        when the index has none: the one place a data file's path is made (review of PR
        #480: a path joined from a name as written misses the stored file)."""
        entry = self.file(name)
        if entry is None or self.folder is None:
            return None
        stored = entry.name
        return self.folder / stored

    def entries(self) -> tuple[DataFile, ...]:
        """The imported files in the index's order (the order first imported)."""
        return tuple(self.files.values())

    def current_sha256(self, name: str) -> str | None:
        """The SHA-256 of ``data/<name>`` as it is now, or ``None`` when the index has no
        such file, or it is no longer a readable file in the folder. The name is resolved
        as ``file`` resolves it."""
        path = self.path(name)
        if path is None:
            return None
        try:
            return file_sha256(path)
        except OSError:
            return None


def file_sha256(path: Path) -> str:
    """The SHA-256 of the file at ``path``, as lower-case hexadecimal.

    Raises ``OSError`` when the file cannot be read, as ``open`` does.
    """
    digest = hashlib.sha256()
    with open_read(path) as handle:
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def _check_name(name: str) -> None:
    # A name in the folder itself: never a path that could leave data/.
    if name in ("", ".", "..") or "/" in name or "\\" in name or "\x00" in name:
        raise ValueError(f"{name!r} is not the name of a file in data/")


def time_units() -> tuple[str, ...]:
    """The units a column may declare: the Phase 1 time units (spec 1 "Quantities")."""
    return tuple(unit for unit, dimension in PHASE_1_UNITS.items() if dimension is Dimension.TIME)


def new_entry(
    name: str, raw: bytes, table: Table, units: Mapping[str, str | None], imported: str
) -> DataFile:
    """The index entry of the file ``name`` whose bytes ``raw`` were read as ``table``,
    with the declared ``units`` (column name to unit; a column left out has none), imported
    at ``imported``. The caller has checked the units against the table."""
    return DataFile(
        name,
        tuple(
            DataColumn(
                column.name,
                units.get(column.name),
                column.type,
                _largest(column),
                _evenly_rising(column),
            )
            for column in table.columns
        ),
        hashlib.sha256(raw).hexdigest(),
        format=table.format,
        sheet=table.sheet,
        size=len(raw),
        rows=table.records,
        imported=imported,
        encoding=table.encoding,
        delimiter=table.delimiter,
    )


#: Why a column cannot be read from a file's bytes now (``read_column``): ``options``, an
#: encoding or delimiter the index records that is not one of the lists; ``unreadable``,
#: bytes the reader refuses; ``stopped``, the reader's process stopped at a limit or by a
#: signal (#561), or a decoder that failed on them (#684); ``busy``, nothing read, since
#: too many other files are (#655); ``absent``, no column of that name; ``not_numbers``, a
#: column that does not hold numbers. The caller gives each its code and place.
ColumnProblemKind = Literal["options", "unreadable", "stopped", "busy", "absent", "not_numbers"]


@dataclass(frozen=True)
class ColumnProblem:
    """A column that ``read_column`` cannot give: its kind, and a message and hint for the
    issue the caller makes of it. The message is a sentence's end, for the caller to put
    after where the column is named ("In <place>, ...")."""

    kind: ColumnProblemKind
    message: str
    hint: str


Values = numpy.ndarray[Any, numpy.dtype[numpy.float64]]


def read_column(entry: DataFile, raw: bytes, name: str) -> Values | ColumnProblem:
    """The numbers of the column ``name`` of ``raw``, or the ``ColumnProblem`` that stops it
    (``columns_of``)."""
    return columns_of(entry, raw, [name])[name]


def columns_of(
    entry: DataFile, raw: bytes, names: Sequence[str]
) -> dict[str, Values | ColumnProblem]:
    """The numbers of each column of ``names`` of ``raw``, the bytes of the file ``entry``
    lists, read once (``table_of``); or the ``ColumnProblem`` that stops it."""
    table = table_of(entry, raw)
    if isinstance(table, ColumnProblem):
        return dict.fromkeys(names, table)
    return {name: _numbers(entry, table, name) for name in names}


def table_of(entry: DataFile, raw: bytes) -> Table | ColumnProblem:
    """``raw``, the bytes of the file ``entry`` lists, read as the entry records (a CSV's
    encoding and delimiter, UTF-8 and a comma when none are recorded; a workbook's worksheet);
    or the ``ColumnProblem`` that stops it. The one way a file already imported is read (#260;
    review of PR #484: the same bytes read at another delimiter can lack the column the index
    lists): never an exception for any bytes or entry."""
    unlisted = entry.unlisted()
    if unlisted is not None:
        return ColumnProblem("options", unlisted.message, unlisted.hint)
    encoding, delimiter = entry.read_with()
    sheet = entry.sheet if entry.format == "xlsx" else None  # the worksheet imported (#260)
    try:
        return read_table(raw, entry.format, encoding=encoding, delimiter=delimiter, sheet=sheet)
    except UnknownSheet:  # only an edited index names one (review of PR #489)
        return ColumnProblem(
            "unreadable",
            f"the column index records the worksheet '{entry.sheet}' for '{entry.name}', "
            "which the workbook does not have.",
            "Import the file again, choosing one of its worksheets.",
        )
    except UnreadableData as unreadable:
        kind: ColumnProblemKind = "unreadable"
        if isinstance(unreadable, BusyReader):
            kind = "busy"
        elif isinstance(unreadable, (StoppedReader, FailedReader)):
            kind = "stopped"
        return ColumnProblem(kind, _end(unreadable.message), unreadable.hint)


def _numbers(entry: DataFile, table: Table, name: str) -> Values | ColumnProblem:
    """The numbers of the column ``name`` of ``table``, read from the file ``entry`` lists."""
    found = next((column for column in table.columns if column.name == name), None)
    again = "Import the file again, then use the column."
    if found is None:
        return ColumnProblem(
            "absent", f"the file '{entry.name}' read now has no column '{name}'.", again
        )
    if found.type != "number":
        return ColumnProblem(
            "not_numbers", f"the column '{name}' of '{entry.name}' does not hold numbers.", again
        )
    return found.values


def _end(message: str) -> str:
    """``message`` with a lower-case first letter, to follow "In <place>, "."""
    return message[:1].lower() + message[1:]


def _largest(column: ColumnValues) -> float | None:
    """The largest absolute value of a ``number`` column; ``None`` for another type."""
    if column.type != "number":
        return None
    return float(numpy.max(numpy.abs(column.values)))


def _evenly_rising(column: ColumnValues) -> bool | None:
    """Whether a ``number`` column holds three or more whole numbers, each above the one
    before it by the same step, as a row number or an id does (#694)."""
    if column.type != "number":
        return None
    if column.values.size < 3:  # any two numbers are evenly apart
        return False
    with numpy.errstate(over="ignore"):  # a step beyond the largest float is infinite
        steps = numpy.diff(column.values)
    whole = numpy.all(column.values == numpy.floor(column.values))
    return bool(whole and 0 < steps[0] < numpy.inf and numpy.all(steps == steps[0]))


def fits_in_seconds(value: float, unit: str) -> bool:
    """Whether ``value`` in ``unit`` is a finite number of seconds: the check an inline
    quantity goes through (spec 1 "Quantities": ``"1e308 min"`` is E141), so a column of
    finite values cannot become an infinite time (Codex on PR #37)."""
    try:
        parse_quantity(f"{float(value)!r} {unit}", Dimension.TIME)
    except QuantityError:
        return False
    return True


def index_bytes(files: Iterable[DataFile]) -> bytes:
    """The bytes of ``data/index.json`` listing ``files`` in the order given."""
    return encode_json(
        {"index_version": INDEX_VERSION, "files": [entry.as_dict() for entry in files]}
    )


def read_data_index(folder: Path) -> DataIndex:
    """The column index of the ``data/`` folder ``folder``: ``data/index.json`` read by the
    strict reader. A folder without one has nothing imported. One that cannot be used is logged
    and has its ``problem``: no files, or, for one that a later version wrote with fields this
    one does not know, the files as this one knows them."""
    path = folder / INDEX_FILE
    problem: Literal["unread", "damaged", "newer"]
    try:
        document = read_json_file(path, MAX_INDEX_BYTES)
        known, newer = _without_new_fields(document)
        files = _files(known)
        return DataIndex(folder, {each.name: each for each in files}, "newer" if newer else None)
    except FileNotFoundError:
        return DataIndex(folder)
    except OSError:
        problem = "unread"
    except _NewerIndex:
        problem = "newer"
    except ValueError:  # the strict reader's refusal is a ValueError
        problem = "damaged"
    _log.warning("The column index %s cannot be used (%s).", path, problem)
    return DataIndex(folder, problem=problem)


_ENTRY_KEYS = {"name", "format", "sheet", "size", "sha256", "imported", "rows", "columns"}
# Written since the encodings were recorded (M21, #260); an older entry lacks them.
_CSV_KEYS = {"encoding", "delimiter"}
_COLUMN_KEYS = {"name", "type", "unit", "largest"}
# Written since #694 (M23i); an older column lacks it.
_ID_KEYS = {"evenly_rising"}


class _NewerIndex(ValueError):
    """An index of a later ``index_version``."""


def _without_new_fields(document: object) -> tuple[object, bool]:
    """``document`` without the fields this version does not know, and whether it had any."""
    if not isinstance(document, dict):
        return document, False
    if whole_in(document.get("index_version"), INDEX_VERSION + 1, MAX_WHOLE) is not None:
        raise _NewerIndex
    dropped = False

    def known(item: object, keys: set[str]) -> object:
        nonlocal dropped
        if not isinstance(item, dict):
            return item
        dropped = dropped or not set(item) <= keys
        return {key: value for key, value in item.items() if key in keys}

    kept = known(document, {"index_version", "files"})
    assert isinstance(kept, dict)
    if isinstance(kept.get("files"), list):
        files = [known(entry, _ENTRY_KEYS | _CSV_KEYS) for entry in kept["files"]]
        for entry in files:
            if isinstance(entry, dict) and isinstance(entry.get("columns"), list):
                entry["columns"] = [known(c, _COLUMN_KEYS | _ID_KEYS) for c in entry["columns"]]
        kept["files"] = files
    return kept, dropped


def _files(document: object) -> list[DataFile]:
    """The entries of an index document; ``ValueError`` for any other layout."""
    if not isinstance(document, dict) or set(document) != {"index_version", "files"}:
        raise ValueError("not an index")
    if whole_in(document["index_version"], INDEX_VERSION, INDEX_VERSION) is None:
        raise ValueError("another index version")
    entries = document["files"]
    if not isinstance(entries, list):
        raise ValueError("no list of files")
    files = [_entry(entry) for entry in entries]
    folded = {entry.name.casefold() for entry in files}
    if len(folded) != len(files):  # two entries for one file (also on Windows)
        raise ValueError("a file listed twice")
    return files


def _entry(entry: object) -> DataFile:
    if not isinstance(entry, dict) or not _ENTRY_KEYS <= set(entry) <= _ENTRY_KEYS | _CSV_KEYS:
        raise ValueError("not a file entry")
    name, form, sheet = entry["name"], entry["format"], entry["sheet"]
    encoding, delimiter = entry.get("encoding"), entry.get("delimiter")
    if not all(
        item is None or (form == "csv" and isinstance(item, str)) for item in (encoding, delimiter)
    ):
        raise ValueError("not an encoding or delimiter")
    if not isinstance(name, str) or file_name_problem(name) is not None:
        raise ValueError("not a file name")
    if form not in FORMATS:
        raise ValueError("not a format")
    if not (isinstance(sheet, str) if form == "xlsx" else sheet is None):
        raise ValueError("not a sheet")
    size = whole_in(entry["size"], 0, MAX_WHOLE)
    rows = whole_in(entry["rows"], 0, MAX_WHOLE)
    sha256, imported, columns = entry["sha256"], entry["imported"], entry["columns"]
    if size is None or rows is None or not isinstance(imported, str):
        raise ValueError("not a size, record count or time")
    if not isinstance(sha256, str) or _SHA256.fullmatch(sha256) is None:
        raise ValueError("not a SHA-256")
    if not isinstance(columns, list):
        raise ValueError("no list of columns")
    read = tuple(_column(column) for column in columns)
    if len({column.name for column in read}) != len(read):
        raise ValueError("a column named twice")
    return DataFile(name, read, sha256, form, sheet, size, rows, imported, encoding, delimiter)


def _column(column: object) -> DataColumn:
    if not isinstance(column, dict) or not (_COLUMN_KEYS <= set(column) <= _COLUMN_KEYS | _ID_KEYS):
        raise ValueError("not a column")
    name, kind, unit, largest = column["name"], column["type"], column["unit"], column["largest"]
    if not isinstance(name, str) or not name:
        raise ValueError("not a column name")
    if kind not in COLUMN_TYPES:
        raise ValueError("not a column type")
    if unit is not None and (kind != "number" or unit not in time_units()):
        raise ValueError("not a unit")
    if kind == "number":
        largest = real_in(largest, 0.0, sys.float_info.max)
        if largest is None:
            raise ValueError("not a largest value")
    elif largest is not None:
        raise ValueError("a largest value for a column without numbers")
    evenly_rising = column.get("evenly_rising")
    if evenly_rising is not None and (kind != "number" or not isinstance(evenly_rising, bool)):
        raise ValueError("not whether the column rises evenly")
    return DataColumn(name, unit, kind, largest, evenly_rising)


# A project with nothing imported: every data reference is E162.
EMPTY_DATA_INDEX = DataIndex()
