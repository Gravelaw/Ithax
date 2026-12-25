"""Reading an imported data file: CSV, Excel or Parquet bytes into columns (spec 3 "Endpoints", the
data notes; AKS-113; research note ``docs/research/spec-3-distribution-fit.md``).

``file_name_problem(name)`` says why a file name cannot be used in ``data/``, or ``None``.
``read_table(raw, format)`` reads the bytes of a ``csv``, ``xlsx`` or ``parquet`` file into a
``Table``:
the first row names the columns, each later row is a record, and each column has a type
(``number``, ``text`` or ``empty``), its numbers in row order (float64) and the first
records as a preview. Every problem with the content raises ``UnreadableData`` (spec 1
E189) with a message and a hint; an exception from the CSV reader or from openpyxl never
leaves this module, and its text is never shown (guide "Conventions", Errors). A workbook
and a Parquet file are read in a child process (``read_bounded``; #561), a CSV in this one,
one at a time (``own_turn``; #655).

The rules, in brief (spec 3 has them in full):

- **CSV**: UTF-8 with or without a byte order mark, comma separated, ``"`` quotes.
- **Excel**: ``.xlsx`` read with openpyxl in read-only mode, formulas by their saved
  values, from the first worksheet, at most ``MAX_UNPACKED_BYTES`` unpacked. defusedxml is a
  dependency, so openpyxl refuses entity declarations whatever Expat the Python has.
- **Parquet** (#117, D6): read with pyarrow, its record and cell counts checked from the
  footer before any data, and what it decodes to counted against ``MAX_UNPACKED_BYTES``
  by ``_DecodeBudget`` (the footer's uncompressed sizes first, then each batch's size as
  cells before they are made); integer, float and decimal columns are numbers (a null is empty,
  NaN and infinities refused), strings are cells as in a CSV, booleans, dates, times and
  timestamps text as an Excel file's are; any other type (a list, a struct, a map, bytes)
  refuses the file at its column. The column names are the header.
- **Header**: each name stripped, non-empty, not a number, at most ``MAX_COLUMN_NAME``
  characters, unlike the others. Trailing empty header cells of a workbook are not columns.
- **Records**: a row whose cells are all empty is skipped; a shorter row has empty cells
  at its end; a non-empty cell beyond the header is refused. At most ``MAX_RECORDS``
  records and ``MAX_CELLS`` cells; in a workbook the same limits bound the rows and cells
  the reader hands over, empty ones included, a cell holds at most ``MAX_CELL_TEXT``
  characters, and the cells' text, a shared string once for every cell that names it, at
  most ``MAX_UNPACKED_BYTES`` characters (#562).
- **Cells**: a number is finite (in a CSV, text in spec 1's number grammar once stripped,
  the same in an Excel text cell); empty is empty or only spaces; anything else is text,
  an Excel date written in ISO 8601 and a boolean as ``TRUE`` or ``FALSE``.
"""

from __future__ import annotations

import csv
import dataclasses
import errno
import io
import logging
import re
import sys
import unicodedata
import zipfile
from array import array
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from typing import TYPE_CHECKING, Any, ClassVar, Literal, Protocol, TypeAlias

import numpy
import pyarrow as pa
import pyarrow.compute as pc

from ithax.model.bounded_child import ChildFailed, ChildLimits, own_turn, run_child
from ithax.strict_json import is_number, is_unicode, is_whole, json_text, read_json, real_in

if TYPE_CHECKING:
    import pyarrow.parquet as pq

__all__ = [
    "COLUMN_TYPES",
    "DELIMITERS",
    "ENCODINGS",
    "FORMATS",
    "MAX_CELLS",
    "MAX_COLUMN_NAME",
    "MAX_FILE_BYTES",
    "MAX_NAME_BYTES",
    "MAX_NAME_LENGTH",
    "MAX_RECORDS",
    "MAX_UNPACKED_BYTES",
    "PREVIEW_CELLS",
    "PREVIEW_RECORDS",
    "PREVIEW_TEXT_BYTES",
    "REFUSALS",
    "Cell",
    "ColumnType",
    "ColumnValues",
    "FailedReader",
    "StoppedReader",
    "Table",
    "UnknownSheet",
    "UnreadableData",
    "cut_preview",
    "decode_text",
    "file_format",
    "file_name_problem",
    "normal_file_name",
    "read_bounded",
    "read_here",
    "read_table",
]

_log = logging.getLogger(__name__)

ColumnType: TypeAlias = Literal["number", "text", "empty"]
#: A column's types, as the column index writes them.
COLUMN_TYPES: tuple[ColumnType, ...] = ("number", "text", "empty")
#: A preview cell: a number, text, or ``None`` for an empty cell.
Cell: TypeAlias = float | str | None

#: The formats an imported file may have, by its name's extension.
FORMATS = ("csv", "xlsx", "parquet")

#: The largest file that may be imported (spec 3, AKS-113).
MAX_FILE_BYTES = 64 * 2**20
#: The most an ``.xlsx`` may unpack to.
MAX_UNPACKED_BYTES = 512 * 2**20
#: The most records (rows after the header) and cells a file may hold.
MAX_RECORDS = 1_048_576
MAX_CELLS = 10_000_000
#: The most characters a workbook's cell may hold: Excel's own limit.
MAX_CELL_TEXT = 32_767
#: The most sheets a workbook may have: each is opened, however little it holds.
MAX_SHEETS = 10_000
#: The longest file name and column name.
MAX_NAME_LENGTH = 100
#: The most UTF-8 bytes a file name may take: a file system takes 255, and a name leaves
#: room for what is appended to it (review of PR #480).
MAX_NAME_BYTES = 200
MAX_COLUMN_NAME = 200
#: How many records the preview holds.
PREVIEW_RECORDS = 10

# Spec 1's number grammar (the JSON number), as in a quantity.
# Possessive (``*+``, ``++``): a long text of digits that is no number is given up at once, not
# after going back through every digit (#562).
_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*+)(?:\.[0-9]++)?(?:[eE][+-]?[0-9]++)?")
# Besides letters, marks and numbers of any script, the characters a file name may hold (#260).
_NAME_MARKS = frozenset(" ._-")
# The Unicode categories a name's own characters come from: letters, marks, numbers.
_NAME_CATEGORIES = ("L", "M", "N")
_EXTENSIONS = (".csv", ".xlsx", ".parquet")
_DEVICE = re.compile(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])", re.IGNORECASE)
_FLOAT_MAX = sys.float_info.max


class UnreadableData(Exception):
    """An imported file whose content cannot be used: spec 1 E189 with a message and a
    hint, for the service to turn into an issue; for a workbook of more than one worksheet,
    ``sheets``, all of their names in order, which the message lists at most 20 of (review
    of PR #489)."""

    code: ClassVar[str] = "E189"

    def __init__(self, message: str, hint: str, sheets: tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint
        self.sheets = sheets


class UnknownSheet(UnreadableData):
    """A worksheet asked for by name that the workbook does not have: the request's fault,
    so the service gives it as E184 at ``/sheet`` (#260)."""


class FailedReader(UnreadableData):
    """The file's decoder failed for a cause that is not known: the file is damaged, or the
    decoder ran out of memory. Of bytes that were read once, it is the second (PR #676)."""


class StoppedReader(UnreadableData):
    """The process that read the file gave no table and no refusal of its content: it was
    stopped at its time or memory limit, ended by a signal, did not answer as agreed, or
    could not start."""


class BusyReader(UnreadableData):
    """The file was not read: as many files as may be read at once are, and its turn did not
    come (#655)."""


@dataclass(frozen=True)
class ColumnValues:
    """One column of a file read: its name, its type and its numbers in row order (empty
    cells left out; empty unless the type is ``number``)."""

    name: str
    type: ColumnType
    values: numpy.ndarray[Any, numpy.dtype[numpy.float64]] = field(compare=False)


@dataclass(frozen=True)
class Table:
    """A file read: its format, the worksheet read (``None`` for a CSV or a Parquet file),
    its columns, the number of records and the first records as a preview; for a CSV, the
    encoding and the delimiter it was read with (``None`` for a workbook or a Parquet file;
    #260); for a workbook, the names of all its worksheets in order, so another can be
    chosen (empty for a CSV or a Parquet file). ``rows`` numbers the preview's records as the
    file does, a row whose cells are all empty counted, the header's among them; a Parquet
    file has none. ``first`` is the number of the row that data may start on, after the header."""

    format: str
    sheet: str | None
    columns: tuple[ColumnValues, ...]
    records: int
    preview: tuple[tuple[Cell, ...], ...]
    encoding: str | None = None
    delimiter: str | None = None
    sheets: tuple[str, ...] = ()
    rows: tuple[int, ...] = ()
    first: int = 1


def normal_file_name(name: str) -> str:
    """``name`` composed (Unicode NFC), the form a name is stored and compared in: macOS
    hands over ``e`` + U+0301 where Windows and Linux keep ``é`` (#260, M6-54)."""
    return unicodedata.normalize("NFC", name)


def _name_character(char: str) -> bool:
    """Whether ``char`` is a letter, a mark or a number of any script."""
    return unicodedata.category(char)[0] in _NAME_CATEGORIES


def file_name_problem(name: str) -> str | None:
    """Why ``name`` cannot be the name of an imported file in ``data/``, or ``None``.

    The name is taken as it is, never as a path, and judged composed (``normal_file_name``):
    1 to ``MAX_NAME_LENGTH`` characters of letters, marks and numbers of any script (Unicode
    categories L*, M*, N*: combining marks, which NFC does not compose, are part of Hindi,
    Thai or Arabic words), space, ``.``, ``_`` and ``-``, a letter or number first, ending in
    ``.csv``, ``.xlsx`` or ``.parquet`` in any case, and not a Windows device name before its
    first ``.`` (``con.csv`` names the console there). No control, format or other space
    character can be part of one.
    """
    if not name:
        return "The file has no name."
    if not is_unicode(name):  # first: every later check may encode it (#480)
        return "The file name is not valid Unicode text, so it cannot be used."
    name = normal_file_name(name)
    if len(name) > MAX_NAME_LENGTH:
        return (
            f"The file name is {len(name):,} characters long; at most {MAX_NAME_LENGTH} are taken."
        )
    size = len(name.encode("utf-8"))
    if size > MAX_NAME_BYTES:
        return (
            f"The file name is {size:,} bytes in UTF-8; at most {MAX_NAME_BYTES:,} bytes are "
            "taken, so a name in a script of three-byte letters is shorter."
        )
    allowed = all(_name_character(char) or char in _NAME_MARKS for char in name)
    first = unicodedata.category(name[0])[0] in ("L", "N")
    if not (allowed and first and name.casefold().endswith(_EXTENSIONS)):
        return (
            f"The file name '{name}' cannot be used: a name is letters, digits, spaces, "
            "'.', '_' and '-', starts with a letter or a digit and ends in .csv, .xlsx or .parquet."
        )
    if _DEVICE.fullmatch(name.split(".", 1)[0]) is not None:
        return f"The file name '{name}' names a device on Windows, so it cannot be used."
    return None


def file_format(name: str) -> str:
    """The format of a file whose name ``file_name_problem`` accepts: ``csv``, ``xlsx`` or
    ``parquet``."""
    return name.rsplit(".", 1)[1].lower()


def read_table(
    raw: bytes,
    format: str,
    *,
    encoding: str | None = None,
    delimiter: str | None = None,
    sheet: str | None = None,
    preview: int = PREVIEW_RECORDS,
) -> Table:
    """The bytes ``raw`` of a ``csv``, ``xlsx`` or ``parquet`` file, read. ``UnreadableData`` when
    their content cannot be used; ``ValueError`` for another format, an ``encoding`` or
    ``delimiter`` outside ``ENCODINGS`` and ``DELIMITERS``, or a ``sheet`` for a CSV (a
    programming error: the service checks a request's choice first). A CSV's text is
    decoded as ``decode_text`` says and split at ``delimiter``, or at the one
    ``csv.Sniffer`` finds among the four. A workbook is read from the worksheet named
    ``sheet``, or its first; ``UnknownSheet`` when it has no worksheet of that name. The table's
    preview holds the first ``preview`` records. The read
    may wait for its turn, so never in a hold (#655): ``BusyReader`` when it does not come."""
    if format not in FORMATS:
        raise ValueError(f"no reader for the format {format!r}")
    if sheet is not None and format != "xlsx":
        raise ValueError("only a workbook has worksheets")
    if encoding is not None and encoding not in ENCODINGS:
        raise ValueError(f"no reader for the encoding {encoding!r}")
    if delimiter is not None and delimiter not in DELIMITERS:
        raise ValueError(f"no reader for the delimiter {delimiter!r}")
    if len(raw) > MAX_FILE_BYTES:
        raise UnreadableData(
            f"The file is {len(raw):,} bytes; at most 64 MiB ({MAX_FILE_BYTES:,} bytes) is taken.",
            "Import a smaller file, such as only the rows and columns the model needs.",
        )
    if format == "csv":
        try:
            with own_turn():
                return _read_csv(raw, encoding, delimiter, preview)
        except ChildFailed as failed:  # its turn did not come
            raise _busy(format, failed) from None
    return read_bounded(raw, format, sheet, preview=preview)


#: What running out of memory raises while pyarrow decodes: never "cannot be read" (fourth
#: review of PR #539); the child answers it as its memory refusal.
OUT_OF_MEMORY: tuple[type[BaseException], ...] = (MemoryError, pa.ArrowMemoryError)


#: The ``code`` of an XML parser's exception for running out of memory, by its module: lxml's
#: (libxml2 ``XML_ERR_NO_MEMORY``), which openpyxl uses when it is installed, and Expat's.
_PARSER_NO_MEMORY: Mapping[str, int] = {"lxml.etree": 2, "xml.etree.ElementTree": 1}


def _reader_first(error: Exception) -> None:
    """Raises when ``error``, from a decoder, is the reader's own end and not the file's fault;
    called before a file is said to be damaged (review of PR #676). ``MemoryError`` for running
    out of memory: of that kind, ``ENOMEM`` from the system, or an XML parser's own code for
    it, anywhere in its chain. A module that could not be loaded, or an error inside Python
    itself, either of which too little memory can cause, is raised as it is and ends the
    child."""
    found: BaseException | None = error
    while found is not None:  # bound: the exception's chain
        no_room = isinstance(found, OSError) and found.errno == errno.ENOMEM
        parser = _PARSER_NO_MEMORY.get(type(found).__module__)
        no_room = no_room or (parser is not None and getattr(found, "code", None) == parser)
        if no_room or isinstance(found, OUT_OF_MEMORY):
            raise MemoryError from None
        if isinstance(found, ImportError | SystemError):
            raise found
        found = found.__cause__ or found.__context__


# --- the process that reads a workbook or a Parquet file -----------------------------------


#: The bounds of the child process that reads a workbook or a Parquet file
#: (``ithax.model.data_child``, run by ``bounded_child.run_child``): nothing in either is
#: decoded in the service's own process. Measured for Parquet in
#: `docs/decisions/2026-12-15-parquet-in-a-child-process.md` and for a workbook in
#: `docs/decisions/2026-12-23-xlsx-in-the-data-child.md`.
READER_MEMORY_BYTES = 4 * 2**30
READER_SECONDS = 300.0
#: The most the child's JSON line may take: names, types and the cut preview.
ANSWER_LINE_BYTES = 16 * 2**20


def reader_request(
    raw: bytes,
    format: str,
    sheet: str | None,
    decoded_bytes: int,
    preview: int = PREVIEW_RECORDS,
) -> bytes:
    """What ``ithax.model.data_child`` reads on standard input: a JSON line, then the file. A
    worksheet's name is text the user supplies, so it is not an argument: one can read as an
    option, hold a NUL or be longer than the system takes (review of PR #676)."""
    asked = {"format": format, "sheet": sheet, "decoded": decoded_bytes, "preview": preview}
    return json_text(asked, ascii_only=True, compact=True).encode() + b"\n" + raw


def read_bounded(
    raw: bytes,
    format: str,
    sheet: str | None = None,
    *,
    memory_bytes: int = READER_MEMORY_BYTES,
    seconds: float = READER_SECONDS,
    decoded_bytes: int | None = None,
    preview: int = PREVIEW_RECORDS,
) -> Table:
    """``raw`` read as ``xlsx`` or ``parquet`` in a child process within its limits; what a
    Parquet file decodes to is capped at ``decoded_bytes`` (``MAX_UNPACKED_BYTES`` by
    default). A damaged file can abort the decoder, or make it take gigabytes or minutes: any
    end of the child but its answer is ``StoppedReader``, and the service goes on."""
    decoded = MAX_UNPACKED_BYTES if decoded_bytes is None else decoded_bytes
    # The answer is its line, then at most ``MAX_CELLS`` float64 values.
    limits = ChildLimits(memory_bytes, seconds, ANSWER_LINE_BYTES + 8 * MAX_CELLS)
    request = reader_request(raw, format, sheet, decoded, preview)
    try:
        answer = run_child("ithax.model.data_child", [], request, limits)
    except ChildFailed as failed:
        if failed.reason == "busy":
            raise _busy(format, failed) from None
        _log.info("The %s reader gave no answer (%s): %s", format, failed.reason, failed.details)
        if failed.reason == "start":  # nothing was read, so nothing is said of the file (#699)
            raise StoppedReader(
                "The file was not read: Ithax could not start the process that reads it.",
                "Close other programs and try again; if that does not help, restart Ithax.",
            ) from None
        if failed.reason == "time":
            raise StoppedReader(
                f"The file took more than {seconds:g} s to read.",
                "Import a smaller file, such as only the rows and columns the model needs.",
            ) from None
        raise _stopped(format) from None
    return _child_table(answer, format)


def _busy(format: str, failed: ChildFailed) -> BusyReader:
    """The refusal of a file whose turn did not come: nothing was read (#655)."""
    _log.info("A %s file was not read (busy): %s", format, failed.details)
    return BusyReader(
        "The file was not read: Ithax is still reading other files.",
        "Try again when they are done.",
    )


def _failed(format: str) -> FailedReader:
    """The refusal of a file whose decoder failed: a damaged file and too little memory can
    look the same, so it says both (reviews of PR #676). A cause that is known has its own
    words: ``_unopenable``, ``_not_parquet``, and the child's memory refusal."""
    kind = "an Excel workbook (.xlsx)" if format == "xlsx" else "Parquet"
    return FailedReader(
        f"The file cannot be read as {kind}: it is damaged, or it needs more memory than Ithax "
        "allows.",
        "Save the file again in the program it came from. If that does not help, import a "
        "smaller file, such as only the rows and columns the model needs.",
    )


def _stopped(format: str) -> StoppedReader:
    words = _failed(format)
    return StoppedReader(words.message, words.hint)


def _child_table(answer: bytes, format: str) -> Table:
    """The table the child wrote (``data_child``: a JSON line, then each number column's
    values as little-endian float64), or its refusal raised; ``StoppedReader`` for anything
    else."""
    head, _, rest = answer.partition(b"\n")
    try:
        assert len(head) <= ANSWER_LINE_BYTES
        found = read_json(head)
        assert isinstance(found, dict)
        if set(found) == {"refused"}:
            raise _refusal(found["refused"])
        records = found["records"]
        assert is_whole(records) and records >= 0
        columns: list[ColumnValues] = []
        at = 0
        for column in found["columns"]:
            count = column["numbers"]
            assert column["type"] in COLUMN_TYPES and is_whole(count) and count >= 0
            values = numpy.frombuffer(rest, dtype="<f8", count=count, offset=at).astype(
                numpy.float64
            )
            at += 8 * count
            columns.append(ColumnValues(str(column["name"]), column["type"], values))
        assert at == len(rest)
        first = tuple(tuple(row) for row in found["preview"])
        rows, start = tuple(found["rows"]), found["first"]
        assert len(rows) == len(first) and all(is_whole(row) for row in (start, *rows))
        sheet = found.get("sheet")
        assert sheet is None or isinstance(sheet, str)
        sheets = _names(found.get("sheets", []))
    except UnreadableData:
        raise
    except Exception:  # an answer that is not the child's protocol
        _log.warning("The %s reader's answer could not be read.", format, exc_info=True)
        raise _stopped(format) from None
    read = Table(format, sheet, tuple(columns), records, first, sheets=sheets, rows=rows)
    return dataclasses.replace(read, first=start)


def _names(found: object) -> tuple[str, ...]:
    assert isinstance(found, list) and all(isinstance(name, str) for name in found)
    return tuple(found)


#: What a refusal the child sends is, by its ``kind``.
REFUSALS: Mapping[str, type[UnreadableData]] = {
    "content": UnreadableData,
    "failed": FailedReader,
    "sheet": UnknownSheet,
    "stopped": StoppedReader,
}


def _refusal(found: Mapping[str, object]) -> UnreadableData:
    message, hint, kind = found["message"], found["hint"], found["kind"]
    assert isinstance(message, str) and isinstance(hint, str) and isinstance(kind, str)
    return REFUSALS[kind](message, hint, _names(found["sheets"]))


def read_here(
    raw: bytes,
    format: str,
    sheet: str | None = None,
    decoded_bytes: int | None = None,
    preview: int = PREVIEW_RECORDS,
) -> Table:
    """``raw`` read as ``xlsx`` or ``parquet`` in this process: what ``ithax.model.data_child``
    runs, and never the service itself (``read_bounded``). ``MemoryError`` when the process's
    memory limit is reached."""
    if format == "xlsx":
        return _read_xlsx(raw, sheet, preview)
    return read_parquet_here(raw, decoded_bytes, preview)


# --- building the table ------------------------------------------------------------------


class _Builder:
    """Collects the records of a file as they are read."""

    def __init__(self, names: Sequence[str], preview: int, first: int = 1) -> None:
        self.kept = preview
        self.first = first
        self.names = tuple(names)
        self.numbers = [array("d") for _ in names]
        self.texts = [False] * len(names)
        self.records = 0
        self.preview: list[tuple[Cell, ...]] = []
        self.rows: list[int] = []

    def add(self, row: Sequence[Cell], line: int) -> None:
        width = len(self.names)
        if any(cell is not None for cell in row[width:]):
            raise UnreadableData(
                f"Row {line} has more cells than the header row names ({width}).",
                "Give every column a name in the first row, or remove the extra cells.",
            )
        cells = tuple(row[:width]) + (None,) * (width - len(row))
        if all(cell is None for cell in cells):
            return
        self.records += 1
        if self.records > MAX_RECORDS:
            raise UnreadableData(
                f"The file has more than {MAX_RECORDS:,} records.",
                "Import a smaller file, such as only the rows the model needs.",
            )
        if self.records * width > MAX_CELLS:
            raise UnreadableData(
                f"The file has more than {MAX_CELLS:,} cells.",
                "Import a smaller file, such as only the columns the model needs.",
            )
        for index, cell in enumerate(cells):
            if isinstance(cell, float):
                self.numbers[index].append(cell)
            elif cell is not None:
                self.texts[index] = True
        if len(self.preview) < self.kept:
            self.preview.append(cells)
            self.rows.append(line)

    def table(self, format: str, sheet: str | None) -> Table:
        columns = []
        for name, numbers, text in zip(self.names, self.numbers, self.texts, strict=True):
            kind: ColumnType = "text" if text else "number" if numbers else "empty"
            values = numbers if kind == "number" else array("d")
            columns.append(ColumnValues(name, kind, numpy.array(values, dtype=numpy.float64)))
        preview, rows = tuple(self.preview), tuple(self.rows)
        first = self.first
        return Table(format, sheet, tuple(columns), self.records, preview, rows=rows, first=first)


@dataclass(frozen=True)
class _HeaderWords:
    """How the header's problems are said: of a first row (CSV, Excel), or of the column
    names a file's schema holds (Parquet; review of PR #539). ``{number}`` and ``{name}``
    are filled in."""

    empty: tuple[str, str]
    number: tuple[str, str]
    shorten: str
    twice: tuple[str, str]
    none: tuple[str, str]


_FIRST_ROW = _HeaderWords(
    empty=(
        "Column {number} of the first row is empty; the first row must name every column.",
        "Write a name in the first row above every column.",
    ),
    number=(
        "Column {number} of the first row is a number; the first row must hold the column names.",
        "Add a first row that names each column, such as 'minutes between arrivals'.",
    ),
    shorten="Shorten the column names in the first row.",
    twice=("The first row names the column '{name}' twice.", "Give every column its own name."),
    none=(
        "The file has no header row: its first row must name the columns.",
        "Add a first row that names each column.",
    ),
)

_SCHEMA_NAMES = _HeaderWords(
    empty=(
        "Column {number} has no name; every column must have one.",
        "Name every column when the file is written.",
    ),
    number=(
        "The name of column {number} is a number; a column's name must be text.",
        "Name each column when the file is written, such as 'minutes between arrivals'.",
    ),
    shorten="Shorten the column names when the file is written.",
    twice=("Two columns are named '{name}'.", "Give every column its own name."),
    none=("The file has no columns.", "Write the table with at least one named column."),
)


def _header(cells: Sequence[object], words: _HeaderWords = _FIRST_ROW) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()  # a set: 16,384 names compared in a list take seconds (#562)
    for number, cell in enumerate(cells, start=1):
        if is_number(cell):
            raise _number_header(number, words)
        name = "" if cell is None else str(cell).strip()
        if not name:
            raise UnreadableData(words.empty[0].format(number=number), words.empty[1])
        if _NUMBER.fullmatch(name):
            raise _number_header(number, words)
        if len(name) > MAX_COLUMN_NAME:
            raise UnreadableData(
                f"The name of column {number} is {len(name):,} characters long; at most "
                f"{MAX_COLUMN_NAME:,} are taken.",
                words.shorten,
            )
        if name in seen:
            raise UnreadableData(words.twice[0].format(name=name), words.twice[1])
        seen.add(name)
        names.append(name)
    if not names:
        raise _no_header(words)
    return names


def _number_header(number: int, words: _HeaderWords = _FIRST_ROW) -> UnreadableData:
    return UnreadableData(words.number[0].format(number=number), words.number[1])


def _no_header(words: _HeaderWords = _FIRST_ROW) -> UnreadableData:
    return UnreadableData(*words.none)


def _text_cell(text: str) -> Cell:
    """A cell written as text: empty, a finite number in spec 1's grammar, or text."""
    stripped = text.strip()
    if not stripped:
        return None
    if _NUMBER.fullmatch(stripped):
        number = float(stripped)
        if numpy.isfinite(number):
            return number
    return text


# --- CSV ---------------------------------------------------------------------------------


#: The encodings a CSV may be read in, as Python's codecs name them, each read exactly
#: (docs/research/m21-data-import.md 1). UTF-16 is offered by byte order: Python's
#: ``utf-16`` without a byte order mark takes the machine's.
ENCODINGS = (
    "utf-8",
    "utf-16-le",
    "utf-16-be",
    "windows-1252",
    "iso-8859-1",
    "iso-8859-15",
    "shift_jis",
    "gb18030",
)
#: The delimiters a CSV may use: comma, semicolon, tab and bar.
DELIMITERS = (",", ";", "\t", "|")
# Byte order marks, which decide the encoding over any choice.
_MARKS = (
    (b"\xef\xbb\xbf", "utf-8"),
    (b"\xff\xfe", "utf-16-le"),
    (b"\xfe\xff", "utf-16-be"),
)
# How much of the text the delimiter is sniffed from.
_SNIFF_CHARACTERS = 65_536


def decode_text(raw: bytes, encoding: str | None) -> tuple[str, str]:
    """The text of ``raw`` and the encoding it was read in: a byte order mark decides;
    otherwise ``encoding``, or strict UTF-8 when none is chosen. ``UnreadableData`` when
    the bytes are not text in that encoding."""
    chosen = encoding or "utf-8"
    for mark, marked in _MARKS:
        if raw.startswith(mark):
            chosen, raw = marked, raw[len(mark) :]
            break
    try:
        return raw.decode(chosen), chosen
    except UnicodeDecodeError:
        if encoding is None:
            raise UnreadableData(
                "The file is not UTF-8 text, so it cannot be read without choosing its encoding.",
                "Choose the file's encoding and import it again; a CSV saved by Excel on "
                "Windows is usually Windows-1252.",
            ) from None
        raise UnreadableData(
            f"The file is not text in the encoding {chosen}.",
            "Choose another encoding, or save the file as 'CSV UTF-8' and import it again.",
        ) from None


def _sniffed(text: str) -> str:
    """The delimiter ``csv.Sniffer`` finds in the start of ``text`` among the four, or a
    comma when it finds none (a file of one column)."""
    try:
        found = csv.Sniffer().sniff(text[:_SNIFF_CHARACTERS], delimiters="".join(DELIMITERS))
    except csv.Error:
        return ","
    return found.delimiter if found.delimiter in DELIMITERS else ","


def _read_csv(raw: bytes, encoding: str | None, delimiter: str | None, preview: int) -> Table:
    text, used = decode_text(raw, encoding)
    split = delimiter if delimiter is not None else _sniffed(text)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=split, strict=True)
    try:
        rows = _csv_rows(reader)
        at, header = next(rows, (0, None))
        if header is None:
            raise _no_header()
        builder = _Builder(_header(header), preview, at + 1)
        for line, row in rows:
            builder.add([_text_cell(cell) for cell in row], line)
    except csv.Error:
        raise UnreadableData(
            f"The CSV file cannot be read near line {reader.line_num}: a quote is not "
            "closed, a field is too long, or the text is not delimited values.",
            "Check the file in a spreadsheet program and save it again as CSV.",
        ) from None
    return dataclasses.replace(builder.table("csv", None), encoding=used, delimiter=split)


def _csv_rows(reader: Iterable[list[str]]) -> Iterator[tuple[int, list[str]]]:
    """The rows of ``reader``, each with its number, counted from 1, without the lines that are
    blank before the header."""
    started = False
    for number, row in enumerate(reader, start=1):
        if not started and not any(cell.strip() for cell in row):
            continue
        started = True
        yield number, row


#: A Parquet file's or a workbook's preview, small whatever the file holds (fourth and
#: fifth reviews of PR #539): at most ``PREVIEW_CELLS`` cells (fewer records for a wide
#: file), each text cut to ``PREVIEW_CHARACTERS`` characters, or fewer so that its text
#: takes at most ``PREVIEW_TEXT_BYTES``.
PREVIEW_CELLS = 100_000
PREVIEW_CHARACTERS = 200
PREVIEW_TEXT_BYTES = 8 * 2**20
#: The most a character of a preview cell takes in the line: a control character's JSON
#: escape, ``\uXXXX`` (sixth review of PR #539; four bytes of UTF-8 otherwise).
_CHARACTER_BYTES = 6


def _cut(cell: Cell, characters: int) -> Cell:
    """A preview cell, its text cut to ``characters`` characters (the last one "…")."""
    if isinstance(cell, str) and len(cell) > characters:
        return cell[: characters - 1] + "…"
    return cell


def cut_preview(rows: Sequence[Sequence[Cell]], room: int) -> list[list[Cell]]:
    """``rows`` with their text cut so that it takes at most ``room`` bytes of JSON, or no
    records when there is no room for a character a cell."""
    texts = sum(isinstance(cell, str) for row in rows for cell in row)
    if room < 0 or not texts:
        return [list(row) for row in rows] if room >= 0 else []
    characters = min(PREVIEW_CHARACTERS, room // (_CHARACTER_BYTES * texts))
    if characters < 1:
        return []
    return [[_cut(cell, characters) for cell in row] for row in rows]


# --- Excel -------------------------------------------------------------------------------


class _Worksheet(Protocol):
    """What is used of an openpyxl worksheet."""

    @property
    def title(self) -> str: ...

    def iter_rows(self, *, values_only: bool) -> Iterable[Sequence[object]]: ...


class _Workbook(Protocol):
    """What is used of an openpyxl workbook (openpyxl ships no type information)."""

    @property
    def worksheets(self) -> Sequence[_Worksheet]: ...

    def close(self) -> None: ...


def _open_workbook(raw: bytes) -> _Workbook:
    """The workbook in ``raw``, opened read-only with saved values (openpyxl). Opening parses
    each worksheet's part up to its size, so worksheets that share a part are refused before
    one is parsed; chart sheets and links to other workbooks, which an import does not use
    and which can repeat a part the same way, are left unread (review of PR #661)."""
    from openpyxl.reader.excel import ExcelReader  # imported here: only an Excel import needs it

    reader = ExcelReader(io.BytesIO(raw), read_only=True, data_only=True, keep_links=False)
    # openpyxl looks each sheet's part up here; in its list that took sheets times parts.
    reader.valid_files = frozenset(reader.valid_files)
    read_worksheets = reader.read_worksheets

    def read_distinct_worksheets() -> None:
        parts = [part.target for _, part in reader.parser.find_sheets()]
        if len(parts) > MAX_SHEETS:
            raise UnreadableData(
                f"The workbook has {len(parts):,} sheets; at most {MAX_SHEETS} are taken.",
                "Copy the sheet with the data to a new workbook and import that.",
            )
        if len(set(parts)) != len(parts):
            raise UnreadableData(
                "Two worksheets of the workbook are the same part of the file.",
                "Open it in Excel and save it again, or save the sheet as CSV UTF-8.",
            )
        read_worksheets()

    reader.read_worksheets = read_distinct_worksheets
    reader.read_chartsheet = lambda sheet, part: None
    reader.read()
    workbook: _Workbook = reader.wb
    return workbook


def _unopenable() -> UnreadableData:
    return UnreadableData(
        "The file cannot be read as an Excel workbook (.xlsx): it is damaged, protected by a "
        "password, or another kind of file.",
        "Open it in Excel and save it as an unprotected .xlsx workbook, or save the sheet as "
        "CSV UTF-8.",
    )


def _unpacked_size(raw: bytes) -> int:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            return sum(info.file_size for info in archive.infolist())
    except Exception as error:  # a damaged list, or a version zipfile does not know (#567)
        _reader_first(error)
        raise _unopenable() from None


def _excel_cell(value: object) -> Cell:
    if value is None:
        return None
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int | float):
        # Checked before any conversion: an integer beyond a float, or an infinity, is not
        # a number a distribution can take (ithax.strict_json).
        number = real_in(value, -_FLOAT_MAX, _FLOAT_MAX)
        if number is not None:
            return number
        return repr(value) if isinstance(value, float) else "a very large number"
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    if isinstance(value, str):
        return _text_cell(value)
    return str(value)


#: How many worksheet names a refusal lists.
_SHOWN_SHEETS = 20


def _worksheet(workbook: _Workbook, name: str | None) -> _Worksheet:
    """The worksheet of ``workbook`` named ``name`` (exactly, as Excel shows it), or its
    first when ``name`` is ``None``; ``UnknownSheet`` when it has none of that name."""
    if not workbook.worksheets:
        raise UnreadableData(
            "The workbook has no worksheet.",
            "Put the data in the first worksheet of the workbook.",
        )
    if name is None:
        return workbook.worksheets[0]
    found = next((sheet for sheet in workbook.worksheets if str(sheet.title) == name), None)
    if found is None:
        raise UnknownSheet(
            f"The workbook has no worksheet of that name; it has {_listed(workbook)}.",
            "Choose one of the workbook's worksheets.",
            _titles(workbook),
        )
    return found


def _titles(workbook: _Workbook) -> tuple[str, ...]:
    """The workbook's worksheet names, in order."""
    return tuple(str(sheet.title) for sheet in workbook.worksheets)


def _listed(workbook: _Workbook) -> str:
    """The workbook's worksheet names, quoted, at most ``_SHOWN_SHEETS`` of them."""
    titles = _titles(workbook)
    listed = ", ".join(f"'{title}'" for title in titles[:_SHOWN_SHEETS])
    more = "" if len(titles) <= _SHOWN_SHEETS else f" and {len(titles) - _SHOWN_SHEETS:,} more"
    return listed + more


def _with_sheets(refused: UnreadableData, workbook: _Workbook) -> UnreadableData:
    """``refused`` naming the workbook's worksheets when it has more than one, so a workbook
    whose sheet cannot be read says which others there are to choose with ``sheet``
    (review of PR #489); the refusal as it is otherwise."""
    if isinstance(refused, UnknownSheet) or len(workbook.worksheets) < 2:
        return refused
    return type(refused)(
        f"{refused.message} The workbook's worksheets are {_listed(workbook)}; another can "
        "be read by naming it in 'sheet'.",
        refused.hint,
        _titles(workbook),
    )


def _scanned(rows: Iterable[Sequence[object]]) -> Iterator[tuple[int, Sequence[object]]]:
    """The rows of ``rows`` that hold a cell, each with its number, counted from 1. Every row
    openpyxl hands over is counted with its cells, empty or not, before it is used (#562;
    spec 3 "Service rules", What an input may cost): a worksheet of more than
    ``MAX_RECORDS`` rows after its header, or of more than ``MAX_CELLS`` cells, is refused
    once the limit is passed, not after the whole sheet is walked. A far cell makes the
    reader hand over a full-width empty row for every row before it, so an all-empty row
    is passed over at C speed, without a cell of it converted."""
    most_rows = MAX_RECORDS + 1
    scanned_cells = 0
    for number, row in enumerate(rows, start=1):
        scanned_cells += len(row)
        if number > most_rows or scanned_cells > MAX_CELLS:
            raise _overscanned(number > most_rows)
        if row.count(None) != len(row):
            yield number, row


def _overscanned(rows: bool) -> UnreadableData:
    if rows:
        return UnreadableData(
            f"The worksheet has more than {MAX_RECORDS + 1:,} rows, empty ones included.",
            "Delete the empty rows below the data, or copy only the data to a new "
            "worksheet, and import it again.",
        )
    return UnreadableData(
        f"The worksheet has more than {MAX_CELLS:,} cells, empty ones included: a cell far "
        "below or to the right of the data makes every row that long.",
        "Delete the rows and columns beyond the data, or copy only the data to a new "
        "worksheet, and import it again.",
    )


class _Cells:
    """Converts a workbook's cells, its text counted before it is looked at: the file holds a
    shared string once, however many cells name it (review of PR #661)."""

    def __init__(self) -> None:
        self.characters = 0

    def cell(self, value: object) -> Cell:
        if isinstance(value, str):
            self.characters += len(value)
            if len(value) > MAX_CELL_TEXT:
                raise UnreadableData(
                    f"A cell holds more than {MAX_CELL_TEXT:,} characters, the most Excel takes.",
                    "Shorten the text, or import only the columns the model needs.",
                )
            if self.characters > MAX_UNPACKED_BYTES:
                raise UnreadableData(
                    f"The cells hold more than {MAX_UNPACKED_BYTES:,} characters of text.",
                    "Import a smaller workbook, such as one sheet with only the columns the "
                    "model needs.",
                )
        return _excel_cell(value)

    def row(self, row: Sequence[object], width: int) -> list[Cell]:
        """The cells of ``row`` under the header's ``width`` columns; beyond them only the
        first that holds a value, so ``_Builder.add`` refuses the row for it, while empty
        ones (a styled cell far right) are passed over unconverted (#562)."""
        cells = [self.cell(cell) for cell in row[:width]]
        beyond = row[width:]
        if beyond.count(None) != len(beyond):
            held = (cell for cell in map(self.cell, beyond) if cell is not None)
            value = next(held, None)
            if value is not None:
                cells += [None] * (width - len(cells)) + [value]
        return cells


def _read_xlsx(raw: bytes, name: str | None, preview: int) -> Table:
    if _unpacked_size(raw) > MAX_UNPACKED_BYTES:
        raise UnreadableData(
            "The workbook is more than 512 MiB unpacked.",
            "Import a smaller workbook, such as one sheet with only the columns the model needs.",
        )
    try:
        workbook = _open_workbook(raw)
    except UnreadableData:
        raise
    except Exception as error:  # openpyxl raises many kinds on untrusted bytes (research note)
        _reader_first(error)
        _log.info("An Excel file could not be opened.", exc_info=True)
        raise _failed("xlsx") from None
    try:
        sheet = _worksheet(workbook, name)
        rows = _scanned(sheet.iter_rows(values_only=True))
        at, header = next(rows, (0, None))
        if header is None:
            raise _no_header()
        texts = _Cells()
        cells = list(header)
        while cells and texts.cell(cells[-1]) is None:
            cells.pop()
        builder = _Builder(_header(cells), preview, at + 1)
        width = len(builder.names)
        for line, row in rows:
            builder.add(texts.row(row, width), line)
        table = builder.table("xlsx", str(sheet.title))
        return dataclasses.replace(table, sheets=_titles(workbook))
    except UnreadableData as refused:
        raise _with_sheets(refused, workbook) from None
    except Exception as error:  # an exception while the rows are read (research note)
        _reader_first(error)
        _log.info("An Excel file could not be read.", exc_info=True)
        raise _with_sheets(_failed("xlsx"), workbook) from None
    finally:
        workbook.close()


# --- Parquet -----------------------------------------------------------------------------


def _not_parquet() -> UnreadableData:
    return UnreadableData(
        "The file cannot be read as Parquet.",
        "Save the table again as a Parquet file, or as CSV.",
    )


def _flat(kind: pa.DataType) -> bool:
    """Whether a Parquet column of type ``kind`` holds cells the import takes: numbers,
    strings, booleans, dates, times, timestamps or nulls, or a dictionary of them."""
    if pa.types.is_dictionary(kind):
        return _flat(kind.value_type)
    return any(
        test(kind)
        for test in (
            pa.types.is_integer,
            pa.types.is_floating,
            pa.types.is_decimal,
            pa.types.is_string,
            pa.types.is_large_string,
            pa.types.is_boolean,
            pa.types.is_date,
            pa.types.is_time,
            pa.types.is_timestamp,
            pa.types.is_null,
        )
    )


def _parquet_cell(value: object, name: str, record: int) -> Cell:
    """A Parquet value as a cell; a NaN or an infinity refuses the file."""
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(value, float) and not numpy.isfinite(value):
        raise UnreadableData(
            f"Column '{name}' holds {value!r} in record {record}; a number must be finite.",
            "Leave the cell empty (null) where there is no value.",
        )
    return _excel_cell(value)


def _text(kind: pa.DataType) -> bool:
    return bool(pa.types.is_string(kind) or pa.types.is_large_string(kind))


def read_parquet_here(
    raw: bytes, decoded_bytes: int | None = None, preview: int = PREVIEW_RECORDS
) -> Table:
    """``raw`` read as Parquet in this process: what ``read_here`` runs for the
    child, and never the service itself."""
    import pyarrow.parquet as pq  # imported here: only the child decodes Parquet (#561)

    if not (raw.startswith(b"PAR1") and raw.endswith(b"PAR1")):  # its mark, at both ends
        raise _not_parquet()
    try:
        schema = pq.ParquetFile(io.BytesIO(raw)).schema_arrow
        # Text is read as a dictionary, so a value repeated in many records is held once
        # until its cells are made, when `_DecodeBudget` has counted it (review of PR #539).
        texts = [column.name for column in schema if _text(column.type)]
        parquet = pq.ParquetFile(io.BytesIO(raw), read_dictionary=texts)
        records = parquet.metadata.num_rows
    except Exception as error:  # pyarrow raises many kinds on untrusted bytes
        _reader_first(error)
        _log.info("A Parquet file could not be opened.", exc_info=True)
        raise _failed("parquet") from None
    names = _header(list(schema.names), _SCHEMA_NAMES)
    # The footer's counts, checked before any data is decoded.
    if records > MAX_RECORDS:
        raise UnreadableData(
            f"The file has more than {MAX_RECORDS:,} records.",
            "Import a smaller file, such as only the rows the model needs.",
        )
    if records * len(names) > MAX_CELLS:
        raise UnreadableData(
            f"The file has more than {MAX_CELLS:,} cells.",
            "Import a smaller file, such as only the columns the model needs.",
        )
    for column in schema:
        if not _flat(column.type):
            raise UnreadableData(
                f"Column '{column.name}' holds values of the type {column.type}, which the "
                "import does not take.",
                "Keep numbers, text, booleans, dates and times in their own flat columns.",
            )
    budget = _DecodeBudget(parquet, MAX_UNPACKED_BYTES if decoded_bytes is None else decoded_bytes)
    builder = _Builder(names, preview)
    record = 0
    for batch in _parquet_batches(parquet):
        for row in zip(*budget.values(batch, names), strict=True):
            record += 1
            builder.add(
                [
                    _parquet_cell(value, name, record)
                    for value, name in zip(row, names, strict=True)
                ],
                record,
            )
    return builder.table("parquet", None)


def _too_large() -> UnreadableData:
    return UnreadableData(
        "The file decodes to more than 512 MiB.",
        "Import a smaller file, such as only the rows and columns the model needs.",
    )


class _DecodeBudget:
    """What a Parquet file's data decodes to, counted against ``MAX_UNPACKED_BYTES`` (an
    Excel workbook's limit): the one place every read goes through (two reviews of PR #539).

    - Before any data, the footer's uncompressed size of every column chunk, so a single
      cell of gigabytes is refused before it is decoded.
    - Then, batch by batch, each column's size as cells, before any is made: a dictionary
      column (text is read as one) counts its value once per record that names it, which
      is what its cells take, not what the dictionary takes.

    Making a column's cells is the one conversion: an exception from it (a date or time out
    of Python's range) is E189 naming the column.
    """

    def __init__(self, parquet: pq.ParquetFile, cap: int) -> None:
        self.cap = cap
        try:
            metadata = parquet.metadata
            stored = sum(
                max(metadata.row_group(group).column(index).total_uncompressed_size, 0)
                for group in range(metadata.num_row_groups)
                for index in range(metadata.num_columns)
            )
        except Exception as error:  # a footer whose column chunks cannot be read
            _reader_first(error)
            _log.info("A Parquet footer could not be read.", exc_info=True)
            raise _failed("parquet") from None
        if stored > cap:
            raise _too_large()
        self.used = 0

    def values(self, batch: pa.RecordBatch, names: Sequence[str]) -> list[list[object]]:
        """The batch's columns as Python values, once their size as cells is counted."""
        try:
            self.used += sum(map(_cell_bytes, batch.columns))
        except Exception as error:  # a record that names a value its dictionary lacks (#567)
            _reader_first(error)
            _log.info("A Parquet file could not be counted.", exc_info=True)
            raise _failed("parquet") from None
        if self.used > self.cap:
            raise _too_large()
        made: list[list[object]] = []
        for column, name in zip(batch.columns, names, strict=True):
            try:
                made.append(column.to_pylist())
            except Exception as error:  # a value Python cannot hold, such as a date out of range
                _reader_first(error)
                _log.info("A Parquet column could not be read.", exc_info=True)
                raise UnreadableData(
                    f"Column '{name}' holds a value that cannot be read, such as a date or "
                    "time out of range.",
                    "Save the column again with values in range, or as text.",
                ) from None
        return made


def _cell_bytes(column: pa.Array) -> int:
    """What ``column``'s cells take: a dictionary's value for every record that names it."""
    if not pa.types.is_dictionary(column.type):
        return int(column.nbytes)
    dictionary = column.dictionary
    if _text(dictionary.type):
        sizes = pc.binary_length(dictionary)
    else:
        width = max(dictionary.type.bit_width // 8, 1)
        sizes = pa.array([width] * len(dictionary), pa.int64())
    named = pc.sum(pc.take(sizes, column.indices)).as_py()
    return int(named or 0) + int(column.indices.nbytes)


#: Records decoded at a time, so the size is counted before much is held.
_PARQUET_BATCH = 1024


def _parquet_batches(parquet: pq.ParquetFile) -> Iterator[pa.RecordBatch]:
    """The file's records, a batch at a time; E189 when the data cannot be decoded."""
    batches = parquet.iter_batches(batch_size=_PARQUET_BATCH)
    while True:  # bound: the file's batches, each decoded once.
        try:
            batch = next(batches)
        except StopIteration:
            return
        except Exception as error:  # an exception while the data is decoded
            _reader_first(error)
            _log.info("A Parquet file could not be read.", exc_info=True)
            raise _failed("parquet") from None
        yield batch
