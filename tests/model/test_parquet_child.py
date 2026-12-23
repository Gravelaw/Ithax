"""Reading a Parquet file in a bounded child process (third review of PR #539).

Nothing in a Parquet file the user supplies is trusted in the service's process: pyarrow's
C++ aborts on some damaged footers, and a footer that understates its sizes leads it to
decode gigabytes before any count. The service reads the file in a child process with a
memory and a time limit, and any end of the child but its answer is E189. Each test here
that reads through the child runs it as a real, fresh process.
"""

import io
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from ithax.model import data_child, data_files
from ithax.model.data_files import Table, UnreadableData, read_bounded, read_table
from ithax.strict_json import json_text


def parquet(table: pa.Table, **options: object) -> bytes:
    out = io.BytesIO()
    pq.write_table(table, out, **options)
    return out.getvalue()


#: What a file whose reader failed is told: memory cannot be ruled out (reviews of PR #676).
FAILED = (
    "The file cannot be read as Parquet: it is damaged, or it needs more memory than Ithax allows."
)


def read_parquet_bounded(raw: bytes, **options: Any) -> Table:
    return read_bounded(raw, "parquet", **options)


def child_table(answer: bytes) -> Table:
    return data_files._child_table(answer, "parquet")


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


def varint(value: int) -> bytes:
    out = bytearray()
    while True:  # bound: seven bits a turn, so at most ten turns for a 64-bit value.
        byte, value = value & 0x7F, value >> 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


def understating(raw: bytes) -> bytes:
    """``raw`` with every column chunk's ``total_uncompressed_size`` in its footer rewritten
    as the smallest value of the same encoded length, as a hostile writer could."""
    metadata = pq.ParquetFile(io.BytesIO(raw)).metadata
    length = int.from_bytes(raw[-8:-4], "little")
    start = len(raw) - 8 - length
    footer = bytearray(raw[start:-8])
    for group in range(metadata.num_row_groups):
        for index in range(metadata.num_columns):
            size = metadata.row_group(group).column(index).total_uncompressed_size
            encoded = varint(size * 2)  # zigzag of a positive i64
            smallest = b"\x80" * (len(encoded) - 1) + b"\x01"
            at = footer.find(encoded)
            assert at >= 0
            footer[at : at + len(encoded)] = smallest
    return raw[:start] + bytes(footer) + raw[-8:]


def test_a_footer_that_aborts_pyarrow_is_e189_and_the_service_goes_on() -> None:
    raw = aborting()
    # Read in this process, it ends the process: run alone, it aborts.
    alone = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "import sys; from ithax.model.data_files import "
            "read_parquet_here; read_parquet_here(sys.stdin.buffer.read())",
        ],
        input=raw,
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert alone.returncode != 0
    with pytest.raises(UnreadableData) as caught:
        read_table(raw, "parquet")
    assert caught.value.message == FAILED


def test_a_footer_that_understates_its_sizes_is_counted_after_all() -> None:
    honest = parquet(pa.table({"note": pa.array(["x" * 2**20] * 8)}), compression="zstd")
    raw = understating(honest)
    stored = pq.ParquetFile(io.BytesIO(raw)).metadata.row_group(0).column(0)
    assert stored.total_uncompressed_size <= 2**20 < 8 * 2**20
    with pytest.raises(UnreadableData) as caught:
        read_parquet_bounded(raw, decoded_bytes=2 * 2**20)
    assert caught.value.message == "The file decodes to more than 512 MiB."
    assert read_parquet_bounded(raw).records == 8


def test_the_child_s_memory_limit_holds_and_its_end_is_e189() -> None:
    raw = parquet(pa.table({"x": pa.array([1.0, 2.0])}))
    assert read_parquet_bounded(raw).records == 2
    # A 64 MiB data segment is too little to load pyarrow: the child ends, the read is E189.
    with pytest.raises(UnreadableData) as caught:
        read_parquet_bounded(raw, memory_bytes=64 * 2**20)
    assert caught.value.message == FAILED


def test_the_child_s_time_limit_holds() -> None:
    raw = parquet(pa.table({"x": pa.array([1.0])}))
    with pytest.raises(UnreadableData) as caught:
        read_parquet_bounded(raw, seconds=0.001)
    assert caught.value.message == "The file took more than 0.001 s to read."


def test_a_child_that_cannot_start_is_e189(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "executable", "/nonexistent/python")
    with pytest.raises(UnreadableData) as caught:
        read_parquet_bounded(b"PAR1")
    assert caught.value.message == FAILED


@pytest.mark.parametrize(
    "answer",
    [
        b"",
        b"nonsense\n",
        b'{"records": -1, "columns": [], "preview": []}\n',
        b'{"records": 1,'
        b' "columns": [{"name": "x", "type": "number", "numbers": 2}], "preview": []}\n'
        + b"\0"
        * 8,
        # Trailing bytes after the last column (review r539d).
        b'{"records": 1,'
        b' "columns": [{"name": "x", "type": "number", "numbers": 1}], "preview": []}\n'
        + b"\0"
        * 9,
        # A column type the protocol does not have, and a column without its count.
        b'{"records": 1,'
        b' "columns": [{"name": "x", "type": "blob", "numbers": 0}], "preview": []}\n',
        b'{"records": 1, "columns": [{"name": "x", "type": "number"}], "preview": []}\n',
        # A line past its bound, however valid (review r539e).
        b'{"records": 0, "columns": [], "preview": []'
        + b" " * data_files.ANSWER_LINE_BYTES
        + b"}\n",
    ],
)
def test_an_answer_outside_the_protocol_is_e189(answer: bytes) -> None:
    with pytest.raises(UnreadableData) as caught:
        child_table(answer)
    assert caught.value.message == FAILED


def test_a_valid_answer_from_a_child_that_then_fails_is_e189(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Review r539d: a nonzero exit is a failure, whatever the child wrote before it.
    answer = tmp_path / "answer"
    answer.write_bytes(run_child(parquet(pa.table({"x": pa.array([1.0])}))))
    script = tmp_path / "child"
    script.write_text(f"#!/bin/sh\ncat > /dev/null\ncat '{answer}'\nexit 3\n")
    script.chmod(0o755)
    monkeypatch.setattr(sys, "executable", str(script))
    with pytest.raises(UnreadableData) as caught:
        read_parquet_bounded(b"PAR1")
    assert caught.value.message == FAILED
    # The same answer with exit 0 is read: the test above fails for the exit alone.
    script.write_text(f"#!/bin/sh\ncat > /dev/null\ncat '{answer}'\n")
    assert read_parquet_bounded(b"PAR1").records == 1


def run_child(raw: bytes, *argv: str) -> bytes:
    """``data_child.main`` in this process, its limits recorded, not applied."""
    limits: list[tuple[int, int]] = []
    sink = io.BytesIO()
    options = ["--memory", "123", "--cpu", "45", *argv]
    request = data_files.reader_request(raw, "parquet", None, 2**29)

    def record(memory: int, cpu: int) -> None:
        limits.append((memory, cpu))

    assert data_child.main(options, io.BytesIO(request), sink, record) == 0
    assert limits == [(123, 45)]
    return sink.getvalue()


def test_the_child_writes_a_table_or_a_refusal_the_service_reads_back() -> None:
    table = pa.table({"x": pa.array([1.5, None, 3.0]), "day": pa.array(["Mon", "Tue", None])})
    read = child_table(run_child(parquet(table)))
    assert read == data_files.read_parquet_here(parquet(table))
    assert [list(column.values) for column in read.columns] == [[1.5, 3.0], []]
    with pytest.raises(UnreadableData) as caught:
        child_table(run_child(b"not parquet"))
    assert caught.value.message == "The file cannot be read as Parquet."


@pytest.mark.parametrize("error", [MemoryError, pa.ArrowMemoryError])
def test_the_child_answers_running_out_of_memory_as_e189(
    monkeypatch: pytest.MonkeyPatch, error: type[BaseException]
) -> None:
    def exhausted(*_arguments: object) -> None:
        raise error

    monkeypatch.setattr(data_child, "read_here", exhausted)
    with pytest.raises(UnreadableData) as caught:
        child_table(run_child(b"PAR1"))
    assert "more memory" in caught.value.message


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.lists(st.tuples(st.integers(0, 10_000), st.integers(0, 255)), min_size=1, max_size=4))
def test_any_bytes_changed_in_a_valid_file_read_as_a_table_or_e189(
    changes: list[tuple[int, int]],
) -> None:
    # Each read is a fresh child process: an abort or a runaway decode ends only it.
    raw = bytearray(
        parquet(
            pa.table(
                {
                    "s": pa.array(["a", "bb", None, "ccc"] * 4),
                    "n": pa.array([1.5, None, 3.0, 4.0] * 4),
                    "d": pa.array(["x", "y", "x", "x"] * 4).dictionary_encode(),
                }
            ),
            compression="none",
        )
    )
    for at, value in changes:
        raw[at % len(raw)] = value
    try:
        read_table(bytes(raw), "parquet")
    except UnreadableData as unreadable:
        assert unreadable.message and unreadable.hint


def out_of_memory(*_args: object, **_kwargs: object) -> object:
    raise pa.ArrowMemoryError("realloc failed")


class FailingColumn:
    """A decoded column whose values cannot be made: out of memory."""

    type = pa.float64()
    nbytes = 16
    to_pylist = staticmethod(out_of_memory)


class FailingBatch:
    columns = (FailingColumn(), FailingColumn())


def batch_out_of_memory(*_args: object, **_kwargs: object) -> object:
    yield FailingBatch()


def decoding_out_of_memory(*_args: object, **_kwargs: object) -> object:
    """Batches whose decoding runs out of memory at the first ``next``."""
    raise pa.ArrowMemoryError("realloc failed")
    yield  # a generator: it raises when its first batch is decoded


class FailingFooter:
    """A file whose footer sizes cannot be read: out of memory."""

    @property
    def metadata(self) -> object:
        raise pa.ArrowMemoryError("realloc failed")


@pytest.mark.parametrize(
    "where", ["opening", "footer", "making cells", "decoding a batch", "starting batches"]
)
def test_running_out_of_memory_while_decoding_is_never_another_refusal(
    monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    # Reviews r539d and r539e: pyarrow's ArrowMemoryError was read as "cannot be read as
    # Parquet" or "a date or time out of range"; each handler is reached here.
    raw = parquet(pa.table({"x": pa.array([1.0, 2.0]), "day": pa.array(["a", "b"])}))
    if where == "footer":
        with pytest.raises(MemoryError):
            data_files._DecodeBudget(FailingFooter(), 2**20)
        return
    if where == "opening":
        monkeypatch.setattr(pq, "ParquetFile", out_of_memory)
    else:
        replacement = {
            "making cells": batch_out_of_memory,
            "decoding a batch": decoding_out_of_memory,
            "starting batches": out_of_memory,
        }[where]
        monkeypatch.setattr(pq.ParquetFile, "iter_batches", replacement)
    with pytest.raises(MemoryError):
        data_files.read_parquet_here(raw)


def test_a_preview_cell_is_cut_in_the_child() -> None:
    long = "x" * 5000
    answer = run_child(parquet(pa.table({"note": pa.array([long, "short"])})))
    preview = child_table(answer).preview
    assert preview[0][0] == "x" * (data_files.PREVIEW_CHARACTERS - 1) + "…"
    assert preview[1][0] == "short"


def test_a_wide_file_s_preview_keeps_the_line_within_its_bound() -> None:
    # Review r539e: 10 records of 20,000 columns of 200-character text made a 121 MB line,
    # and an honest file was refused; the preview is now bounded as a whole.
    width = 20_000
    cell = "数" * 200
    table = pa.table({f"c{i}": pa.array([cell] * 10) for i in range(width)})
    read = read_parquet_bounded(parquet(table, compression="zstd"))
    assert (read.records, len(read.columns)) == (10, width)
    assert len(read.preview) == data_files.PREVIEW_CELLS // width
    assert 0 < json_bytes(read.preview) <= data_files.PREVIEW_TEXT_BYTES


def json_bytes(preview: Sequence[Sequence[data_files.Cell]]) -> int:
    """What the preview's text takes in the child's line, as JSON writes it."""
    return sum(
        len(json_text(cell, compact=True).encode()) - 2
        for row in preview
        for cell in row
        if isinstance(cell, str)
    )


def test_control_characters_keep_the_preview_within_its_bound() -> None:
    # Review r539f: a control character is six bytes in JSON (\uXXXX), not four; such a
    # preview took 11.44 MiB and a file whose names fit was refused as too wide.
    width = 10_000
    rows: list[list[data_files.Cell]] = [["\x01" * 300] * width] * 10
    preview = data_files.cut_preview(rows, data_files.PREVIEW_TEXT_BYTES)
    assert len(preview) == 10
    assert 0 < json_bytes(preview) <= data_files.PREVIEW_TEXT_BYTES


def test_a_narrow_preview_keeps_its_records_and_its_characters() -> None:
    rows: list[list[data_files.Cell]] = [["x" * 300, 1.5, None]] * 10
    preview = data_files.cut_preview(rows, data_files.PREVIEW_TEXT_BYTES)
    assert len(preview) == 10
    assert preview[0] == ["x" * (data_files.PREVIEW_CHARACTERS - 1) + "…", 1.5, None]
    assert data_files.cut_preview([["abc"]], 100) == [["abc"]]
    assert data_files.cut_preview([[1.5, None]], 0) == [[1.5, None]]
    # No room for a character a text cell, or none for the other values: no records.
    assert data_files.cut_preview([["abc"]], 5) == []
    assert data_files.cut_preview([[1.5]], -1) == []


def wide(count: int, cell: str) -> data_files.Table:
    """A table of ``count`` text columns whose 200-character names are control characters
    (six bytes each in JSON), and 10 records of ``cell``."""
    names = [f"{i:06d}" + "\x01" * (data_files.MAX_COLUMN_NAME - 6) for i in range(count)]
    columns = tuple(data_files.ColumnValues(name, "text", numpy.empty(0)) for name in names)
    return data_files.Table("parquet", None, columns, 10, ((cell,) * count,) * 10)


@pytest.mark.parametrize("cell", ["\x01" * 300, "x" * 300])
def test_names_that_fit_are_never_refused_whatever_the_cells_hold(cell: str) -> None:
    # Review r539g: names of 11.57 MiB left the fixed 8 MiB preview budget no room, and the
    # file was refused as too wide for control-character cells, not for ASCII ones; the
    # preview now has what the names leave.
    table = wide(10_000, cell)
    line = data_child._answer_line(table)
    assert line is not None and len(line) <= data_files.ANSWER_LINE_BYTES
    read = child_table(line)
    assert len(read.columns) == 10_000
    assert read.preview and all(str(cell).endswith("…") for cell in read.preview[0])


@settings(max_examples=200, deadline=None)
@given(
    st.lists(st.text(max_size=12), min_size=1, max_size=12, unique=True),
    st.lists(
        st.one_of(st.text(max_size=40), st.floats(allow_nan=False, allow_infinity=False)),
        min_size=1,
        max_size=40,
    ),
    st.integers(100, 1500),
)
def test_the_answer_line_is_refused_only_for_its_names_and_kept_within_its_bound(
    names: list[str], cells: list[data_files.Cell], bound: int
) -> None:
    # Reviews r539e to r539g, rule 8: whatever the names and cells (control characters
    # included), the line passes its bound only when the names alone do, the one refusal.
    width = len(names)
    rows = tuple(
        tuple(cells[(row * width + column) % len(cells)] for column in range(width))
        for row in range(10)
    )
    columns = tuple(data_files.ColumnValues(name, "text", numpy.empty(0)) for name in names)
    table = data_files.Table("parquet", None, columns, 10, rows)
    head = {
        "records": 10,
        "columns": [{"name": name, "type": "text", "numbers": 0} for name in names],
        "preview": [],
        "sheet": None,
        "sheets": [],
    }
    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(data_child, "ANSWER_LINE_BYTES", bound)
        patched.setattr(data_child, "PREVIEW_TEXT_BYTES", bound // 2)
        line = data_child._answer_line(table)
        names_alone = len(data_child._line(head))
    if names_alone > bound:
        assert line is None
    else:
        assert line is not None and len(line) <= bound


def test_names_that_alone_pass_the_line_are_the_one_refusal_as_too_wide(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # At the boundary: the most columns whose names fit, and one more.
    fits, over = 1, 20_000  # names that fit, and names that do not
    assert data_child._answer_line(wide(over, "")) is None
    while over - fits > 1:  # bound: the gap halves each turn
        middle = (fits + over) // 2
        if data_child._answer_line(wide(middle, "")) is None:
            over = middle
        else:
            fits = middle
    assert data_child._answer_line(wide(fits, "\x01" * 300)) is not None
    monkeypatch.setattr(data_child, "read_here", lambda *_args: wide(fits + 1, ""))
    with pytest.raises(UnreadableData) as caught:
        child_table(run_child(b"PAR1"))
    assert caught.value.message == data_child.TOO_WIDE.message


def test_an_honest_file_loads_however_many_threads_the_machine_offers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Review r539d: with Arrow's default allocator and an address-space limit, 8 threads
    # refused honest files; the child now pins its threads and uses the system allocator.
    monkeypatch.setenv("OMP_NUM_THREADS", "16")
    table = pa.table({f"f{i}": pa.array([float(n) for n in range(200_000)]) for i in range(5)})
    assert read_parquet_bounded(parquet(table)).records == 200_000
