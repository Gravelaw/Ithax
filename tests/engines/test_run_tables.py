"""``ithax.engines.run_tables``: a run's table is read back and its file let go (#960), by the
thread that asked (#971)."""

import io
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from ithax.engines.run_tables import RunTables, read_run_table, table_parts

TABLE = pa.table({"replication": [0, 1], "value": [1.5, 2.5]})

_READ_AND_EXIT = """
import sys
from pathlib import Path
import pyarrow.parquet as pq
from ithax.engines.run_tables import read_run_table
path = Path(sys.argv[1])
read_run_table(path, pq.read_schema(path))
"""


def test_the_file_is_closed_once_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Arrow is given an open file, never the path: it held a path open after about one read
    in ten on a busy machine, which a test cannot count on seeing."""
    path = tmp_path / "replications.parquet"
    pq.write_table(TABLE, path)
    given: list[Any] = []
    opened = pq.ParquetFile

    def watched(source: Any, **options: Any) -> Any:
        given.append(source)
        return opened(source, **options)

    monkeypatch.setattr(pq, "ParquetFile", watched)
    assert read_run_table(path, TABLE.schema).equals(TABLE)
    [file] = given
    assert isinstance(file, io.BufferedReader) and file.closed
    path.unlink()  # refused on Windows while anything has it open


def test_a_process_that_reads_a_table_ends(tmp_path: Path) -> None:
    """Arrow's dataset reader let go of the file on a thread of its own; when the interpreter
    had ended by then, the process waited for that thread for good, about one time in four
    (#971). So 24 processes, 4 at a time."""
    path = tmp_path / "timeseries.parquet"
    pq.write_table(pa.table({f"column {n}": list(range(1000)) for n in range(6)}), path)
    for _ in range(6):
        readers = [
            subprocess.Popen([sys.executable, "-c", _READ_AND_EXIT, str(path)]) for _ in range(4)
        ]
        deadline = time.monotonic() + 60
        try:
            ended = [reader.wait(max(0.1, deadline - time.monotonic())) for reader in readers]
        finally:
            for reader in readers:
                reader.kill()
                reader.wait(10)
        assert ended == [0, 0, 0, 0]


def test_the_columns_are_those_of_the_schema(tmp_path: Path) -> None:
    """In its order and types: a column it does not name is left out, and one the file lacks
    is empty."""
    path = tmp_path / "replications.parquet"
    pq.write_table(pa.table({"other": ["a"], "value": [3], "replication": [0]}), path)
    schema = pa.schema(
        [("replication", pa.int64()), ("value", pa.float64()), ("unit", pa.string())]
    )
    read = read_run_table(path, schema)
    assert read.schema == schema
    assert read.to_pylist() == [{"replication": 0, "value": 3.0, "unit": None}]


def test_a_table_that_was_not_written_is_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        read_run_table(tmp_path / "replications.parquet", TABLE.schema)


def test_tables_in_files_are_read_when_asked_for_and_in_parts(tmp_path: Path) -> None:
    """#813: a large table is never held whole; a part is a row group of its file."""
    path = tmp_path / "timeseries.parquet"
    pq.write_table(TABLE, path, row_group_size=1)
    tables = RunTables(timeseries=(path, TABLE.schema))
    assert list(tables) == ["timeseries"] and len(tables) == 1
    assert tables["timeseries"].equals(TABLE)
    assert [part.to_pylist() for part in table_parts(tables, "timeseries")] == [
        [{"replication": 0, "value": 1.5}],
        [{"replication": 1, "value": 2.5}],
    ]
    assert list(table_parts({"timeseries": TABLE}, "timeseries")) == [TABLE]
    path.unlink()  # refused on Windows while anything has it open
    assert "timeseries" in tables  # said without reading it
    assert "replications" not in tables
    with pytest.raises(FileNotFoundError):
        RunTables(timeseries=(path, TABLE.schema))
