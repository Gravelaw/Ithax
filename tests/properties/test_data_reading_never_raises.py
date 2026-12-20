"""Property: no bytes and no column index make the data readers raise (P6; #99, #260).

A CSV read with any listed encoding and delimiter, or with none chosen, and any bytes read as
Parquet (#117), is a table or E189 (``UnreadableData``); a column index entry with any values
is read or the index is taken as empty; and a read entry whose ``encoding`` or ``delimiter``
is any text is a table or E189, never another exception.
"""

import io
import json
import tempfile
from decimal import Decimal
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.model.data import (
    INDEX_FILE,
    ColumnProblem,
    DataColumn,
    DataFile,
    read_column,
    read_data_index,
)
from ithax.model.data_files import (
    DELIMITERS,
    ENCODINGS,
    UnreadableData,
    read_parquet_here,
    read_table,
)
from properties.profiles import examples
from properties.strategies import HOSTILE_STRINGS, JSON_VALUES

DIGEST = "0" * 64
TEXTS = st.one_of(st.none(), HOSTILE_STRINGS, st.text(max_size=12))


@given(
    st.binary(max_size=300),
    st.one_of(st.none(), st.sampled_from(ENCODINGS)),
    st.one_of(st.none(), st.sampled_from(DELIMITERS)),
)
def test_any_csv_bytes_read_as_a_table_or_e189(
    raw: bytes, encoding: str | None, delimiter: str | None
) -> None:
    try:
        read_table(raw, "csv", encoding=encoding, delimiter=delimiter)
    except UnreadableData as unreadable:
        assert unreadable.message and unreadable.hint


# Each read starts the bounded child process (about half a second), so fewer examples and
# no per-example deadline; an abort in pyarrow ends only the child.
@settings(max_examples=examples(25, at_most=200), deadline=None)
@given(st.binary(max_size=300))
def test_any_parquet_bytes_read_as_a_table_or_e189(raw: bytes) -> None:
    # Bytes that end in Parquet's magic reach the footer reader, not only its first check.
    for candidate in (raw, b"PAR1" + raw + b"PAR1"):
        try:
            read_table(candidate, "parquet")
        except UnreadableData as unreadable:
            assert unreadable.message and unreadable.hint


def _column(kind: str, values: list[int | None]) -> pa.Array:
    """A valid Parquet column of ``kind`` built from whole numbers, out to its type's ends."""
    if kind == "date32":
        return pa.array(
            [None if v is None else v % 2**32 - 2**31 for v in values], pa.int32()
        ).cast(pa.date32())
    if kind in ("timestamp[ms]", "timestamp[us]", "time64[us]"):
        typed = {
            "timestamp[ms]": pa.timestamp("ms"),
            "timestamp[us]": pa.timestamp("us", tz="UTC"),
            "time64[us]": pa.time64("us"),
        }[kind]
        return pa.array(values, pa.int64()).cast(typed)
    if kind == "float64":
        specials = [0.0, -0.0, 1e308, -1e308, 5e-324, float("nan"), float("inf")]
        return pa.array(
            [None if v is None else specials[v % len(specials)] * (v % 3) for v in values],
            pa.float64(),
        )
    if kind == "decimal":
        return pa.array(
            [None if v is None else Decimal(v % 10**30) / Decimal(10**8) for v in values],
            pa.decimal128(38, 8),
        )
    if kind == "string":
        return pa.array([None if v is None else str(v) * (v % 4) for v in values])
    if kind == "bool":
        return pa.array([None if v is None else v % 2 == 0 for v in values])
    return pa.array(values, pa.int64())


KINDS = ["int64", "float64", "decimal", "string", "bool", "date32"]
KINDS += ["timestamp[ms]", "timestamp[us]", "time64[us]"]
WHOLE = st.one_of(st.none(), st.integers(-(2**63), 2**63 - 1), st.sampled_from([0, 1, -1]))


@given(
    st.lists(
        st.tuples(st.sampled_from(KINDS), st.lists(WHOLE, min_size=1, max_size=4)),
        min_size=1,
        max_size=3,
    )
)
def test_any_valid_parquet_of_extreme_values_reads_as_a_table_or_e189(
    columns: list[tuple[str, list[int | None]]],
) -> None:
    # Valid files whose values reach their types' ends: a value Python cannot hold is E189
    # at its column, never another exception (review of PR #539).
    length = min(len(values) for _, values in columns)
    table = pa.table(
        {
            f"c{index}": _column(kind, values[:length])
            for index, (kind, values) in enumerate(columns)
        }
    )
    out = io.BytesIO()
    pq.write_table(table, out)
    # A valid file: read in this process, where the conversion is (the child runs the same).
    try:
        read_parquet_here(out.getvalue())
    except UnreadableData as unreadable:
        assert unreadable.message and unreadable.hint


@given(st.binary(max_size=200), TEXTS, TEXTS, st.sampled_from(["x", "y", "", "x,y"]))
def test_any_recorded_options_read_as_numbers_or_a_problem(
    raw: bytes, encoding: str | None, delimiter: str | None, name: str
) -> None:
    entry = DataFile("a.csv", (DataColumn("x"),), DIGEST, encoding=encoding, delimiter=delimiter)
    found = read_column(entry, raw, name)
    assert not isinstance(found, ColumnProblem) or (found.message and found.hint)


@given(st.dictionaries(st.sampled_from(["encoding", "delimiter", "format", "sheet"]), JSON_VALUES))
def test_any_entry_options_read_as_an_entry_or_an_empty_index(change: dict[str, object]) -> None:
    entry = {
        "name": "a.csv",
        "format": "csv",
        "sheet": None,
        "size": 4,
        "sha256": DIGEST,
        "imported": "",
        "rows": 1,
        "columns": [{"name": "x", "type": "number", "unit": None, "largest": 1.0}],
        **change,
    }
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)
        document = {"index_version": 1, "files": [entry]}
        (path / INDEX_FILE).write_text(json.dumps(document), encoding="utf-8")
        index = read_data_index(path)
    assert list(index.files) in ([], ["a.csv"])
