"""Reading an imported CSV or Excel file (spec 3 "Endpoints", the data notes; AKS-113).

``ithax.model.data_files`` reads the bytes of an uploaded file into its columns: names
from the first row, a type per column (``number``, ``text`` or ``empty``), the numbers of
each column in row order, the record count and a preview. Every problem with the content is
``UnreadableData`` (E189) with a message and a hint, never an exception from the parser;
the file name is checked by ``file_name_problem``.
"""

import contextlib
import io
import re
import time
import zipfile
from collections.abc import Callable, Iterable, Iterator, Sequence
from datetime import datetime

import numpy
import openpyxl
import pytest
from openpyxl.chart import BarChart
from openpyxl.packaging.relationship import Relationship
from openpyxl.reader.workbook import WorkbookParser
from openpyxl.worksheet._read_only import ReadOnlyWorksheet
from openpyxl.xml.constants import SHARED_STRINGS, SHEET_MAIN_NS

from ithax.model import data_files
from ithax.model.data_files import (
    MAX_CELLS,
    MAX_NAME_BYTES,
    MAX_RECORDS,
    PREVIEW_CELLS,
    PREVIEW_CHARACTERS,
    PREVIEW_RECORDS,
    PREVIEW_TEXT_BYTES,
    Cell,
    UnknownSheet,
    UnreadableData,
    file_format,
    file_name_problem,
    normal_file_name,
)


def read_table(raw: bytes, form: str, **options: str | None) -> data_files.Table:
    """``data_files.read_table``, a workbook read in this process: these tests are of what the
    reader takes, and change its limits or count its work. ``test_xlsx_child.py`` reads
    through the child process the product starts (#561)."""
    if form == "xlsx":
        return data_files.read_here(raw, form, options.get("sheet"))
    return data_files.read_table(raw, form, **options)


def csv(text: str) -> bytes:
    return text.encode("utf-8")


def xlsx(*rows: tuple[object, ...], sheets: tuple[str, ...] = ()) -> bytes:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Arrivals"
    for row in rows:
        sheet.append(list(row))
    for title in sheets:
        workbook.create_sheet(title).append(["other"])
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def refused(raw: bytes, form: str = "csv") -> UnreadableData:
    with pytest.raises(UnreadableData) as caught:
        read_table(raw, form)
    problem = caught.value
    assert problem.code == "E189"
    assert problem.message and problem.hint
    assert "Error" not in problem.message and "Traceback" not in problem.message
    return problem


# --- file names ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "times.csv",
        "Times.CSV",
        "March 2026 arrivals.xlsx",
        "a_b-c.d.csv",
        "9.xlsx",
        # Letters and digits of any script (#260, M6-54), composed or not.
        "zeit\u00e4.csv",
        "zeita\u0308.csv",
        "\u00c9t\u00e9 2026.xlsx",
        "\u65e5\u672c.csv",
        "\u0645\u0644\u0641.csv",
        # Combining marks, which NFC does not compose (review of PR #479): Devanagari
        # (vowel sign U+0947), Thai and Arabic with harakat.
        "\u0921\u0947\u091f\u093e.csv",
        "\u0e02\u0e49\u0e2d\u0e21\u0e39\u0e25.csv",
        "\u0645\u064e\u0644\u064e\u0641.csv",
    ],
)
def test_a_good_file_name_is_accepted(name: str) -> None:
    assert file_name_problem(name) is None


def test_a_name_is_kept_composed() -> None:
    """macOS hands over a decomposed name (e + U+0301); the stored name is NFC (#260)."""
    assert normal_file_name("zeita\u0308.csv") == "zeit\u00e4.csv"
    assert normal_file_name("times.csv") == "times.csv"


@pytest.mark.parametrize(
    "name",
    [
        "",
        ".csv",
        ".hidden.csv",
        "times",
        "times.txt",
        "times.xls",
        "times.xlsm",
        "times.csv.",
        "times.csv ",
        " times.csv",
        "../times.csv",
        "a/b.csv",
        "a\\b.csv",
        "C:times.csv",
        "C:\\data\\times.csv",
        "/etc/times.csv",
        "t\x00.csv",
        # No control, format or other space character, nor a mark first (#260).
        "a\u200bb.csv",
        "a\u00a0b.csv",
        "a\u202eb.csv",
        "\u0308a.csv",
        "a\tb.csv",
        "a:b.csv",
        "a*b.csv",
        "con.csv",
        "NUL.xlsx",
        "com1.csv",
        "Lpt9.data.csv",
        "a" * 97 + ".csv",
        "index.json",
    ],
)
def test_a_name_that_could_leave_data_or_clash_on_windows_is_refused(name: str) -> None:
    problem = file_name_problem(name)
    assert problem is not None and problem


def test_a_name_of_one_hundred_characters_is_the_longest() -> None:
    assert file_name_problem("a" * 96 + ".csv") is None


def test_a_name_is_at_most_two_hundred_utf_8_bytes() -> None:
    """Review of PR #480: 84 characters can be 244 bytes, past what a file system takes
    once anything is appended; a name is also at most MAX_NAME_BYTES in UTF-8."""
    at_limit = "\u65e5" * 65 + "a.csv"  # 195 + 5 = 200 bytes
    assert len(at_limit.encode("utf-8")) == MAX_NAME_BYTES == 200
    assert file_name_problem(at_limit) is None
    over = "\u65e5" * 65 + "ab.csv"
    assert len(over.encode("utf-8")) == 201
    problem = file_name_problem(over)
    assert problem is not None and "200 bytes" in problem
    # At the character limit, made of four-byte letters (U+20000, a CJK letter).
    four = "\U00020000" * 96 + ".csv"
    assert len(four) == 100
    four_problem = file_name_problem(four)
    assert four_problem is not None and "bytes" in four_problem


def test_the_format_follows_the_extension_in_any_case() -> None:
    assert file_format("a.csv") == "csv"
    assert file_format("a.CSV") == "csv"
    assert file_format("a.Xlsx") == "xlsx"


# --- CSV -----------------------------------------------------------------------------------


def test_a_csv_gives_names_types_numbers_records_and_a_preview() -> None:
    table = read_table(csv("time,gap_min,note\n08:00:12,1.8,\n08:02:40,2.5,late\n"), "csv")
    assert table.format == "csv" and table.sheet is None
    assert [column.name for column in table.columns] == ["time", "gap_min", "note"]
    assert [column.type for column in table.columns] == ["text", "number", "text"]
    assert table.records == 2
    assert list(table.columns[1].values) == [1.8, 2.5]
    assert table.preview == (("08:00:12", 1.8, None), ("08:02:40", 2.5, "late"))


def test_a_byte_order_mark_quotes_and_crlf_are_read() -> None:
    raw = '\ufeff"gap, min",n\r\n"1.5",2\r\n3e1,-4\r\n'.encode()
    table = read_table(raw, "csv")
    assert [column.name for column in table.columns] == ["gap, min", "n"]
    assert list(table.columns[0].values) == [1.5, 30.0]
    assert list(table.columns[1].values) == [2.0, -4.0]


def test_names_are_stripped_and_cells_with_only_spaces_are_empty() -> None:
    table = read_table(csv(" gap \n 1.5 \n   \n2\n"), "csv")
    assert table.columns[0].name == "gap"
    assert list(table.columns[0].values) == [1.5, 2.0]
    # The row of spaces is all empty, so it is skipped.
    assert table.records == 2


@pytest.mark.parametrize(
    "cell", ["nan", "NaN", "inf", "-Infinity", "1e400", ".5", "+2", "01", "1,5"]
)
def test_a_cell_outside_the_number_grammar_or_beyond_a_float_is_text(cell: str) -> None:
    table = read_table(csv(f'gap\n"{cell}"\n'), "csv")
    assert table.columns[0].type == "text"
    assert table.preview == ((cell,),)


def test_a_column_of_empty_cells_is_empty_and_a_header_only_file_has_no_records() -> None:
    table = read_table(csv("a,b\n1,\n"), "csv")
    assert [column.type for column in table.columns] == ["number", "empty"]
    header_only = read_table(csv("a,b\n"), "csv")
    assert header_only.records == 0
    assert [column.type for column in header_only.columns] == ["empty", "empty"]


def test_a_short_row_has_empty_cells_at_its_end() -> None:
    table = read_table(csv("a,b,c\n1\n2,3,4\n"), "csv")
    assert table.preview == ((1.0, None, None), (2.0, 3.0, 4.0))


def test_extra_empty_cells_beyond_the_header_are_allowed() -> None:
    table = read_table(csv("a,b\n1,2,,\n"), "csv")
    assert table.preview == ((1.0, 2.0),)


def test_the_preview_holds_the_first_ten_records() -> None:
    rows = "\n".join(str(number) for number in range(25))
    table = read_table(csv(f"n\n{rows}\n"), "csv")
    assert table.records == 25
    assert len(table.preview) == PREVIEW_RECORDS == 10
    assert table.preview[-1] == (9.0,)


@pytest.mark.parametrize(
    ("raw", "words"),
    [
        (b"", "no header row"),
        (b"\n\n", "no header row"),
        ("gap,zeit\n1,\xe4\n".encode("latin-1"), "UTF-8"),
        (b"a,,c\n1,2,3\n", "empty"),
        (b"a,a\n1,2\n", "twice"),
        (b"a, a \n1,2\n", "twice"),
        (b"1.5,2\n3,4\n", "number"),
        (b"a,b\n1,2,3\n", "more cells"),
        (b'a\n"unclosed\n', None),
        (b"a\n" + b'"' + b"x" * 200_000 + b'"\n', None),
        (xlsx(("a",), (1,)), "UTF-8"),
        (("x" * 201 + "\n1\n").encode(), "200"),
    ],
)
def test_a_csv_that_breaks_the_rules_is_e189(raw: bytes, words: str | None) -> None:
    problem = refused(raw)
    if words is not None:
        assert words in problem.message


def test_case_different_names_are_different_columns() -> None:
    # Column names are compared exactly; only file names are compared ignoring case.
    table = read_table(csv("a,A\n1,2\n"), "csv")
    assert [column.name for column in table.columns] == ["a", "A"]


def test_a_nul_character_is_text_or_refused_but_never_raises() -> None:
    try:
        table = read_table(csv("a\nx\x00y\n"), "csv")
    except UnreadableData:
        return
    assert table.columns[0].type == "text"


def test_too_many_records_or_cells_is_e189(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(data_files, "MAX_RECORDS", 3)
    assert read_table(csv("a\n1\n2\n3\n"), "csv").records == 3
    assert "records" in refused(csv("a\n1\n2\n3\n4\n")).message
    monkeypatch.setattr(data_files, "MAX_CELLS", 4)
    assert "cells" in refused(csv("a,b,c\n1,2,3\n4,5,6\n")).message


def test_a_file_above_the_size_limit_is_e189(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(data_files, "MAX_FILE_BYTES", 8)
    assert "64 MiB" in refused(csv("gap\n1.5\n2.5\n")).message


# --- Excel ---------------------------------------------------------------------------------


def test_an_xlsx_reads_its_first_worksheet() -> None:
    raw = xlsx(
        ("gap", "when", "flag", "count"),
        (1.5, datetime(2026, 1, 1, 8, 0), True, 3),
        (2, "x", None, "4"),
        (None, None, None, None),
        (3.0, None, None, None),
        sheets=("Other",),
    )
    table = read_table(raw, "xlsx")
    assert table.format == "xlsx" and table.sheet == "Arrivals"
    assert [column.name for column in table.columns] == ["gap", "when", "flag", "count"]
    assert [column.type for column in table.columns] == ["number", "text", "text", "number"]
    assert table.records == 3
    assert list(table.columns[0].values) == [1.5, 2.0, 3.0]
    assert list(table.columns[3].values) == [3.0, 4.0]
    assert table.preview[0] == (1.5, "2026-01-01T08:00:00", "TRUE", 3.0)


def test_an_xlsx_header_must_be_text() -> None:
    assert "number" in refused(xlsx((2024, "b"), (1, 2)), "xlsx").message
    assert "empty" in refused(xlsx(("a", None, "c"), (1, 2, 3)), "xlsx").message


def test_trailing_empty_header_cells_of_an_xlsx_are_not_columns() -> None:
    table = read_table(xlsx(("a", None), (1, None)), "xlsx")
    assert [column.name for column in table.columns] == ["a"]
    assert "more cells" in refused(xlsx(("a", None), (1, 2)), "xlsx").message


def edited(raw: bytes, member: str, change: dict[bytes, bytes]) -> bytes:
    source = zipfile.ZipFile(io.BytesIO(raw))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename == member:
                for old, new in change.items():
                    assert old in data
                    data = data.replace(old, new, 1)
            target.writestr(info, data)
    return out.getvalue()


SHEET = "xl/worksheets/sheet1.xml"
RELATIONSHIPS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


@pytest.mark.parametrize(
    "raw",
    [
        b"not a zip file",
        b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(600),  # password protected: OLE
        b"",
        xlsx(("a",), (1,))[:300],
    ],
)
def test_an_xlsx_that_cannot_be_opened_is_e189(raw: bytes) -> None:
    assert "Excel" in refused(raw, "xlsx").message


def test_an_xlsx_that_declares_xml_entities_is_e189() -> None:
    raw = edited(
        xlsx(("a",), (1,)), SHEET, {b"<worksheet": b'<!DOCTYPE w [<!ENTITY e "x">]><worksheet'}
    )
    refused(raw, "xlsx")


def test_a_number_cell_of_five_thousand_digits_is_e189_not_a_crash() -> None:
    raw = edited(xlsx(("a",), (7,)), SHEET, {b"<v>7</v>": b"<v>" + b"9" * 5000 + b"</v>"})
    refused(raw, "xlsx")


@pytest.mark.parametrize("value", [b"1e999", b"9" * 400, b"-1e999"])
def test_a_number_cell_beyond_a_float_is_text(value: bytes) -> None:
    raw = edited(xlsx(("a",), (7,)), SHEET, {b"<v>7</v>": b"<v>" + value + b"</v>"})
    table = read_table(raw, "xlsx")
    assert table.columns[0].type == "text"


def test_a_workbook_unpacking_beyond_the_limit_is_e189(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = xlsx(("a",), (1,))
    monkeypatch.setattr(data_files, "MAX_UNPACKED_BYTES", 100)
    assert "unpacked" in refused(raw, "xlsx").message


def test_a_workbook_without_a_worksheet_is_e189(monkeypatch: pytest.MonkeyPatch) -> None:
    class NoSheets:
        worksheets: tuple[object, ...] = ()

        def close(self) -> None:
            pass

    monkeypatch.setattr(data_files, "_open_workbook", lambda raw: NoSheets())
    assert "worksheet" in refused(xlsx(("a",), (1,)), "xlsx").message


def test_an_empty_first_worksheet_has_no_header_row() -> None:
    assert "no header row" in refused(xlsx(), "xlsx").message


def test_numbers_are_kept_as_float64() -> None:
    table = read_table(csv("a\n1\n2\n"), "csv")
    assert isinstance(table.columns[0].values, numpy.ndarray)
    assert table.columns[0].values.dtype == numpy.float64


def test_an_unknown_format_is_a_programming_error() -> None:
    with pytest.raises(ValueError):
        read_table(b"a\n1\n", "ods")


def test_a_workbook_header_of_spaces_is_no_header_row() -> None:
    assert "no header row" in refused(xlsx(("  ", None), (1, 2)), "xlsx").message


def test_an_excel_value_of_another_kind_is_its_text() -> None:
    from decimal import Decimal

    assert data_files._excel_cell(Decimal("1.5")) == "1.5"
    assert data_files._excel_cell(" 2 ") == 2.0


# --- encodings and delimiters (#260, M6-55; docs/research/m21-data-import.md 1 and 2) ---


@pytest.mark.parametrize(
    ("raw", "encoding"),
    [
        ("zeit\n\u00e4\n".encode("utf-8"), "utf-8"),
        ("zeit\n\u00e4\n".encode("utf-8-sig"), "utf-8"),
        (b"\xff\xfe" + "zeit\n\u00e4\n".encode("utf-16-le"), "utf-16-le"),
        (b"\xfe\xff" + "zeit\n\u00e4\n".encode("utf-16-be"), "utf-16-be"),
    ],
)
def test_utf_8_and_a_byte_order_mark_need_no_choice(raw: bytes, encoding: str) -> None:
    table = read_table(raw, "csv")
    assert (table.encoding, table.preview[0]) == (encoding, ("\u00e4",))


def test_a_byte_order_mark_decides_over_the_choice() -> None:
    raw = b"\xff\xfe" + "zeit\n\u00e4\n".encode("utf-16-le")
    assert read_table(raw, "csv", encoding="windows-1252").encoding == "utf-16-le"


@pytest.mark.parametrize(
    ("encoding", "text"),
    [
        ("windows-1252", "zeit,preis\n\u00e4,\u20ac\n"),
        ("iso-8859-1", "zeit\n\u00e4\n"),
        ("iso-8859-15", "preis\n\u20ac\n"),
        ("shift_jis", "\u6642\u9593\n\u6771\u4eac\n"),
        ("gb18030", "\u65f6\u95f4\n\u5317\u4eac\n"),
        ("utf-16-le", "zeit\n\u00e4\n"),
        ("utf-16-be", "zeit\n\u00e4\n"),
    ],
)
def test_another_encoding_is_read_when_chosen(encoding: str, text: str) -> None:
    table = read_table(text.encode(encoding), "csv", encoding=encoding)
    expected = tuple(text.splitlines()[1].split(","))
    assert (table.encoding, table.preview[0]) == (encoding, expected)


def test_text_that_is_not_utf_8_names_the_choice() -> None:
    problem = refused("zeit\n\u00e4\n".encode("windows-1252"))
    assert "UTF-8" in problem.message and "encoding" in problem.hint


def test_text_that_is_not_the_chosen_encoding_is_e189() -> None:
    with pytest.raises(UnreadableData) as caught:
        read_table(b"zeit\n\xff\xfe\x80\n", "csv", encoding="shift_jis")
    assert "Shift_JIS" in caught.value.message or "shift_jis" in caught.value.message


def test_an_encoding_outside_the_list_is_a_programming_error() -> None:
    with pytest.raises(ValueError, match="encoding"):
        read_table(b"a\n1\n", "csv", encoding="rot13")


@pytest.mark.parametrize(
    ("text", "delimiter"),
    [
        ("a,b\n1,2\n", ","),
        ("a;b\n1;2\n3;4\n", ";"),
        ("a\tb\n1\t2\n", "\t"),
        ("a|b\n1|2\n", "|"),
        ("only\n1\n2\n", ","),
        ('name;note\n"a, b";1\n', ";"),
    ],
)
def test_the_delimiter_is_sniffed_from_four(text: str, delimiter: str) -> None:
    table = read_table(csv(text), "csv")
    assert table.delimiter == delimiter
    assert len(table.columns) == len(text.splitlines()[0].split(delimiter))


def test_a_chosen_delimiter_is_used_as_given() -> None:
    table = read_table(csv("a;b\n1;2\n"), "csv", delimiter=",")
    assert (table.delimiter, [column.name for column in table.columns]) == (",", ["a;b"])


def test_a_decimal_comma_stays_text_a_known_gap() -> None:
    """docs/research/m21-data-import.md 2: a ';' file with 3,5 cells has text columns."""
    table = read_table(csv("a;b\n3,5;1\n"), "csv")
    assert (table.delimiter, [column.type for column in table.columns]) == (";", ["text", "number"])


def test_a_delimiter_outside_the_four_is_a_programming_error() -> None:
    with pytest.raises(ValueError, match="delimiter"):
        read_table(b"a\n1\n", "csv", delimiter=":")


def test_a_workbook_has_no_encoding_or_delimiter() -> None:
    table = read_table(xlsx(("a",), (1,)), "xlsx")
    assert (table.encoding, table.delimiter) == (None, None)


# --- a worksheet chosen by name (#260) ------------------------------------------------------


def two_sheets() -> bytes:
    """A workbook whose first sheet ``Arrivals`` has ``gap`` and second ``Repairs`` has
    ``minutes``."""
    workbook = openpyxl.Workbook()
    first = workbook.active
    assert first is not None
    first.title = "Arrivals"
    for row in (("gap",), (1.5,), (2.0,)):
        first.append(list(row))
    second = workbook.create_sheet("Repairs")
    for row in (("minutes",), (10,), (20,), (30,)):
        second.append(list(row))
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def test_a_workbook_is_read_from_its_first_sheet_unless_another_is_named() -> None:
    first = read_table(two_sheets(), "xlsx")
    assert (first.sheet, [column.name for column in first.columns]) == ("Arrivals", ["gap"])
    assert first.sheets == ("Arrivals", "Repairs")
    chosen = read_table(two_sheets(), "xlsx", sheet="Repairs")
    assert (chosen.sheet, [column.name for column in chosen.columns]) == ("Repairs", ["minutes"])
    assert list(chosen.columns[0].values) == [10.0, 20.0, 30.0]
    assert chosen.records == 3 and chosen.sheets == ("Arrivals", "Repairs")


@pytest.mark.parametrize("name", ["Nope", "repairs", " Repairs", ""])
def test_a_sheet_the_workbook_lacks_is_unknown_and_its_sheets_are_named(name: str) -> None:
    """A name is taken as Excel shows it, exactly: another case or a space is another name."""
    with pytest.raises(UnknownSheet) as caught:
        read_table(two_sheets(), "xlsx", sheet=name)
    assert isinstance(caught.value, UnreadableData)
    assert "'Arrivals', 'Repairs'" in caught.value.message
    assert name == "" or name not in caught.value.message.split("it has")[0]


def test_a_refusal_lists_at_most_twenty_sheets() -> None:
    raw = xlsx(("x",), (1,), sheets=tuple(f"S{index}" for index in range(30)))
    with pytest.raises(UnknownSheet) as caught:
        read_table(raw, "xlsx", sheet="Nope")
    assert caught.value.message.endswith("and 11 more.")


def test_a_csv_has_no_sheet() -> None:
    with pytest.raises(ValueError, match="worksheets"):
        read_table(b"x\n1\n", "csv", sheet="Sheet1")
    assert read_table(b"x\n1\n", "csv").sheets == ()


def empty_first_sheet() -> bytes:
    """A workbook whose first sheet ``Notes`` is empty and second ``Repairs`` has data."""
    workbook = openpyxl.Workbook()
    first = workbook.active
    assert first is not None
    first.title = "Notes"
    second = workbook.create_sheet("Repairs")
    for row in (("minutes",), (10,), (20,)):
        second.append(list(row))
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def test_a_sheet_that_cannot_be_read_names_the_others() -> None:
    """Review of PR #489: a workbook whose first sheet has no header names its worksheets,
    so its data on another sheet can be reached with ``sheet``."""
    with pytest.raises(UnreadableData) as caught:
        read_table(empty_first_sheet(), "xlsx")
    assert not isinstance(caught.value, UnknownSheet)
    assert "'Notes', 'Repairs'" in caught.value.message
    assert "'sheet'" in caught.value.message
    assert read_table(empty_first_sheet(), "xlsx", sheet="Repairs").records == 2


def test_a_one_sheet_workbook_s_refusal_is_as_it_was() -> None:
    raw = xlsx()
    with pytest.raises(UnreadableData) as caught:
        read_table(raw, "xlsx")
    assert "worksheets are" not in caught.value.message


def test_a_refusal_carries_every_worksheet_name_while_its_message_shows_twenty() -> None:
    """Review of PR #489: the message names at most 20 worksheets, so ``sheets`` carries
    them all, in order, for a client to read, a name holding ``', '`` included."""
    names = ("Notes", *(f"S{index}" for index in range(24)), "a', 'b")
    workbook = openpyxl.Workbook()
    first = workbook.active
    assert first is not None
    first.title = names[0]
    for title in names[1:]:
        workbook.create_sheet(title).append(["other"])
    out = io.BytesIO()
    workbook.save(out)
    with pytest.raises(UnreadableData) as unreadable:
        read_table(out.getvalue(), "xlsx")
    assert unreadable.value.sheets == names
    assert unreadable.value.message.count("'S") == 19
    with pytest.raises(UnknownSheet) as unknown:
        read_table(out.getvalue(), "xlsx", sheet="Nope")
    assert unknown.value.sheets == names


def test_a_worksheet_title_with_a_tab_or_line_break_is_listed_and_can_be_chosen() -> None:
    """Review of PR #489: a title may hold a tab, LF or CR; the one listed reads it."""
    workbook = openpyxl.Workbook()
    first = workbook.active
    assert first is not None
    first.title = "Notes"
    second = workbook.create_sheet("Line\tone\ntwo\rthree")
    for row in (("minutes",), (10,), (20,)):
        second.append(list(row))
    out = io.BytesIO()
    workbook.save(out)
    with pytest.raises(UnreadableData) as caught:
        read_table(out.getvalue(), "xlsx")
    title = caught.value.sheets[1]
    assert title == "Line\tone\ntwo\rthree"
    assert read_table(out.getvalue(), "xlsx", sheet=title).records == 2


def test_a_damaged_first_worksheet_names_the_others() -> None:
    """Review of PR #489: a first worksheet that cannot be parsed refuses the workbook,
    naming its worksheets, and another is still read with ``sheet``."""
    raw = edited(two_sheets(), SHEET, {b"</worksheet>": b""})
    with pytest.raises(UnreadableData) as caught:
        read_table(raw, "xlsx")
    assert caught.value.sheets == ("Arrivals", "Repairs")
    assert "'Arrivals', 'Repairs'" in caught.value.message
    assert read_table(raw, "xlsx", sheet="Repairs").records == 3


# --- what an .xlsx scan costs (#562; spec 3 "Service rules", What an input may cost) -------


class Scan:
    """What a read took: the rows and cells openpyxl handed over, and the cells converted.
    Counted, not timed: coverage's tracing alone takes a read of a million rows past a
    second on a CI runner (run 51102837811)."""

    def __init__(self) -> None:
        self.rows = self.cells = self.converted = 0

    def counted(self, rows: Iterable[Sequence[object]]) -> Iterator[Sequence[object]]:
        for row in rows:
            self.rows += 1
            self.cells += len(row)
            yield row


@pytest.fixture
def scan(monkeypatch: pytest.MonkeyPatch) -> Scan:
    taken = Scan()
    walk, convert = ReadOnlyWorksheet.iter_rows, data_files._excel_cell

    def iter_rows(sheet: ReadOnlyWorksheet, **options: bool) -> Iterator[Sequence[object]]:
        return taken.counted(walk(sheet, **options))

    def excel_cell(value: object) -> Cell:
        taken.converted += 1
        return convert(value)

    monkeypatch.setattr(ReadOnlyWorksheet, "iter_rows", iter_rows)
    monkeypatch.setattr(data_files, "_excel_cell", excel_cell)
    return taken


def far_cell(cell: str, *header: object) -> bytes:
    """A workbook of ``header`` and one value at ``cell``: openpyxl's reader hands over a
    full-width empty row for every row before it (the review's 4.9 KB file, #562)."""
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.append(list(header))
    sheet[cell] = 1
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def test_the_review_s_far_cell_workbook_is_refused_in_under_a_second(scan: Scan) -> None:
    raw = far_cell("XFD1048576", "a", "b")
    assert len(raw) < 6_000
    started = time.process_time()
    problem = refused(raw, "xlsx")
    assert time.process_time() - started < 1.0  # the issue's bound; about 0.06 s traced
    assert "empty ones included" in problem.message
    assert scan.cells <= MAX_CELLS + 16_384 and scan.converted <= 16_384


def test_a_row_number_beyond_excel_s_is_refused_for_its_rows(scan: Scan) -> None:
    """openpyxl takes any row number the XML gives; the rows before it are scanned."""
    far = b"9999999"
    change = {b":B1048576": b":B" + far, b'r="1048576"': b'r="' + far + b'"'}
    raw = edited(far_cell("B1048576", "a"), SHEET, change | {b'r="B1048576"': b'r="B' + far + b'"'})
    problem = refused(raw, "xlsx")
    assert "rows" in problem.message and "empty ones included" in problem.message
    assert scan.rows == MAX_RECORDS + 2  # the header, the limit and the row that passes it
    assert scan.converted <= 2


def test_the_empty_rows_before_a_far_cell_are_not_converted(scan: Scan) -> None:
    table = read_table(far_cell("B1048576", "a", "b"), "xlsx")
    assert table.records == 1
    assert scan.rows == MAX_RECORDS and scan.converted <= 4


def test_empty_rows_count_against_the_record_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(data_files, "MAX_RECORDS", 5)
    assert read_table(xlsx(("a",), (1,), (None,), (None,), (None,), (2,)), "xlsx").records == 2
    assert "rows" in refused(far_cell("A8", "a"), "xlsx").message


def test_empty_cells_beyond_the_header_count_and_are_passed_over(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A styled but empty cell far right makes every row that wide: counted, not refused."""
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    assert sheet is not None
    for row in (("a",), (1,), (2,), (" ",)):
        sheet.append(list(row))
    sheet["Z1"].font = openpyxl.styles.Font(bold=True)
    sheet["Z3"] = "   "
    out = io.BytesIO()
    workbook.save(out)
    table = read_table(out.getvalue(), "xlsx")
    assert table.records == 2 and list(table.columns[0].values) == [1.0, 2.0]
    monkeypatch.setattr(data_files, "MAX_CELLS", 3 * 26 - 1)
    assert "cells" in refused(out.getvalue(), "xlsx").message


def test_rows_before_the_header_are_counted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(data_files, "MAX_RECORDS", 5)
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet["A9"] = "a"
    out = io.BytesIO()
    workbook.save(out)
    assert "rows" in refused(out.getvalue(), "xlsx").message


def test_a_header_of_16384_names_is_read(scan: Scan) -> None:
    names = tuple(f"c{number}" for number in range(16_384))
    table = read_table(xlsx(names, tuple(range(16_384))), "xlsx")
    assert len(table.columns) == 16_384 and table.records == 1
    assert scan.converted <= 16_384 + 1


def test_a_header_of_16384_names_and_a_far_cell_is_refused_for_its_cells(scan: Scan) -> None:
    names = [f"c{number}" for number in range(16_384)]
    assert "cells" in refused(far_cell("A1048576", *names), "xlsx").message
    assert scan.cells <= MAX_CELLS + 16_384 and scan.converted <= 1


class Work:
    """How often the texts made by ``text`` are hashed or compared. Searching a list compares
    each entry, and making a set hashes each, so a check that does either once an item takes
    steps that grow with the square of the items. Counted, not timed: a ratio of times failed
    on a busy GitHub runner (PR #678). A set copied from a set hashes nothing, so that one
    form is not seen."""

    def __init__(self) -> None:
        self.steps = 0

    def text(self, value: str) -> str:
        work = self

        class Text(str):
            def __hash__(self) -> int:
                work.steps += 1
                return str.__hash__(self)

            def __eq__(self, other: object) -> bool:
                work.steps += 1
                return str.__eq__(self, other)

            def __str__(self) -> str:
                return self

            def strip(self, _characters: str | None = None, /) -> str:
                return self

        return Text(value)


def test_checking_a_header_s_names_takes_steps_that_grow_with_their_number() -> None:
    """16,384 names compared each with every one before it took seconds (#562)."""
    work = Work()
    names = [work.text(f"c{number}") for number in range(1_000)]
    read = data_files._header(names)
    assert 0 < work.steps <= 4 * 1_000  # two a name; a list or set of them all, 499,500
    assert read == names


def shared_string(text: str, *rows: int) -> bytes:
    """A workbook whose header names ``rows[0]`` columns and whose later rows have the given
    numbers of cells, every one the one shared string ``text`` (review of PR #661)."""
    header = "".join(f'<c t="inlineStr"><is><t>c{n}</t></is></c>' for n in range(rows[0]))
    cells = "".join("<row>" + '<c t="s"><v>0</v></c>' * count + "</row>" for count in rows[1:])
    data = f"<sheetData><row>{header}</row>{cells}</sheetData>".encode()
    raw = replaced(xlsx(("a",)), SHEET, rb"<dimension [^>]*>", b"")
    raw = replaced(raw, SHEET, rb"<sheetData>.*</sheetData>", data)
    part = f'<Override PartName="/xl/sharedStrings.xml" ContentType="{SHARED_STRINGS}"/></Types>'
    raw = replaced(raw, "[Content_Types].xml", rb"</Types>$", part.encode())
    out = io.BytesIO(raw)
    with zipfile.ZipFile(out, "a", zipfile.ZIP_DEFLATED) as archive:
        strings = f'<sst xmlns="{SHEET_MAIN_NS}"><si><t>{text}</t></si></sst>'
        archive.writestr("xl/sharedStrings.xml", strings)
    return out.getvalue()


def replaced(raw: bytes, member: str, pattern: bytes, new: bytes) -> bytes:
    source = zipfile.ZipFile(io.BytesIO(raw))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for name in source.namelist():
            data = source.read(name)
            if name == member:
                data, count = re.subn(pattern, lambda _: new, data.strip(), flags=re.DOTALL)
                assert count == 1
            target.writestr(name, data)
    return out.getvalue()


def test_a_cell_s_text_is_at_most_excel_s_length(scan: Scan) -> None:
    longest = shared_string("x" * 32_767, 1, 1)
    assert read_table(longest, "xlsx").columns[0].type == "text"
    scan.converted = 0
    problem = refused(shared_string("9" * 200_000 + "x", 1, *[1] * 200), "xlsx")
    assert "32767 characters" in problem.message
    assert scan.converted == 1  # the header's: refused before the text is matched


def test_a_shared_string_counts_for_every_cell_that_names_it(
    monkeypatch: pytest.MonkeyPatch, scan: Scan
) -> None:
    """A file holds the string once, so neither its size nor its cells bound the work."""
    raw = shared_string("x" * 10_000, 1, *[1] * 100)
    assert data_files._unpacked_size(raw) < 100_000
    assert read_table(raw, "xlsx").records == 100
    monkeypatch.setattr(data_files, "MAX_UNPACKED_BYTES", 100_000)
    scan.converted = 0
    assert "characters of text" in refused(raw, "xlsx").message
    assert scan.converted <= 10


def test_a_workbook_s_preview_is_cut_as_a_parquet_file_s() -> None:
    read_table = data_files.read_table  # the child cuts it
    preview = read_table(shared_string("y" * 32_767, 100, *[100] * 10), "xlsx").preview
    assert len(preview) == PREVIEW_RECORDS
    assert preview[0][0] == "y" * (PREVIEW_CHARACTERS - 1) + "…"
    full = read_table(shared_string("y" * 32_767, 1000, *[1000] * 10), "xlsx").preview
    assert sum(len(str(cell)) for row in full for cell in row) <= PREVIEW_TEXT_BYTES
    wide = read_table(shared_string("y", 16_384, *[16_384] * 10), "xlsx").preview
    assert len(wide) == PREVIEW_CELLS // 16_384


def test_a_text_that_is_nearly_a_number_is_matched_without_backtracking() -> None:
    """Going back through the digits took 49 ns a character, and a workbook may hold 512
    million (review of PR #661); one pass over them takes about as long as a plain scan."""
    text = "9" * 1_000_000 + "x"

    def seconds(match: Callable[[], object]) -> float:
        taken = []
        for _ in range(5):
            started = time.process_time()
            assert match()
            taken.append(time.process_time() - started)
        return min(taken)

    scan = seconds(lambda: re.fullmatch("[0-9]*x", text))
    assert seconds(lambda: data_files._text_cell(text) == text) < 10 * scan


def many_sheets(count: int) -> bytes:
    """A workbook of ``count`` sheets that are all one part of the file."""
    sheets = "".join(f'<sheet name="s{n}" sheetId="{n}" r:id="rId1"/>' for n in range(1, count + 1))
    names = f'<sheets xmlns:r="{RELATIONSHIPS}">{sheets}</sheets>'
    return replaced(xlsx(("a",), (1,)), "xl/workbook.xml", rb"<sheets>.*</sheets>", names.encode())


def test_worksheets_that_share_one_part_are_refused_before_one_is_parsed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """openpyxl parses a sheet's part to find its size as it opens the workbook, once for each
    sheet that names it: 100 sheets of one 830 KB part took 28.7 s (review of PR #661)."""
    assert read_table(many_sheets(1), "xlsx").records == 1
    sizes: list[object] = []
    monkeypatch.setattr(ReadOnlyWorksheet, "_get_size", sizes.append)
    assert "same part" in refused(many_sheets(2), "xlsx").message
    assert not sizes


def absent_sheets(sheets: int, entries: int) -> bytes:
    """A workbook of ``sheets`` sheets whose parts are not among its ``entries`` empty ones."""
    listed = "".join(f'<sheet name="s{n}" sheetId="{n + 1}" r:id="r{n}"/>' for n in range(sheets))
    parts = "".join(
        f'<Relationship Id="r{n}" Type="{RELATIONSHIPS}/worksheet" Target="/xl/z/a{n}.xml"/>'
        for n in range(sheets)
    )
    names = f'<sheets xmlns:r="{RELATIONSHIPS}">{listed}</sheets>'
    raw = replaced(xlsx(("a",)), "xl/workbook.xml", rb"<sheets>.*</sheets>", names.encode())
    end = f"{parts}</Relationships>".encode()
    raw = replaced(raw, "xl/_rels/workbook.xml.rels", rb"</Relationships>$", end)
    out = io.BytesIO(raw)
    with zipfile.ZipFile(out, "a") as archive:
        for n in range(entries):
            archive.writestr(f"xl/z/{n}.xml", b"")
    return out.getvalue()


def test_opening_a_workbook_takes_steps_that_grow_with_its_sheets_and_parts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """openpyxl looked each sheet's part up in a list of them all, so 10,000 sheets and 40,000
    parts took sixteen times as long as a quarter of both (second review of PR #661)."""
    work = Work()
    names, find_sheets = zipfile.ZipFile.namelist, WorkbookParser.find_sheets

    def counted_sheets(parser: WorkbookParser) -> Iterator[tuple[object, Relationship]]:
        for sheet, part in find_sheets(parser):
            part.target = work.text(part.target)
            yield sheet, part

    monkeypatch.setattr(
        zipfile.ZipFile, "namelist", lambda archive: [work.text(name) for name in names(archive)]
    )
    monkeypatch.setattr(WorkbookParser, "find_sheets", counted_sheets)
    for raw in (
        absent_sheets(200, 200),
        xlsx(("a",), (1,), sheets=tuple(f"s{number}" for number in range(199))),
    ):
        work.steps = 0
        with contextlib.suppress(UnreadableData):  # the first has no worksheet to read
            read_table(raw, "xlsx")
        # A few for each of 200 sheets and some 200 parts; each sheet with every one before
        # it is 19,900, and with every part 40,000.
        assert 400 <= work.steps <= 5 * 400, work.steps


def test_a_workbook_of_too_many_sheets_is_refused_before_one_is_parsed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = xlsx(("a",), (1,), sheets=("b", "c"))
    monkeypatch.setattr(data_files, "MAX_SHEETS", 3)
    assert read_table(raw, "xlsx").records == 1
    monkeypatch.setattr(data_files, "MAX_SHEETS", 2)
    monkeypatch.setattr(ReadOnlyWorksheet, "_get_size", None)
    assert "3 sheets; at most 2" in refused(raw, "xlsx").message


def test_a_workbook_with_a_chart_sheet_is_read_without_its_charts() -> None:
    workbook = openpyxl.Workbook()
    chart = workbook.create_chartsheet("Chart", 0)
    chart.add_chart(BarChart())
    sheet = workbook["Sheet"]
    sheet.append(["a"])
    sheet.append([1])
    sheet.print_area = "A1:A2"
    out = io.BytesIO()
    workbook.save(out)
    table = read_table(out.getvalue(), "xlsx")
    assert table.sheets == ("Sheet",) and table.records == 1
