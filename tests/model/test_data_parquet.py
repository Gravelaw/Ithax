"""Reading an imported Parquet file (#117, D6; docs/research/m21-data-import.md 5).

Integer, float and decimal columns are numbers, a null is empty and NaN or an infinity is
refused; strings are cells as in a CSV; booleans, dates, times and timestamps are text as an
Excel file's are; any other type refuses the file at its column. The record and cell limits
are checked from the footer before any data is decoded. Every problem is ``UnreadableData``.
"""

import io
import os
from collections.abc import Iterator
from datetime import UTC, date, datetime, time
from decimal import Decimal

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from ithax.model import data_files
from ithax.model.data_files import (
    UnreadableData,
    file_format,
    file_name_problem,
    read_table,
)
from properties.hostile_files import index_out_of_range


def parquet(table: pa.Table) -> bytes:
    out = io.BytesIO()
    pq.write_table(table, out)
    return out.getvalue()


def refused(raw: bytes, *, here: bool = False) -> UnreadableData:
    """The refusal of ``raw``, read as the service reads it (in a child process), or in this
    process (``here``) where a test changes the reader's limits or watches its steps."""
    with pytest.raises(UnreadableData) as caught:
        if here:
            data_files.read_parquet_here(raw)
        else:
            read_table(raw, "parquet")
    problem = caught.value
    assert problem.code == "E189"
    assert problem.message and problem.hint
    assert "Error" not in problem.message and "Traceback" not in problem.message
    return problem


def test_a_parquet_name_is_taken_and_its_format_is_parquet() -> None:
    assert file_name_problem("arrivals.parquet") is None
    assert file_name_problem("Arrivals.PARQUET") is None
    assert file_format("Arrivals.PARQUET") == "parquet"
    problem = file_name_problem("arrivals.feather")
    assert problem is not None and ".parquet" in problem


def test_numbers_text_and_empty_columns_are_read_by_type() -> None:
    table = read_table(
        parquet(
            pa.table(
                {
                    "minutes": pa.array([1.5, None, 3.0]),
                    "count": pa.array([1, 2, 3], pa.int64()),
                    "price": pa.array(
                        [Decimal("2.50"), Decimal("1.25"), None], pa.decimal128(5, 2)
                    ),
                    "day": pa.array(["Mon", "Tue", " "]),
                    "nothing": pa.array([None, None, None], pa.null()),
                }
            )
        ),
        "parquet",
    )
    assert (table.format, table.sheet, table.encoding, table.delimiter) == (
        "parquet",
        None,
        None,
        None,
    )
    assert table.sheets == ()
    kinds = {column.name: column.type for column in table.columns}
    assert kinds == {
        "minutes": "number",
        "count": "number",
        "price": "number",
        "day": "text",
        "nothing": "empty",
    }
    values = {column.name: list(column.values) for column in table.columns}
    assert values["minutes"] == [1.5, 3.0]
    assert values["price"] == [2.5, 1.25]
    assert table.records == 3
    assert table.preview[0] == (1.5, 1.0, 2.5, "Mon", None)
    # A string of only spaces is an empty cell, as in a CSV.
    assert table.preview[2] == (3.0, 3.0, None, None, None)


def test_strings_that_are_numbers_are_numbers_as_in_a_csv() -> None:
    table = read_table(parquet(pa.table({"gap": pa.array(["1.5", " 2 ", None])})), "parquet")
    assert table.columns[0].type == "number"
    assert list(table.columns[0].values) == [1.5, 2.0]


def test_booleans_dates_times_and_timestamps_are_text_as_in_excel() -> None:
    table = read_table(
        parquet(
            pa.table(
                {
                    "open": pa.array([True, False]),
                    "day": pa.array([date(2026, 12, 15), None], pa.date32()),
                    "at": pa.array([time(9, 30), None], pa.time64("us")),
                    "stamp": pa.array(
                        [datetime(2026, 12, 15, 9, 30, tzinfo=UTC), None],
                        pa.timestamp("us", tz="UTC"),
                    ),
                }
            )
        ),
        "parquet",
    )
    assert table.preview[0] == ("TRUE", "2026-12-15", "09:30:00", "2026-12-15T09:30:00+00:00")
    assert table.preview[1] == ("FALSE", None, None, None)


def test_a_dictionary_column_is_read_as_its_values() -> None:
    column = pa.array(["Mon", "Tue", "Mon"]).dictionary_encode()
    table = read_table(parquet(pa.table({"day": column})), "parquet")
    assert table.columns[0].type == "text"
    assert [row[0] for row in table.preview] == ["Mon", "Tue", "Mon"]


def test_a_record_of_nulls_is_skipped_as_an_empty_row_is() -> None:
    table = read_table(parquet(pa.table({"x": pa.array([1.0, None, 2.0])})), "parquet")
    assert table.records == 2


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_nan_and_infinities_are_refused_at_their_column(value: float) -> None:
    problem = refused(parquet(pa.table({"minutes": pa.array([1.0, value])})))
    # Records are counted from 1: a Parquet file has no header row (review of PR #539).
    assert "Column 'minutes'" in problem.message and "in record 2;" in problem.message


def test_a_decimal_nan_is_refused_too() -> None:
    # pyarrow cannot write a decimal NaN, so the cell rule is checked directly.
    with pytest.raises(UnreadableData):
        data_files._parquet_cell(Decimal("NaN"), "x", 2)


@pytest.mark.parametrize(
    "column",
    [
        pa.array([[1, 2], [3]]),
        pa.array([{"a": 1}, {"a": 2}]),
        pa.array([b"\x00", b"\x01"]),
        pa.array([[("k", 1)], [("k", 2)]], pa.map_(pa.string(), pa.int64())),
    ],
    ids=["list", "struct", "bytes", "map"],
)
@pytest.mark.parametrize("here", [False, True], ids=["child", "here"])
def test_a_column_of_another_type_refuses_the_file_at_the_column(
    column: pa.Array, here: bool
) -> None:
    problem = refused(parquet(pa.table({"ok": pa.array([1, 2]), "odd": column})), here=here)
    assert "Column 'odd'" in problem.message


def test_the_column_names_are_the_header_in_their_own_words() -> None:
    # A Parquet file has no first row: its problems name the columns (review of PR #539).
    number = refused(parquet(pa.table({"12": pa.array([1])})))
    assert number.message == "The name of column 1 is a number; a column's name must be text."
    twice = pa.Table.from_arrays([pa.array([1]), pa.array([2])], names=["x", "x"])
    assert refused(parquet(twice)).message == "Two columns are named 'x'."
    assert refused(parquet(pa.table({}))).message == "The file has no columns."
    unnamed = pa.Table.from_arrays([pa.array([1])], names=[" "])
    assert refused(parquet(unnamed)).message == "Column 1 has no name; every column must have one."
    for problem in (number, refused(parquet(twice))):
        assert "first row" not in problem.message + problem.hint


def test_what_the_file_decodes_to_is_limited_batch_by_batch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A small file of repeated text decodes to far more than its bytes (review of PR #539).
    raw = parquet(pa.table({"note": pa.array(["x" * 400] * 3000)}))
    assert len(raw) < 20_000
    assert data_files.read_parquet_here(raw).records == 3000
    monkeypatch.setattr(data_files, "MAX_UNPACKED_BYTES", 500_000)
    read: list[int] = []
    real = data_files._Builder.add

    def counted(self: data_files._Builder, row: list[object], line: int) -> None:
        read.append(line)
        real(self, row, line)  # type: ignore[arg-type]

    monkeypatch.setattr(data_files._Builder, "add", counted)
    assert refused(raw, here=True).message == "The file decodes to more than 512 MiB."
    # Stopped at the batch that passed the limit, not after decoding the whole file.
    assert len(read) < 3000


def test_the_limits_are_read_from_the_footer_before_the_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = parquet(pa.table({"x": pa.array([1.0, 2.0, 3.0]), "y": pa.array([1, 2, 3])}))

    def never(*_args: object) -> None:
        raise AssertionError("the data was decoded")

    monkeypatch.setattr(pq.ParquetFile, "read", never)
    monkeypatch.setattr(data_files, "MAX_RECORDS", 2)
    assert "more than 2 records" in refused(raw, here=True).message
    monkeypatch.setattr(data_files, "MAX_RECORDS", 10)
    monkeypatch.setattr(data_files, "MAX_CELLS", 5)
    assert "more than 5 cells" in refused(raw, here=True).message


@pytest.mark.parametrize("raw", [b"", b"PAR1", b"PAR1\x00\x00\x00\x00PAR1", b"not parquet at all"])
def test_bytes_that_are_not_parquet_are_e189(raw: bytes) -> None:
    said = refused(raw).message
    if raw.startswith(b"PAR1") and raw.endswith(b"PAR1"):  # marked as Parquet: may be damaged
        assert "it is damaged, or it needs more memory" in said
    else:
        assert said == "The file cannot be read as Parquet."


def test_a_record_that_names_a_value_its_dictionary_lacks_is_e189() -> None:
    """#567: Arrow's ``take`` raises as the cells are counted."""
    with pytest.raises(pa.ArrowInvalid, match="dictionary bounds"):
        pq.read_table(io.BytesIO(index_out_of_range()))
    said = refused(index_out_of_range(), here=True).message
    assert "it is damaged, or it needs more memory" in said


def test_a_file_whose_data_cannot_be_decoded_is_e189() -> None:
    raw = bytearray(parquet(pa.table({"x": pa.array([float(n) for n in range(200)])})))
    # Damage the data pages, past the magic, while the footer stays readable.
    for at in range(8, 60):
        raw[at] ^= 0xFF
    try:
        table = read_table(bytes(raw), "parquet")
    except UnreadableData as problem:
        assert problem.message and problem.hint
    else:
        assert table.format == "parquet"


def test_an_error_while_the_data_is_decoded_is_e189(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = parquet(pa.table({"x": pa.array([1.0, 2.0])}))

    def failing(*_args: object, **_kwargs: object) -> Iterator[pa.RecordBatch]:
        raise OSError("a damaged page")
        yield  # a generator, as pyarrow's is

    monkeypatch.setattr(pq.ParquetFile, "iter_batches", failing)
    assert "it is damaged, or it needs more memory" in refused(raw, here=True).message


def test_a_footer_whose_column_chunks_cannot_be_read_is_e189(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = parquet(pa.table({"x": pa.array([1.0, 2.0])}))
    real = pq.ParquetFile.metadata

    class Broken:
        """The file's metadata, but its row groups cannot be read."""

        def __init__(self, metadata: pq.FileMetaData) -> None:
            self.metadata = metadata

        def __getattr__(self, name: str) -> object:
            return getattr(self.metadata, name)

        def row_group(self, _index: int) -> None:
            raise OSError("a damaged column chunk")

    assert isinstance(real, property) and real.fget is not None
    getter = real.fget
    monkeypatch.setattr(pq.ParquetFile, "metadata", property(lambda self: Broken(getter(self))))
    assert "it is damaged, or it needs more memory" in refused(raw, here=True).message


def test_a_dictionary_of_numbers_counts_its_width_once_per_record() -> None:
    # pyarrow decodes only the text columns named in `read_dictionary` as dictionaries, but
    # the count holds for any dictionary: three records of an 8-byte value, and the indices.
    column = pa.array([5, 7, 5]).dictionary_encode()
    assert data_files._cell_bytes(column) == 3 * 8 + column.indices.nbytes


def test_a_workbook_s_sheet_or_a_csv_s_options_are_not_for_parquet() -> None:
    raw = parquet(pa.table({"x": pa.array([1.0])}))
    with pytest.raises(ValueError, match="worksheets"):
        read_table(raw, "parquet", sheet="Sheet1")


# --- what a file decodes to (two reviews of PR #539) ---------------------------------------


def repeated(value: str, records: int) -> pa.DictionaryArray:
    """One text value named by every record: small to write, large as cells."""
    indices = pa.array([0] * records, pa.int32())
    return pa.DictionaryArray.from_arrays(indices, pa.array([value]))


def never_made(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """The records made into cells; the tests below expect none."""
    made: list[int] = []
    real = data_files._Builder.add

    def counted(self: data_files._Builder, row: list[object], line: int) -> None:
        made.append(line)
        real(self, row, line)  # type: ignore[arg-type]

    monkeypatch.setattr(data_files._Builder, "add", counted)
    return made


def test_a_dictionary_counts_its_value_once_per_record(monkeypatch: pytest.MonkeyPatch) -> None:
    # 64 KiB named by 1,024 records: a file of a few KB whose cells take 64 MiB.
    raw = parquet(pa.table({"note": repeated("x" * 65536, 1024)}))
    assert len(raw) < 20_000
    monkeypatch.setattr(data_files, "MAX_UNPACKED_BYTES", 4 * 2**20)
    made = never_made(monkeypatch)
    assert refused(raw, here=True).message == "The file decodes to more than 512 MiB."
    assert made == []


def test_text_stored_with_a_dictionary_but_no_schema_is_held_as_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Without the stored Arrow schema the column reads as plain text, which would expand on
    # decoding; it is read as a dictionary, so it is counted before it expands.
    out = io.BytesIO()
    pq.write_table(pa.table({"note": repeated("y" * 65536, 1024)}), out, store_schema=False)
    raw = out.getvalue()
    assert pq.ParquetFile(io.BytesIO(raw)).schema_arrow.field("note").type == pa.string()
    monkeypatch.setattr(data_files, "MAX_UNPACKED_BYTES", 4 * 2**20)
    made = never_made(monkeypatch)
    counted: list[pa.DataType] = []
    real = data_files._cell_bytes

    def seen(column: pa.Array) -> int:
        counted.append(column.type)
        return real(column)

    monkeypatch.setattr(data_files, "_cell_bytes", seen)
    assert refused(raw, here=True).message == "The file decodes to more than 512 MiB."
    assert made == []
    # Decoded as a dictionary: the 64 KiB value is held once, not 1,024 times.
    assert counted and all(pa.types.is_dictionary(kind) for kind in counted)


def test_a_single_large_cell_is_refused_from_the_footer(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = parquet(pa.table({"blob": pa.array([os.urandom(1024).hex() * 1024])}))

    def never(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("the data was decoded")

    monkeypatch.setattr(data_files, "MAX_UNPACKED_BYTES", 2**20)
    monkeypatch.setattr(pq.ParquetFile, "iter_batches", never)
    assert refused(raw, here=True).message == "The file decodes to more than 512 MiB."


def test_the_columns_are_counted_together(monkeypatch: pytest.MonkeyPatch) -> None:
    one = parquet(pa.table({"a": repeated("z" * 4096, 600)}))
    two = parquet(pa.table({"a": repeated("z" * 4096, 600), "b": repeated("w" * 4096, 600)}))
    monkeypatch.setattr(data_files, "MAX_UNPACKED_BYTES", 3 * 2**20)
    assert data_files.read_parquet_here(one).records == 600
    assert refused(two, here=True).message == "The file decodes to more than 512 MiB."


@pytest.mark.parametrize(
    ("column", "kind"),
    [
        (pa.array([2**31 - 1], pa.int32()), pa.date32()),
        (pa.array([-(2**62)], pa.int64()), pa.timestamp("ms")),
    ],
    ids=["date32", "timestamp-ms"],
)
def test_a_value_python_cannot_hold_is_e189_at_its_column(
    column: pa.Array, kind: pa.DataType
) -> None:
    problem = refused(parquet(pa.table({"when": column.cast(kind)})))
    assert problem.message.startswith("Column 'when' holds a value that cannot be read")
