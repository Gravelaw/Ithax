"""The data index of a project's ``data/`` folder (AKS-90).

Spec 1 "Distributions", ``empirical`` with ``data``: values are read per the column
index's declared unit, and a missing or changed file is E162 (the SHA-256 recorded at
import against the file now). Spec 3 "Project folder": ``data/`` holds the imported files
plus a column index. The meaning pass's use of the index is tested in
``test_validation_b.py``.
"""

import dataclasses
import hashlib
import io
import json
import logging
from pathlib import Path
from typing import Any

import openpyxl
import pytest

from ithax.model.data import (
    EMPTY_DATA_INDEX,
    INDEX_FILE,
    ColumnProblem,
    DataColumn,
    DataFile,
    DataIndex,
    file_sha256,
    fits_in_seconds,
    index_bytes,
    new_entry,
    read_column,
    read_data_index,
)
from ithax.model.data_files import read_table

CONTENT = b"minutes\n1.5\n2.0\n"
DIGEST = hashlib.sha256(CONTENT).hexdigest()


def entry(name: str = "times.csv", sha256: str = DIGEST) -> DataFile:
    return DataFile(name, (DataColumn("minutes", "min"), DataColumn("count")), sha256)


def test_file_sha256_is_the_lower_case_hex_digest(tmp_path: Path) -> None:
    path = tmp_path / "times.csv"
    path.write_bytes(CONTENT)
    assert file_sha256(path) == DIGEST


def test_file_sha256_reads_a_file_larger_than_one_chunk(tmp_path: Path) -> None:
    content = bytes(range(256)) * 9000  # about 2.3 MB, more than one 1 MiB read
    path = tmp_path / "big.bin"
    path.write_bytes(content)
    assert file_sha256(path) == hashlib.sha256(content).hexdigest()


def test_file_sha256_of_a_missing_file_raises_os_error(tmp_path: Path) -> None:
    with pytest.raises(OSError):
        file_sha256(tmp_path / "missing.csv")


def test_a_column_has_a_name_and_a_declared_unit() -> None:
    assert DataColumn("minutes", "min").unit == "min"
    # No unit: plain numbers.
    assert DataColumn("count").unit is None


def test_a_file_finds_its_columns_by_name() -> None:
    data_file = entry()
    assert data_file.column("minutes") == DataColumn("minutes", "min")
    assert data_file.column("count") == DataColumn("count")
    assert data_file.column("Minutes") is None


@pytest.mark.parametrize("name", ["", ".", "..", "a/b.csv", "../b.csv", "a\\b.csv", "a\x00b"])
def test_a_file_name_must_be_a_name_in_the_folder(name: str) -> None:
    with pytest.raises(ValueError, match="not the name of a file in data/"):
        entry(name)


@pytest.mark.parametrize("sha256", ["", DIGEST.upper(), DIGEST[:-1], DIGEST + "0", "g" * 64])
def test_a_file_hash_must_be_64_lower_case_hex_digits(sha256: str) -> None:
    with pytest.raises(ValueError, match="SHA-256"):
        entry(sha256=sha256)


def test_the_empty_index_has_no_files() -> None:
    assert EMPTY_DATA_INDEX.folder is None
    assert dict(EMPTY_DATA_INDEX.files) == {}
    assert EMPTY_DATA_INDEX.file("times.csv") is None
    assert EMPTY_DATA_INDEX.current_sha256("times.csv") is None


def test_an_index_finds_its_files_by_name(tmp_path: Path) -> None:
    index = DataIndex(tmp_path, {"times.csv": entry()})
    assert index.file("times.csv") == entry()
    assert index.file("other.csv") is None


def test_an_index_finds_a_file_by_its_name_decomposed(tmp_path: Path) -> None:
    """#260: a model's ``data.file`` written with a decomposed letter (as macOS writes it)
    names the file stored composed."""
    composed = entry("zeit\u00e4.csv")
    (tmp_path / "zeit\u00e4.csv").write_bytes(b"x\n")
    index = DataIndex(tmp_path, {"zeit\u00e4.csv": composed})
    assert index.file("zeita\u0308.csv") == composed
    assert index.current_sha256("zeita\u0308.csv") == index.current_sha256("zeit\u00e4.csv")
    assert index.current_sha256("zeita\u0308.csv") is not None


def test_an_index_with_files_needs_its_folder() -> None:
    with pytest.raises(ValueError, match="needs the data/ folder"):
        DataIndex(None, {"times.csv": entry()})


def test_an_index_entry_must_be_filed_under_its_own_name(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"is for 'times\.csv'"):
        DataIndex(tmp_path, {"other.csv": entry()})


def test_an_index_is_read_only_and_keeps_no_link_to_the_mapping_given(tmp_path: Path) -> None:
    files = {"times.csv": entry()}
    index = DataIndex(tmp_path, files)
    files.clear()
    assert index.file("times.csv") == entry()
    with pytest.raises(TypeError):
        index.files["x.csv"] = entry("x.csv")  # type: ignore[index]


def test_current_sha256_hashes_the_file_as_it_is_now(tmp_path: Path) -> None:
    path = tmp_path / "times.csv"
    path.write_bytes(CONTENT)
    index = DataIndex(tmp_path, {"times.csv": entry()})
    assert index.current_sha256("times.csv") == DIGEST
    path.write_bytes(CONTENT + b"3.0\n")
    assert index.current_sha256("times.csv") == hashlib.sha256(CONTENT + b"3.0\n").hexdigest()


def test_current_sha256_of_a_missing_or_unreadable_file_is_none(tmp_path: Path) -> None:
    index = DataIndex(tmp_path, {"times.csv": entry(), "folder.csv": entry("folder.csv")})
    assert index.current_sha256("times.csv") is None  # not in the folder
    (tmp_path / "folder.csv").mkdir()
    assert index.current_sha256("folder.csv") is None  # a folder, not a file


def test_current_sha256_of_a_file_not_in_the_index_is_none(tmp_path: Path) -> None:
    # A file in the folder that was never imported is not hashed: only the index counts.
    (tmp_path / "loose.csv").write_bytes(CONTENT)
    index = DataIndex(tmp_path, {"times.csv": entry()})
    assert index.current_sha256("loose.csv") is None


# --- the column index file, data/index.json (spec 3 "Project folder"; AKS-113) ------------------


def imported(name: str = "times.csv", sha256: str = DIGEST) -> DataFile:
    return DataFile(
        name,
        (
            DataColumn("minutes", "min", "number", 2.0),
            DataColumn("note", None, "text"),
            DataColumn("e", None, "empty"),
        ),
        sha256,
        format="csv",
        sheet=None,
        size=len(CONTENT),
        rows=2,
        imported="2026-11-07T10:00:00.000Z",
        encoding="utf-8",
        delimiter=",",
    )


def test_a_file_entry_as_the_api_lists_it() -> None:
    assert imported().as_dict() == {
        "name": "times.csv",
        "format": "csv",
        "sheet": None,
        "encoding": "utf-8",
        "delimiter": ",",
        "size": len(CONTENT),
        "sha256": DIGEST,
        "imported": "2026-11-07T10:00:00.000Z",
        "rows": 2,
        "columns": [
            {
                "name": "minutes",
                "type": "number",
                "unit": "min",
                "largest": 2.0,
                "evenly_rising": None,
            },
            {"name": "note", "type": "text", "unit": None, "largest": None, "evenly_rising": None},
            {"name": "e", "type": "empty", "unit": None, "largest": None, "evenly_rising": None},
        ],
    }


def test_the_index_is_written_and_read_back_in_order(tmp_path: Path) -> None:
    files = [imported("b.csv"), imported("a.xlsx")]
    (tmp_path / INDEX_FILE).write_bytes(index_bytes(files))
    document = json.loads((tmp_path / INDEX_FILE).read_text(encoding="utf-8"))
    assert document["index_version"] == 1
    assert [entry["name"] for entry in document["files"]] == ["b.csv", "a.xlsx"]
    index = read_data_index(tmp_path)
    assert index.folder == tmp_path
    assert list(index.files) == ["b.csv", "a.xlsx"]
    assert index.entries() == tuple(files)


def test_a_missing_index_is_an_empty_index_of_the_folder(tmp_path: Path) -> None:
    index = read_data_index(tmp_path)
    assert index.folder == tmp_path and dict(index.files) == {}


def good_document() -> dict[str, Any]:
    document: dict[str, Any] = json.loads(index_bytes([imported()]))
    return document


def spoil(document: dict[str, Any], change: str) -> object:
    entry = document["files"][0]
    column = entry["columns"][0]
    changes: dict[str, Any] = {
        "version": lambda: document.update(index_version=2),
        "files not a list": lambda: document.update(files={}),
        "entry not an object": lambda: document.update(files=[1]),
        "missing key": lambda: entry.pop("rows"),
        "bad name": lambda: entry.update(name="../x.csv"),
        "reserved name": lambda: entry.update(name="con.csv"),
        "bad format": lambda: entry.update(format="ods"),
        "bad sheet": lambda: entry.update(sheet=3),
        "csv with a sheet": lambda: entry.update(sheet="A"),
        "size is a bool": lambda: entry.update(size=True),
        "size negative": lambda: entry.update(size=-1),
        "size too large": lambda: entry.update(size=2**63),
        "rows a float": lambda: entry.update(rows=2.0),
        "bad sha": lambda: entry.update(sha256="X" * 64),
        "imported not text": lambda: entry.update(imported=None),
        "columns not a list": lambda: entry.update(columns={}),
        "column not an object": lambda: entry.update(columns=["minutes"]),
        "column name not text": lambda: column.update(name=1),
        "column name empty": lambda: column.update(name=""),
        "two columns one name": lambda: entry["columns"].append(dict(column)),
        "bad type": lambda: column.update(type="date"),
        "bad unit": lambda: column.update(unit="ms"),
        "unit on text": lambda: entry["columns"][1].update(unit="min"),
        "number without largest": lambda: column.update(largest=None),
        "largest negative": lambda: column.update(largest=-1.0),
        "largest a bool": lambda: column.update(largest=True),
        "largest beyond a float": lambda: column.update(largest=10**400),
        "text with largest": lambda: entry["columns"][1].update(largest=1.0),
        "evenly rising a number": lambda: column.update(evenly_rising=1),
        "evenly rising text": lambda: entry["columns"][1].update(evenly_rising=True),
        "two entries one name": lambda: document["files"].append(dict(entry)),
        "two names one file on windows": lambda: document["files"].append(
            {**entry, "name": "TIMES.csv"}
        ),
    }
    if change == "not an object":
        return [document]
    changes[change]()
    return document


@pytest.mark.parametrize(
    "change",
    [
        "version",
        "not an object",
        "files not a list",
        "entry not an object",
        "missing key",
        "bad name",
        "reserved name",
        "bad format",
        "bad sheet",
        "csv with a sheet",
        "size is a bool",
        "size negative",
        "size too large",
        "rows a float",
        "bad sha",
        "imported not text",
        "columns not a list",
        "column not an object",
        "column name not text",
        "column name empty",
        "two columns one name",
        "bad type",
        "bad unit",
        "unit on text",
        "number without largest",
        "largest negative",
        "largest a bool",
        "largest beyond a float",
        "text with largest",
        "evenly rising a number",
        "evenly rising text",
        "two entries one name",
        "two names one file on windows",
    ],
)
def test_an_index_that_cannot_be_read_lists_nothing_and_says_why(
    tmp_path: Path, change: str, caplog: pytest.LogCaptureFixture
) -> None:
    document = good_document()
    assert read_data_index_of(tmp_path, document).file("times.csv") == imported()
    spoilt = spoil(good_document(), change)
    with caplog.at_level(logging.WARNING):
        index = read_data_index_of(tmp_path, spoilt)
    assert dict(index.files) == {}
    assert index.folder == tmp_path
    assert index.problem == ("newer" if change == "version" else "damaged")
    assert "cannot be used" in caplog.text


@pytest.mark.parametrize("place", ["document", "entry", "column"])
def test_an_index_with_a_field_of_a_later_version_is_read_without_it(
    tmp_path: Path, place: str
) -> None:
    """As a version that adds a field writes it (#1028): the files show, and ``problem`` says
    that a write would drop the field."""
    document = good_document()
    entry = document["files"][0]
    {"document": document, "entry": entry, "column": entry["columns"][0]}[place]["later"] = 1
    index = read_data_index_of(tmp_path, document)
    assert index.file("times.csv") == imported()
    assert index.problem == "newer"


def test_an_index_that_cannot_be_read_now_is_not_called_damaged(tmp_path: Path) -> None:
    (tmp_path / INDEX_FILE).mkdir()
    assert read_data_index(tmp_path).problem == "unread"


def read_data_index_of(folder: Path, document: object) -> DataIndex:
    (folder / INDEX_FILE).write_text(json.dumps(document), encoding="utf-8")
    return read_data_index(folder)


@pytest.mark.parametrize(
    "raw", [b"not json", b'{"index_version": 1, "files": [NaN]}', b"\xff\xfe", b'"\\ud800"']
)
def test_an_index_the_strict_reader_refuses_is_taken_as_empty(tmp_path: Path, raw: bytes) -> None:
    (tmp_path / INDEX_FILE).write_bytes(raw)
    assert dict(read_data_index(tmp_path).files) == {}


def test_an_xlsx_entry_names_its_sheet(tmp_path: Path) -> None:
    entry = DataFile(
        "a.xlsx",
        (DataColumn("x", None, "number", 0.0),),
        DIGEST,
        format="xlsx",
        sheet="Arrivals",
        size=1,
        rows=1,
        imported="2026-11-07T10:00:00.000Z",
    )
    (tmp_path / INDEX_FILE).write_bytes(index_bytes([entry]))
    assert read_data_index(tmp_path).entries() == (entry,)


def test_an_index_folder_that_cannot_be_read_is_taken_as_empty(tmp_path: Path) -> None:
    (tmp_path / INDEX_FILE).mkdir()
    assert dict(read_data_index(tmp_path).files) == {}


def test_a_new_entry_records_each_number_column_s_largest_absolute_value() -> None:
    raw = b"a,b,c\n-7.5,x,\n2,y,\n"
    entry = new_entry(
        "t.csv", raw, read_table(raw, "csv"), {"a": "min"}, "2026-11-07T10:00:00.000Z"
    )
    assert [column.as_dict() for column in entry.columns] == [
        {"name": "a", "type": "number", "unit": "min", "largest": 7.5, "evenly_rising": False},
        {"name": "b", "type": "text", "unit": None, "largest": None, "evenly_rising": None},
        {"name": "c", "type": "empty", "unit": None, "largest": None, "evenly_rising": None},
    ]
    assert entry.sha256 == hashlib.sha256(raw).hexdigest()


@pytest.mark.parametrize(
    ("value", "unit", "fits"),
    [(1e308, "s", True), (1e308, "min", False), (2e306, "d", False), (1.5, "h", True)],
)
def test_a_value_fits_in_seconds_by_the_check_inline_quantities_use(
    value: float, unit: str, fits: bool
) -> None:
    from ithax.model.units import Dimension, QuantityError, parse_quantity

    try:
        parse_quantity(f"{value!r} {unit}", Dimension.TIME)
        inline = True
    except QuantityError:
        inline = False
    assert fits_in_seconds(value, unit) is fits is inline


# --- the encoding and delimiter a CSV is read with (#260) ----------------------------------

SEMICOLONS = "minutes;note\n1,5;café\n2;thé\n".encode("windows-1252")


def written(folder: Path, files: list[dict[str, Any]]) -> None:
    document = {"index_version": 1, "files": files}
    (folder / INDEX_FILE).write_text(json.dumps(document), encoding="utf-8")


def test_an_entry_records_the_encoding_and_delimiter_it_was_read_with() -> None:
    table = read_table(SEMICOLONS, "csv", encoding="windows-1252")
    made = new_entry("cafe.csv", SEMICOLONS, table, {}, "2026-12-06T10:00:00.000Z")
    assert (made.encoding, made.delimiter) == ("windows-1252", ";")
    assert [column.name for column in table.columns] == ["minutes", "note"]
    assert read_column(made, SEMICOLONS, "note") == ColumnProblem(
        "not_numbers",
        "the column 'note' of 'cafe.csv' does not hold numbers.",
        "Import the file again, then use the column.",
    )


def test_an_excel_entry_records_neither() -> None:
    made = dataclasses.replace(imported("a.xlsx"), format="xlsx", sheet="Log", encoding=None)
    assert made.read_with() == (None, None)
    assert made.unlisted() is None


def test_an_entry_written_before_the_encodings_reads_as_utf8_and_a_comma(tmp_path: Path) -> None:
    """The old reading stays only for keys that are absent: UTF-8 and a comma, never a
    sniffed delimiter, so an index written before #260 reads its files as it did."""
    old = imported().as_dict()
    del old["encoding"], old["delimiter"]
    written(tmp_path, [old])
    entry_read = read_data_index(tmp_path).file("times.csv")
    assert entry_read is not None
    assert (entry_read.encoding, entry_read.delimiter) == (None, None)
    assert entry_read.read_with() == ("utf-8", ",")
    problem = read_column(entry_read, b"a;b\n1;2\n", "a")
    assert isinstance(problem, ColumnProblem) and problem.kind == "absent"
    assert list(read_column(entry_read, b"a,b\n1,2\n", "a")) == [1.0]  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("key", "value"), [("encoding", "latin-9"), ("encoding", "utf-16"), ("delimiter", ":")]
)
def test_an_encoding_or_delimiter_outside_the_lists_is_e189_never_a_fallback(
    tmp_path: Path, key: str, value: str
) -> None:
    edited = {**imported().as_dict(), key: value}
    written(tmp_path, [edited])
    entry_read = read_data_index(tmp_path).file("times.csv")
    assert entry_read is not None, "the entry is kept, so the problem is shown where it is read"
    problem = entry_read.unlisted()
    assert problem is not None and problem.code == "E189"
    assert repr(value) in problem.message and key in problem.message
    refused = read_column(entry_read, CONTENT, "minutes")
    assert isinstance(refused, ColumnProblem) and refused.kind == "options"
    assert refused.message == problem.message


@pytest.mark.parametrize(
    "change",
    [
        {"encoding": 8},
        {"delimiter": [","]},
        {"format": "xlsx", "sheet": "Log"},
    ],
)
def test_an_entry_with_another_layout_of_the_options_is_not_read(
    tmp_path: Path, change: dict[str, Any]
) -> None:
    """A number or list is not an encoding, and an Excel entry takes neither option."""
    written(tmp_path, [{**imported().as_dict(), **change}])
    assert read_data_index(tmp_path).files == {}


@pytest.mark.parametrize(
    ("raw", "name", "kind"),
    [
        (b"x,y\n1,2\n", "x", None),
        (b"x,y\n1,2\n", "z", "absent"),
        (b"x,y\n1,a\n", "y", "not_numbers"),
        (b"\xff\xfe\x00", "x", "unreadable"),
    ],
)
def test_read_column_gives_the_numbers_or_the_problem(
    raw: bytes, name: str, kind: str | None
) -> None:
    """The one reader of an imported file's column (review of PR #484): numbers, or a
    problem of one of four kinds, never an exception."""
    entry = DataFile("a.csv", (DataColumn("x"),), DIGEST, encoding="utf-8", delimiter=",")
    found = read_column(entry, raw, name)
    if kind is None:
        assert not isinstance(found, ColumnProblem) and list(found) == [1.0]
    else:
        assert isinstance(found, ColumnProblem) and found.kind == kind
        assert found.message and found.hint


def repairs_workbook() -> bytes:
    """A workbook whose sheet ``Repairs`` has the column ``minutes``."""
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Repairs"
    for row in (("minutes",), (10,), (20,)):
        sheet.append(list(row))
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def test_a_worksheet_the_index_records_that_the_workbook_lacks_says_to_import_again() -> None:
    """Review of PR #489: only an edited index names a missing worksheet, so a run's E162
    tells the user to import the file again, not to choose a worksheet."""
    raw = repairs_workbook()
    made = new_entry("log.xlsx", raw, read_table(raw, "xlsx"), {}, "2026-12-14T10:00:00.000Z")
    problem = read_column(dataclasses.replace(made, sheet="Gone"), raw, "minutes")
    assert isinstance(problem, ColumnProblem) and problem.kind == "unreadable"
    assert "'Gone'" in problem.message and "'log.xlsx'" in problem.message
    assert problem.hint.startswith("Import the file again")


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ([1, 2, 3], True),
        ([100, 110, 120, 130], True),
        ([-2, -1, 0, 1], True),
        ([1, 2, 4], False),
        ([3, 2, 1], False),
        ([5, 5, 5], False),
        ([0.5, 1.5, 2.5], False),
        ([1, 2, 3, 2], False),
        ([1, 2], False),
        ([-1.7e308, 0, 1.7e308], True),
        ([-1.7e308, 1.7e308, 1.7e308], False),
    ],
)
def test_a_column_that_numbers_its_rows_is_known(values: list[float], expected: bool) -> None:
    # #694: such a column is an id, so the Data screen does not fit it by default.
    raw = "\n".join(["id", *map(str, values), ""]).encode()
    entry = new_entry("t.csv", raw, read_table(raw, "csv"), {}, "")
    assert entry.columns[0].evenly_rising is expected


def test_an_index_written_before_ids_were_known_still_reads(tmp_path: Path) -> None:
    document = good_document()
    for column in document["files"][0]["columns"]:
        del column["evenly_rising"]
    (tmp_path / INDEX_FILE).write_text(json.dumps(document), encoding="utf-8")
    entry = read_data_index(tmp_path).files["times.csv"]
    assert [column.evenly_rising for column in entry.columns] == [None, None, None]
