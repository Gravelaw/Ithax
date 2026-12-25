"""``ithax.engines.run_tables``: a run's table is read back and its file let go (#960)."""

import io
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from ithax.engines.run_tables import read_run_table

TABLE = pa.table({"replication": [0, 1], "value": [1.5, 2.5]})


def test_the_file_is_closed_once_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Arrow is given an open file, never the path: it held a path open after about one read
    in ten on a busy machine, which a test cannot count on seeing."""
    path = tmp_path / "replications.parquet"
    pq.write_table(TABLE, path)
    given: list[Any] = []
    read = pq.read_table

    def watched(source: Any, **options: Any) -> Any:
        given.append(source)
        return read(source, **options)

    monkeypatch.setattr(pq, "read_table", watched)
    assert read_run_table(path, TABLE.schema).equals(TABLE)
    [file] = given
    assert isinstance(file, io.BufferedReader) and file.closed
    path.unlink()  # refused on Windows while anything has it open


def test_a_table_that_was_not_written_is_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        read_run_table(tmp_path / "replications.parquet", TABLE.schema)
