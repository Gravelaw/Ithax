"""Reading an ``.xlsx`` file in the bounded child process (#561; spec 3 "Service rules",
Outside files are decoded outside the service).

openpyxl never runs in the service's process: ``read_table`` starts ``ithax.model.data_child``,
as it does for Parquet, and any end of the child but its answer is E189. Each test that reads
through ``read_table`` or ``read_bounded`` runs a real, fresh process.
"""

import errno
import io
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any, cast

import openpyxl
import pytest

from ithax.model import bounded_child, data_child, data_files
from ithax.model.data import ColumnProblem, DataColumn, DataFile, read_column
from ithax.model.data_files import (
    FailedReader,
    StoppedReader,
    UnknownSheet,
    UnreadableData,
    read_bounded,
    read_here,
    read_table,
)
from platforms import posix_only
from properties.hostile_files import shared_relationships


def xlsx(*rows: tuple[object, ...], title: str = "Arrivals", other: str | None = None) -> bytes:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = title
    for row in rows:
        sheet.append(list(row))
    if other is not None:
        workbook.create_sheet(other).append(["other"])
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def replaced_title(raw: bytes, title: str) -> bytes:
    """The workbook ``raw`` with its worksheet ``Arrivals`` named ``title``, of any length."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as old, zipfile.ZipFile(out, "w") as new:
        for item in old.infolist():
            held = old.read(item)
            if item.filename == "xl/workbook.xml":
                assert held.count(b"Arrivals") == 1
                held = held.replace(b"Arrivals", title.encode())
            new.writestr(item, held)
    return out.getvalue()


ROWS = (("minutes", "day", "blank"), (1.5, "Mon", None), (-0.0, "Tue", None), (1e308, None, None))


def answer(raw: bytes, sheet: str | None = None) -> bytes:
    """``data_child.main`` in this process, its limits not applied."""
    sink = io.BytesIO()
    request = data_files.reader_request(raw, "xlsx", sheet, 2**29)
    argv = ["--memory", "123", "--cpu", "45"]
    assert data_child.main(argv, io.BytesIO(request), sink, lambda _memory, _cpu: None) == 0
    return sink.getvalue()


def test_a_workbook_is_the_same_table_from_the_child_as_read_here() -> None:
    raw = xlsx(*ROWS, other="Räumé, 'b'")
    read, here = read_table(raw, "xlsx"), read_here(raw, "xlsx")
    assert read == here
    assert [list(column.values) for column in read.columns] == [[1.5, -0.0, 1e308], [], []]
    assert (read.sheet, read.sheets) == ("Arrivals", ("Arrivals", "Räumé, 'b'"))


def test_openpyxl_is_never_imported_in_the_reading_process(tmp_path: Path) -> None:
    file = tmp_path / "a.xlsx"
    file.write_bytes(xlsx(*ROWS))
    script = (
        "import sys; from pathlib import Path; from ithax.model.data_files import read_table; "
        "assert read_table(Path(sys.argv[1]).read_bytes(), 'xlsx').records == 3; "
        "assert not any(name.split('.')[0] == 'openpyxl' for name in sys.modules)"
    )
    done = subprocess.run(
        [sys.executable, "-I", "-c", script, str(file)],
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr.decode()


@pytest.mark.parametrize("name", ["--decoded=1", "-x", "Räumé 数", "a\tb", 'say "x"', "\0", ""])
def test_a_worksheet_s_name_reaches_the_child_as_it_is(name: str) -> None:
    # On a command line a name could read as an option, and a NUL cannot be sent at all.
    with pytest.raises(UnknownSheet) as caught:
        read_table(xlsx(*ROWS), "xlsx", sheet=name)
    assert caught.value.sheets == ("Arrivals",)


def test_a_worksheet_whose_name_looks_like_an_option_is_read() -> None:
    raw = xlsx(("other",), title="Notes", other="--decoded=1")
    assert read_table(raw, "xlsx", sheet="--decoded=1").sheet == "--decoded=1"


@pytest.mark.parametrize("name", ["T" * 140_000, "\N{GRINNING FACE}" * 11_000], ids=["T", "face"])
def test_a_worksheet_s_name_of_any_length_is_read_again(name: str) -> None:
    """Review of PR #676: the import named no worksheet and recorded its long name, which was
    then too long for a process argument, so every fit and run called the file damaged."""
    raw = replaced_title(xlsx(*ROWS, title="Arrivals"), name)
    assert read_table(raw, "xlsx").sheet == name
    entry = DataFile("a.xlsx", (DataColumn("minutes"),), "0" * 64, format="xlsx", sheet=name)
    found = read_column(entry, raw, "minutes")
    assert not isinstance(found, ColumnProblem) and len(found) == 3
    with pytest.raises(UnknownSheet):
        read_table(xlsx(*ROWS), "xlsx", sheet=name)


def test_a_refusal_keeps_its_kind_its_words_and_its_worksheets() -> None:
    raw = xlsx(("a", 2), title="Notes", other="Data")
    with pytest.raises(UnreadableData) as here:
        read_here(raw, "xlsx")
    with pytest.raises(UnreadableData) as caught:
        read_table(raw, "xlsx")
    assert type(caught.value) is UnreadableData
    assert caught.value.message == here.value.message
    assert caught.value.hint == here.value.hint
    assert caught.value.sheets == ("Notes", "Data")


def test_a_workbook_with_a_warning_for_every_cell_is_read() -> None:
    """openpyxl warns once for each date out of range; 2,000 of them are 479 KB of standard
    error, past the 64 KiB the parent reads, which ends the child."""
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.append(["day"])
    for row in range(2000):
        sheet.cell(row + 2, 1, 1e7 + row).number_format = "yyyy-mm-dd"
    out = io.BytesIO()
    workbook.save(out)
    assert read_table(out.getvalue(), "xlsx").records == 2000


@pytest.mark.parametrize(
    "ended",
    [
        "memory",
        "time",
        pytest.param("signal", marks=posix_only("the child is a shell script")),
        "start",
    ],
)
def test_each_way_the_child_can_end_is_one_e189_and_the_next_read_works(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, ended: str
) -> None:
    raw = xlsx(*ROWS)
    options: dict[str, float] = {}
    with monkeypatch.context() as patched:
        if ended == "memory":
            options = {"memory_bytes": 32 * 2**20}  # too little to load the reader
        elif ended == "time":
            options = {"seconds": 0.001}
        elif ended == "signal":
            script = tmp_path / "child"
            script.write_text("#!/bin/sh\nkill -ABRT $$\n")
            script.chmod(0o755)
            patched.setattr(sys, "executable", str(script))
        else:
            patched.setattr(sys, "executable", "/nonexistent/python")
        with pytest.raises(StoppedReader) as caught:
            read_bounded(raw, "xlsx", **options)  # type: ignore[arg-type]
    said = caught.value.message + caught.value.hint
    if ended == "start":  # nothing was read, so nothing is said of the file (#699)
        assert "could not start the process that reads it" in said and "restart Ithax" in said
        assert not any(word in said for word in ("damaged", "memory", "smaller file"))
    else:  # named, or as one of two causes
        assert ("more than 0.001 s" if ended == "time" else "more memory") in said
    assert read_table(raw, "xlsx").records == 3


def test_sheets_that_share_a_relationships_part_are_ended_at_the_deadline() -> None:
    """The third review of PR #661 (#567): openpyxl parses the part once a sheet, about 0.12 s
    for these, and no count sees it, so only the deadline bounds it (2,500 sheets take 282 s
    of the 300 s; `docs/decisions/2026-12-23-xlsx-in-the-data-child.md`)."""
    with pytest.raises(StoppedReader, match="took more than 2 s"):
        read_bounded(shared_relationships(160), "xlsx", seconds=2)
    assert read_table(xlsx(*ROWS), "xlsx").records == 3


def chained() -> Exception:
    """A decoder's own exception, raised while it dealt with running out of memory."""
    error = ValueError("a kind of its own")
    error.__context__ = MemoryError()
    return error


def parser_error(module: str, code: int) -> Exception:
    """An XML parser's exception with ``code``, as lxml and Expat give theirs."""
    error: Any = type("XMLError", (SyntaxError,), {"__module__": module})("unknown error")
    error.code = code
    return cast(Exception, error)


#: Out of memory in each parser: lxml's on 4,194,304 cell styles at the real 4 GiB (PR #676).
LXML, EXPAT = parser_error("lxml.etree", 2), parser_error("xml.etree.ElementTree", 1)


def test_the_parsers_codes_for_out_of_memory_are_theirs() -> None:
    from xml.etree.ElementTree import ParseError
    from xml.parsers.expat import errors

    assert ParseError.__module__ == "xml.etree.ElementTree"
    assert errors.codes[errors.XML_ERROR_NO_MEMORY] == 1
    etree = pytest.importorskip("lxml.etree")
    assert etree.XMLSyntaxError.__module__ == "lxml.etree"
    assert etree.ErrorTypes.ERR_NO_MEMORY == 2


@pytest.mark.parametrize("code", [4, 73])
def test_xml_that_is_damaged_says_both_causes(monkeypatch: pytest.MonkeyPatch, code: int) -> None:
    def broken(*_args: object) -> object:
        raise parser_error("lxml.etree", code)

    monkeypatch.setattr(data_files, "_open_workbook", broken)
    with pytest.raises(UnreadableData) as caught:
        data_files._child_table(answer(xlsx(*ROWS)), "xlsx")
    assert type(caught.value) is FailedReader  # kept across the process
    assert "it is damaged, or it needs more memory" in caught.value.message


def test_a_file_that_is_not_a_workbook_is_told_so_and_nothing_of_memory() -> None:
    with pytest.raises(UnreadableData) as caught:
        read_table(b"\xd0\xcf\x11\xe0 a workbook with a password", "xlsx")
    assert "password" in caught.value.message and "memory" not in caught.value.message


@pytest.mark.parametrize("where", ["_open_workbook", "_worksheet"])
@pytest.mark.parametrize(
    "error",
    [MemoryError(), OSError(errno.ENOMEM, "Cannot allocate memory"), chained(), LXML, EXPAT],
    ids=["memory", "enomem", "chained", "lxml", "expat"],
)
def test_running_out_of_memory_is_never_said_to_be_a_damaged_workbook(
    monkeypatch: pytest.MonkeyPatch, where: str, error: Exception
) -> None:
    """A workbook read under a tight limit raised ``ENOMEM`` as a module was loaded (CI run
    51370926524)."""

    def exhausted(*_args: object) -> object:
        raise error

    monkeypatch.setattr(data_files, where, exhausted)
    with pytest.raises(StoppedReader) as caught:
        data_files._child_table(answer(xlsx(*ROWS)), "xlsx")
    assert "more memory" in caught.value.message


@pytest.mark.parametrize("where", ["_open_workbook", "_worksheet"])
@pytest.mark.parametrize("error", [ImportError("no room"), SystemError("no exception set")])
def test_an_error_of_the_reader_itself_ends_it_and_is_not_the_file_s(
    monkeypatch: pytest.MonkeyPatch, where: str, error: Exception
) -> None:
    def broken(*_args: object) -> object:
        raise error

    monkeypatch.setattr(data_files, where, broken)
    with pytest.raises(type(error)):  # the child exits with a status: StoppedReader
        answer(xlsx(*ROWS))


@pytest.mark.parametrize("asked", [None, "Nope"])
def test_worksheet_names_too_long_to_send_are_one_refusal(
    monkeypatch: pytest.MonkeyPatch, asked: str | None
) -> None:
    workbook = openpyxl.load_workbook(io.BytesIO(xlsx(*ROWS)))
    for number in range(20):
        workbook.create_sheet(f"{number:031d}")
    out = io.BytesIO()
    workbook.save(out)
    raw = out.getvalue()
    monkeypatch.setattr(data_child, "ANSWER_LINE_BYTES", 500)
    line = answer(raw, asked)
    with pytest.raises(UnreadableData) as caught:
        data_files._child_table(line, "xlsx")
    assert caught.value.message == data_child.TOO_WIDE.message
    assert caught.value.sheets == ()


@pytest.mark.parametrize(
    "line",
    [
        b'{"records": 0, "columns": [], "preview": [], "sheet": 1, "sheets": []}\n',
        b'{"records": 0, "columns": [], "preview": [], "sheet": "a", "sheets": [1]}\n',
        b'{"refused": {"message": "m", "hint": "h", "kind": "other", "sheets": []}}\n',
        b'{"refused": {"message": 1, "hint": "h", "kind": "content", "sheets": []}}\n',
        b'{"refused": 1}\n',
    ],
)
def test_an_answer_outside_the_protocol_is_e189(line: bytes) -> None:
    with pytest.raises(StoppedReader) as caught:
        data_files._child_table(line, "xlsx")
    assert "cannot be read as an Excel workbook" in caught.value.message


def test_a_stopped_reader_is_its_own_problem_of_a_column(monkeypatch: pytest.MonkeyPatch) -> None:
    entry = DataFile("a.xlsx", (DataColumn("minutes"),), "0" * 64, format="xlsx", sheet="Arrivals")
    assert not isinstance(read_column(entry, xlsx(*ROWS), "minutes"), ColumnProblem)
    monkeypatch.setattr(sys, "executable", "/nonexistent/python")
    found = read_column(entry, xlsx(*ROWS), "minutes")
    assert isinstance(found, ColumnProblem) and found.kind == "stopped"
    assert found.message.startswith("the file was not read: Ithax could not start")


def test_a_read_whose_turn_does_not_come_blames_no_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """#655: nothing was read, so nothing is said of the file."""
    monkeypatch.setattr(bounded_child._allowed, "most", 0)
    monkeypatch.setattr(bounded_child, "TURN_WAIT_S", 0.0)
    entry = DataFile("a.xlsx", (DataColumn("minutes"),), "0" * 64, format="xlsx", sheet="Arrivals")
    found = read_column(entry, xlsx(*ROWS), "minutes")
    assert isinstance(found, ColumnProblem) and found.kind == "busy"
    assert "other files" in found.message and "damaged" not in found.message
