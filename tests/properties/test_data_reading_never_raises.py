"""Property: no bytes and no column index make the data readers raise (P6; #99, #260).

A CSV read with any listed encoding and delimiter, or with none chosen, and any bytes read as
Parquet (#117), is a table or E189 (``UnreadableData``); a column index entry with any values
is read or the index is taken as empty; and a read entry whose ``encoding`` or ``delimiter``
is any text is a table or E189, never another exception.
"""

import json
import tempfile
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from ithax.model.data import (
    INDEX_FILE,
    ColumnProblem,
    DataColumn,
    DataFile,
    read_column,
    read_data_index,
)
from ithax.model.data_files import DELIMITERS, ENCODINGS, UnreadableData, read_table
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


@given(st.binary(max_size=300))
def test_any_parquet_bytes_read_as_a_table_or_e189(raw: bytes) -> None:
    # Bytes that end in Parquet's magic reach the footer reader, not only its first check.
    for candidate in (raw, b"PAR1" + raw + b"PAR1"):
        try:
            read_table(candidate, "parquet")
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
