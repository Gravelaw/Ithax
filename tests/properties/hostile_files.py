"""Hostile Parquet and ``.xlsx`` files, made by code (#567): the files that broke a reader in a
review, each with the review, and how to change the bytes inside a valid file.

``CORPUS`` is every file with the reader it is for and what the refusal says, which shows that
the bound it was written for is the one that stopped it; ``test_hostile_files.py`` sends each
through the decode worker. ``Packing`` opens a file into its parts and closes it again, so that
a changed byte reaches the decoder: a byte flipped in a ``.xlsx`` as it lies on the disk fails
the archive's checksum, and most of those in a Parquet file only change a value.
"""

import io
import re
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import openpyxl
import pyarrow as pa
import pyarrow.parquet as pq
from openpyxl.xml.constants import PKG_REL_NS, SHARED_STRINGS, SHEET_MAIN_NS

MIB = 2**20

# --- a file's parts ---------------------------------------------------------------------


@dataclass(frozen=True)
class Packing:
    """``opened`` gives a valid file's parts by name; ``closed`` the file of such parts, with
    the lengths and checksums that make a reader look at them."""

    opened: Callable[[bytes], dict[str, bytes]]
    closed: Callable[[Mapping[str, bytes]], bytes]


def _members(raw: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def _zipped(members: Mapping[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, held in members.items():
            archive.writestr(name, held)
    return out.getvalue()


def _pages_and_footer(raw: bytes) -> dict[str, bytes]:
    start = len(raw) - 8 - int.from_bytes(raw[-8:-4], "little")
    return {"pages": raw[4:start], "footer": raw[start:-8]}


def _parquet_file(parts: Mapping[str, bytes]) -> bytes:
    footer = parts["footer"]
    return b"PAR1" + parts["pages"] + footer + len(footer).to_bytes(4, "little") + b"PAR1"


XLSX = Packing(_members, _zipped)
PARQUET = Packing(_pages_and_footer, _parquet_file)

# --- Parquet ----------------------------------------------------------------------------


def parquet(table: pa.Table, times: int = 1, **options: Any) -> bytes:
    """``table`` as a Parquet file, written ``times`` times over, each a row group."""
    out = io.BytesIO()
    with pq.ParquetWriter(out, table.schema, **options) as writer:
        for _ in range(times):
            writer.write_table(table)
    return out.getvalue()


#: Every value written, not named in a dictionary, and none in the footer.
_IN_FULL: dict[str, Any] = {
    "compression": "zstd",
    "use_dictionary": False,
    "write_statistics": False,
}


def aborting() -> bytes:
    """A 725-byte file whose damaged footer aborts pyarrow's C++ (SIGABRT, not an exception)."""
    raw = bytearray(
        parquet(
            pa.table({"s": ["a", "bb", "a", None, "ccc"] * 3, "n": [1.5, 2, 3, None, 4] * 3}),
            compression="none",
            data_page_version="1.0",
        )
    )
    raw[220] = 0
    return bytes(raw)


def index_out_of_range() -> bytes:
    """A file whose second column names a value its dictionary does not have."""
    raw = bytearray(parquet(pa.table({"x": [1, 2], "y": ["a", None]})))
    raw[170] = 224
    return bytes(raw)


def varint(value: int) -> bytes:
    out = bytearray()
    while True:  # bound: seven bits a turn, so at most ten turns for a 64-bit value.
        byte, value = value & 0x7F, value >> 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


def _stated_sizes(raw: bytes) -> list[tuple[int, int]]:
    """The uncompressed and compressed size the footer states for each column chunk, in order."""
    footer = pq.ParquetFile(io.BytesIO(raw)).metadata
    groups = [footer.row_group(at) for at in range(footer.num_row_groups)]
    chunks = [group.column(at) for group in groups for at in range(footer.num_columns)]
    return [(chunk.total_uncompressed_size, chunk.total_compressed_size) for chunk in chunks]


def understating(raw: bytes) -> bytes:
    """``raw`` with the ``total_uncompressed_size`` of every column chunk in its footer made 1
    byte, in as many bytes as before, as a hostile writer could."""
    parts = PARQUET.opened(raw)
    footer, at = bytearray(parts["footer"]), 0
    for held, packed in _stated_sizes(raw):
        # The two sizes are fields 6 and 7 of the chunk, each a type byte (0x16: the next
        # field, an i64) and twice the number. Found together, after the last chunk's.
        encoded = varint(2 * held)
        at = footer.find(b"\x16" + encoded + b"\x16" + varint(2 * packed), at) + 1
        assert at > 0
        footer[at : at + len(encoded)] = b"\x82" + b"\x80" * (len(encoded) - 2) + b"\x00"
    made = PARQUET.closed({**parts, "footer": bytes(footer)})
    assert {held for held, _ in _stated_sizes(made)} == {1}
    return made


def one_value(value: str, rows: int) -> pa.DictionaryArray:
    """``value`` in every row, held once: small to make and to write, large as cells."""
    return pa.DictionaryArray.from_arrays(pa.array([0] * rows, pa.int32()), pa.array([value]))


def _large_cells(size: int) -> bytes:
    """Four columns of one text of ``size`` bytes each: 20 KB on the disk for 150 MiB. The
    columns share one text in memory while the file is made."""
    places = pa.array([0, size], pa.int32()).buffers()[1]
    text = pa.Array.from_buffers(pa.string(), 1, [None, places, pa.py_buffer(b"x" * size)])
    return parquet(pa.table({name: text for name in "abcd"}), **_IN_FULL)


def _plain_texts() -> bytes:
    """1,024 records of a 1 MiB text, each written in full."""
    return parquet(pa.table({"note": ["x" * MIB] * 64}), times=16, **_IN_FULL)


def _dates(kind: pa.DataType, value: int) -> bytes:
    whole = pa.int32() if pa.types.is_date32(kind) else pa.int64()
    return parquet(pa.table({"when": pa.array([value], whole).cast(kind)}))


def run_table(rows: int, times: int = 1, metric: str = "till.wait.mean", **options: Any) -> bytes:
    """A run's ``replications`` table of one repeated row."""
    table = pa.table(
        {
            "scenario": one_value("default", rows),
            "replication": pa.array([0] * rows, pa.int64()),
            "metric": one_value(metric, rows),
            "value": pa.array([1.5] * rows, pa.float64()),
            "unit": one_value("s", rows),
        }
    )
    return parquet(table, times, **options)


def aborting_run_table() -> bytes:
    """A run's table with one byte changed, on which pyarrow aborts its process (SIGABRT)."""
    columns: dict[str, Any] = {
        "scenario": pa.array(["default"] * 20),
        "replication": pa.array([0] * 20, pa.int64()),
        "metric": pa.array(["till.wait.mean"] * 20),
        "value": pa.array([1.5] * 20, pa.float64()),
        "unit": pa.array(["s"] * 20),
    }
    out = io.BytesIO()
    pq.write_table(pa.table(columns), out, compression="none")
    raw = bytearray(out.getvalue())
    raw[440] = 0
    return bytes(raw)


# --- workbooks --------------------------------------------------------------------------

SHEET = "xl/worksheets/sheet1.xml"
RELATIONSHIPS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def workbook(*rows: Sequence[object], **cells: object) -> bytes:
    """A workbook of ``rows`` and of a value at each cell named in ``cells``."""
    made = openpyxl.Workbook()
    sheet = made.active
    assert sheet is not None
    for row in rows:
        sheet.append(list(row))
    for cell, value in cells.items():
        sheet[cell] = value
    out = io.BytesIO()
    made.save(out)
    return out.getvalue()


def far_cell(cell: str, *header: object) -> bytes:
    """A workbook of ``header`` and one value at ``cell``: openpyxl's reader hands over a
    full-width empty row for every row before it (the review's 4.9 KB file, #562)."""
    return workbook(header, **{cell: 1})


def replaced(raw: bytes, member: str, pattern: bytes, new: bytes) -> bytes:
    """The workbook ``raw`` with the one match of ``pattern`` in ``member`` made ``new``."""
    members = _members(raw)
    held, count = re.subn(pattern, lambda _: new, members[member].strip(), flags=re.DOTALL)
    assert count == 1
    return _zipped({**members, member: held})


def sheet_of(rows: str) -> bytes:
    """A workbook whose worksheet's rows are the XML ``rows``, with no stated size."""
    raw = replaced(workbook(("a",)), SHEET, rb"<dimension [^>]*>", b"")
    data = f"<sheetData>{rows}</sheetData>".encode()
    return replaced(raw, SHEET, rb"<sheetData>.*</sheetData>", data)


def repeated_row(times: int, row: bytes = b'<row r="1"/>', header: str = "") -> bytes:
    """A worksheet of ``header`` and ``times`` times ``row``, which says it is row 1, written in
    pieces: the text of 10,000,000 empty ones is 120 MB."""
    members = _members(sheet_of(f"{header}<row/>"))
    before, _, after = members.pop(SHEET).partition(b"<row/>")
    piece = row * 10_000
    out = io.BytesIO(_zipped(members))
    with (
        zipfile.ZipFile(out, "a", zipfile.ZIP_DEFLATED) as archive,
        archive.open(SHEET, "w") as sheet,
    ):
        sheet.write(before)
        for _ in range(times // 10_000):
            sheet.write(piece)
        sheet.write(after)
    return out.getvalue()


def cell_styles(count: int) -> bytes:
    """A workbook that lists ``count`` cell formats: each an object in openpyxl."""
    styles = b"<cellXfs>" + b"<xf/>" * count + b"</cellXfs>"
    return replaced(workbook(("a",), (1,)), "xl/styles.xml", rb"<cellXfs.*</cellXfs>", styles)


def understating_archive() -> bytes:
    """A workbook of 1,000,000 rows whose archive says each member unpacks to 100 bytes."""
    raw = bytearray(sheet_of("<row/>" * 1_000_000))
    at = raw.find(b"PK\x01\x02")  # a member's entry in the archive's list
    while at >= 0:
        raw[at + 24 : at + 28] = (100).to_bytes(4, "little")
        at = raw.find(b"PK\x01\x02", at + 1)
    return bytes(raw)


def version_to_come() -> bytes:
    """A workbook whose archive asks for version 19.3 of the format to unpack a member."""
    raw = bytearray(workbook(("a",)))
    raw[raw.find(b"PK\x01\x02") + 6] = 193
    return bytes(raw)


def shared_string(text: str, *rows: int) -> bytes:
    """A workbook whose header names ``rows[0]`` columns and whose later rows have the given
    numbers of cells, every one the one shared string ``text`` (review of PR #661)."""
    header = "".join(f'<c t="inlineStr"><is><t>c{n}</t></is></c>' for n in range(rows[0]))
    cells = "".join("<row>" + '<c t="s"><v>0</v></c>' * count + "</row>" for count in rows[1:])
    raw = sheet_of(f"<row>{header}</row>{cells}")
    part = f'<Override PartName="/xl/sharedStrings.xml" ContentType="{SHARED_STRINGS}"/></Types>'
    raw = replaced(raw, "[Content_Types].xml", rb"</Types>$", part.encode())
    strings = f'<sst xmlns="{SHEET_MAIN_NS}"><si><t>{text}</t></si></sst>'
    return _zipped({**_members(raw), "xl/sharedStrings.xml": strings.encode()})


def many_sheets(count: int) -> bytes:
    """A workbook of ``count`` sheets that are all one part of the file."""
    sheets = "".join(f'<sheet name="s{n}" sheetId="{n}" r:id="rId1"/>' for n in range(1, count + 1))
    names = f'<sheets xmlns:r="{RELATIONSHIPS}">{sheets}</sheets>'
    raw = workbook(("a",), (1,))
    return replaced(raw, "xl/workbook.xml", rb"<sheets>.*</sheets>", names.encode())


def shared_relationships(sheets: int, count: int = 20_000) -> bytes:
    """A workbook of ``sheets`` worksheets, each a part of its own, whose paths differ only in
    how often a slash is repeated: openpyxl looks for the relationships of each in the same
    part, of ``count``, and parses it once a sheet (third review of PR #661)."""
    members = _members(workbook(("a",), (1,)))
    sheet = members.pop(SHEET)
    parts = [f"xl/z{'/' * at}a.xml" for at in range(1, sheets + 1)]
    named = "".join(f'<sheet name="{at}" sheetId="{at + 1}" r:id="z{at}"/>' for at in range(sheets))
    links = "".join(
        f'<Relationship Id="z{at}" Type="{RELATIONSHIPS}/worksheet" Target="/{part}"/>'
        for at, part in enumerate(parts)
    )
    held = "".join(
        f'<Relationship Id="r{at}" Type="{RELATIONSHIPS}/hyperlink" Target="x"/>'
        for at in range(count)
    )
    shared = f'<Relationships xmlns="{PKG_REL_NS}">{held}</Relationships>'.encode()
    parts_held = {**dict.fromkeys(parts, sheet), "xl/z/_rels/a.xml.rels": shared}
    raw = _zipped({**members, **parts_held})
    names = f'<sheets xmlns:r="{RELATIONSHIPS}">{named}</sheets>'
    raw = replaced(raw, "xl/workbook.xml", rb"<sheets>.*</sheets>", names.encode())
    end = f"{links}</Relationships>".encode()
    return replaced(raw, "xl/_rels/workbook.xml.rels", rb"</Relationships>$", end)


_HEADER = '<row r="1"><c r="A1" t="inlineStr"><is><t>a</t></is></c></row>'


def _one_row_and(rows: str) -> bytes:
    """A worksheet of a header and the XML ``rows``."""
    return sheet_of(_HEADER + rows)


# --- the corpus -------------------------------------------------------------------------


@dataclass(frozen=True)
class HostileFile:
    """``make`` gives the file, ``kind`` is its reader's name in ``documents.KINDS``, and
    ``said`` is part of its refusal, or ``None`` for one that is read within the limits.
    ``at_length`` is one that takes a minute, for the long profiles only."""

    kind: str
    make: Callable[[], bytes]
    said: str | None
    at_length: bool = False


_DAMAGED = "it is damaged, or it needs more memory than Ithax allows"
_DECODES = "The file decodes to more than 512 MiB."
_WIDE = "cells, empty ones included"
#: By name. The reviews of PR #539 are numbered as in its comments.
CORPUS: dict[str, HostileFile] = {
    # PR #539, first round: what a file decodes to was not bounded.
    "1,048,576 records of one 4 KiB text": HostileFile(
        "parquet file",
        lambda: parquet(pa.table({"note": one_value("x" * 4096, MIB)}), compression="zstd"),
        _DECODES,
    ),
    # Second round: one batch, one dictionary and one cell passed the count of batches; and a
    # value Python cannot hold raised. The review's cell of 1.5 GiB is four of 400 MiB here,
    # which take less memory to make. Only the footer's sizes stop them in time: decoded, they
    # need more memory than the child has.
    "1,024 records of one 1 MiB text": HostileFile(
        "parquet file", lambda: parquet(pa.table({"note": one_value("x" * MIB, 1024)})), _DECODES
    ),
    "1,024 records of one 4 MiB text": HostileFile(
        "parquet file",
        lambda: parquet(pa.table({"note": one_value("x" * 4 * MIB, 1024)})),
        _DECODES,
    ),
    "four cells of 400 MiB": HostileFile("parquet file", lambda: _large_cells(400 * MIB), _DECODES),
    "a date past year 9999": HostileFile(
        "parquet file", lambda: _dates(pa.date32(), 2**31 - 1), "Column 'when' holds a value"
    ),
    "a timestamp before year 1": HostileFile(
        "parquet file", lambda: _dates(pa.timestamp("ms"), -(2**62)), "Column 'when' holds a value"
    ),
    # Third round: a footer that aborts pyarrow, and footers that understate their sizes.
    "a footer that aborts pyarrow": HostileFile("parquet file", aborting, _DAMAGED),
    "four cells of 150 MiB, understated": HostileFile(
        "parquet file", lambda: understating(_large_cells(150 * MIB)), _DECODES
    ),
    "1,024 texts of 1 MiB, understated": HostileFile(
        "parquet file", lambda: understating(_plain_texts()), _DECODES
    ),
    # A later round: read, its preview cut.
    "10 records of one 8 MiB text": HostileFile(
        "parquet file", lambda: parquet(pa.table({"note": one_value("x" * 8 * MIB, 10)})), None
    ),
    # Found by this corpus (#567): a record that names a value its dictionary lacks.
    "a dictionary index out of range": HostileFile("parquet file", index_out_of_range, _DAMAGED),
    # The code review of 2026-12-17, finding 1, and the reviews of PR #661 (#562).
    "a far cell": HostileFile("xlsx file", lambda: far_cell("XFD1048576", "a", "b"), _WIDE),
    "a far cell under 16,384 names": HostileFile(
        "xlsx file", lambda: far_cell("A1048576", *(f"c{n}" for n in range(16_384))), _WIDE
    ),
    "a row number past Excel's": HostileFile(
        "xlsx file",
        lambda: _one_row_and('<row r="999999999"><c r="A999999999"><v>1</v></c></row>'),
        "1,048,577 rows, empty ones included",
    ),
    "200 cells of one text of 200,001 characters": HostileFile(
        "xlsx file", lambda: shared_string("9" * 200_000 + "x", 1, *[1] * 200), "32,767 characters"
    ),
    "17,000 cells of one text of 32,767 characters": HostileFile(
        "xlsx file", lambda: shared_string("x" * 32_767, 1, *[1] * 17_000), "characters of text"
    ),
    "100 sheets that are one part": HostileFile(
        "xlsx file", lambda: many_sheets(100), "the same part of the file"
    ),
    # The research note's third-party parsers (openpyxl, the archive).
    "an entity declaration": HostileFile(
        "xlsx file",
        lambda: replaced(
            workbook(("a",)), SHEET, rb"<worksheet", b'<!DOCTYPE w [<!ENTITY e "x">]><worksheet'
        ),
        _DAMAGED,
    ),
    "a number of 5,000 digits": HostileFile(
        "xlsx file", lambda: _one_row_and(f"<row><c><v>{'9' * 5000}</v></c></row>"), _DAMAGED
    ),
    "an archive that understates its sizes": HostileFile(
        "xlsx file", understating_archive, _DAMAGED
    ),
    # Found by this corpus (#567).
    "an archive of a version to come": HostileFile(
        "xlsx file", version_to_come, "protected by a password, or another kind of file"
    ),
    # The reviews of PR #676 (#561): no count sees these, so only the child's limits bound them.
    # The review's 40,000,000 rows took 199 s here, too near the 300 s for a slower machine; its
    # 4,194,304 formats are read within 4 GiB, and 16,000,000 are not.
    "200,000 rows that are all row 1": HostileFile(
        "xlsx file", lambda: repeated_row(200_000), "no header row"
    ),
    "one row of 200,000 cells that are all A2": HostileFile(
        "xlsx file", lambda: _one_row_and('<row r="2">' + '<c r="A2"/>' * 200_000 + "</row>"), None
    ),
    # The review of PR #661 (#567), at a twentieth of its 2,000,000.
    "100,000 rows of one cell that are all row 1": HostileFile(
        "xlsx file",
        lambda: repeated_row(100_000, b'<row r="1"><c r="A1"><v>1</v></c></row>', _HEADER),
        None,
    ),
    # The third review of PR #661 (#567), at a size read in about a second. 160 take 19 s;
    # ``tests/model/test_xlsx_child.py`` ends such a workbook at a lowered deadline.
    "10 sheets that share 20,000 relationships": HostileFile(
        "xlsx file", lambda: shared_relationships(10), None
    ),
    "100,000 cell formats": HostileFile("xlsx file", lambda: cell_styles(100_000), None),
    "10,000,000 rows that are all row 1": HostileFile(
        "xlsx file", lambda: repeated_row(10_000_000), "no header row", at_length=True
    ),
    "16,000,000 cell formats": HostileFile(
        "xlsx file", lambda: cell_styles(16_000_000), "needs more memory", at_length=True
    ),
    # A run's table: the code review's finding 2 (#563) and the reviews of PR #678 (#561).
    "a run table that aborts pyarrow": HostileFile("run table", aborting_run_table, _DAMAGED),
    "a run table of 8,388,608 rows": HostileFile(
        "run table",
        lambda: run_table(MIB, times=8, compression="zstd"),
        "at most 2,000,000 are read",
    ),
    "a run table of one text of 4,000 bytes in 100,000 rows": HostileFile(
        "run table", lambda: run_table(100_000, metric="x" * 4000), "decode to more than"
    ),
    "a run table of a text of 5,000 bytes": HostileFile(
        "run table", lambda: run_table(10, metric="x" * 5000), "more than 4,096 bytes"
    ),
}
