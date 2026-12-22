"""Reading a run's table within limits (#563; spec 3 ``GET .../tables/{name}``; spec 1 "Run
folder and results"). The route's own tests are in ``test_runs.py``."""

import csv
import io
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from ithax.engines import stepped
from ithax.engines.process import runner
from ithax.service import run_table
from ithax.service.run_table import UnreadableTable, read_run_table

NAME = "replications"


def replications(rows: int, **changed: Any) -> pa.Table:
    """A ``replications`` table of ``rows`` equal rows, ``changed`` columns in place."""
    columns: dict[str, Any] = {
        "scenario": pa.array(["default"] * rows, pa.string()),
        "replication": pa.array([0] * rows, pa.int64()),
        "metric": pa.array(["till.wait.mean"] * rows, pa.string()),
        "value": pa.array([1.5] * rows, pa.float64()),
        "unit": pa.array(["s"] * rows, pa.string()),
    }
    return pa.table({**columns, **changed})


def written(folder: Path, table: pa.Table, **options: Any) -> Path:
    path = folder / "table.parquet"
    pq.write_table(table, path, **options)
    return path


def refusal(path: Path, name: str = NAME, form: str = "json") -> str:
    with pytest.raises(UnreadableTable) as caught:
        read_run_table(path, name, form)
    return str(caught.value)


@pytest.fixture
def undecoded(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fails the test when a row is decoded."""

    def decoded(*_: object, **__: object) -> None:
        raise AssertionError("the table was decoded")

    monkeypatch.setattr(pq.ParquetFile, "iter_batches", decoded)


def test_the_layout_is_the_one_every_engine_writes() -> None:
    for engine in (runner, stepped):
        assert tuple(engine.REPLICATIONS_SCHEMA.names) == tuple(run_table.LAYOUT["replications"])
        assert tuple(engine.TIMESERIES_SCHEMA.names) == tuple(run_table.LAYOUT["timeseries"])


def test_a_table_past_the_row_limit_is_refused_from_its_footer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, undecoded: None
) -> None:
    monkeypatch.setattr(run_table, "MAX_TABLE_ROWS", 3)
    message = refusal(written(tmp_path, replications(4)))
    assert "4 rows" in message and "3" in message


def test_a_table_at_the_row_limit_is_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run_table, "MAX_TABLE_ROWS", 4)
    assert len(json.loads(read_run_table(written(tmp_path, replications(4)), NAME, "json"))) == 4


def test_a_table_past_the_stated_size_is_refused_from_its_footer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, undecoded: None
) -> None:
    monkeypatch.setattr(run_table, "MAX_TABLE_BYTES", 100)
    assert "uncompressed" in refusal(written(tmp_path, replications(4)))


@pytest.mark.parametrize("form", ["json", "csv"])
@pytest.mark.parametrize("character", ["x", "\x01", '"'])
def test_a_text_repeated_in_every_row_counts_once_a_row_as_it_is_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, form: str, character: str
) -> None:
    """A dictionary holds the text once, so the footer states a few kilobytes; a control
    character is six bytes of JSON."""
    monkeypatch.setattr(run_table, "MAX_TABLE_BYTES", 1_000_000)
    texts = pa.array([character * 1000] * 2000)
    path = written(tmp_path, replications(2000, metric=texts), compression="zstd")
    footer = pq.read_metadata(path).row_group(0)
    assert sum(footer.column(i).total_uncompressed_size for i in range(5)) < 20_000
    assert "decode" in refusal(path, form=form)


@pytest.mark.parametrize(
    "table",
    [
        replications(1).rename_columns(["scenario", "replication", "metric", "worth", "unit"]),
        replications(1).drop_columns(["unit"]),
        replications(1).append_column("note", pa.array(["n"])),
        replications(1, value=pa.array(["1.5"])),
        replications(1, metric=pa.array([1])),
        replications(1, replication=pa.array([0.0])),
        replications(1, value=pa.array([[1.5]])),
        replications(1, metric=pa.array([b"\xff"])),
    ],
    ids=["name", "missing", "extra", "text", "number", "float", "list", "bytes"],
)
def test_another_layout_is_refused_from_its_footer(
    tmp_path: Path, undecoded: None, table: pa.Table
) -> None:
    assert "layout" in refusal(written(tmp_path, table))


def test_a_file_that_is_not_parquet_or_not_there_cannot_be_read(tmp_path: Path) -> None:
    path = tmp_path / "table.parquet"
    assert "cannot be read" in refusal(path)
    path.write_text("x")
    assert "cannot be read" in refusal(path)


def test_text_that_is_not_utf_8_cannot_be_read(tmp_path: Path) -> None:
    raw = pa.array([b"\xff\xfe"]).view(pa.string())
    assert "cannot be read" in refusal(written(tmp_path, replications(1, metric=raw)))


def test_any_exception_pyarrow_raises_is_a_table_that_cannot_be_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Byte-flipped files belong to the decode worker's tests (#561, #567): some make pyarrow
    abort the process that reads them."""

    def broken(*_: object, **__: object) -> None:
        raise RuntimeError("a kind of its own")

    path = written(tmp_path, replications(1))
    monkeypatch.setattr(pq, "ParquetFile", broken)
    assert refusal(path) == "The table's file cannot be read."


def test_rows_across_batches_and_row_groups_keep_their_values_and_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run_table, "_BATCH_ROWS", 3)
    values = [0.1, math.nan, math.inf, None, 5e-324, 1e308, -0.0, 2.0]
    metrics = ["a", 'b",\n', None, "é日", "a", "", "\x01", "a"]
    table = replications(8, value=pa.array(values), metric=pa.array(metrics))
    path = written(tmp_path, table, row_group_size=5)
    shown = [v if v is not None and math.isfinite(v) else None for v in values]
    rows = json.loads(read_run_table(path, NAME, "json"))
    assert [row["value"] for row in rows] == shown
    assert [row["metric"] for row in rows] == metrics
    assert list(rows[0]) == ["scenario", "replication", "metric", "value", "unit"]
    text = read_run_table(path, NAME, "csv").decode("utf-8")
    lines = list(csv.reader(io.StringIO(text, newline="")))
    assert lines[0] == list(rows[0])
    assert [line[3] for line in lines[1:]] == ["" if v is None else repr(v) for v in shown]
    assert [line[2] for line in lines[1:]] == [m or "" for m in metrics]


def test_a_table_of_no_rows_is_an_empty_list_or_a_header(tmp_path: Path) -> None:
    path = written(tmp_path, replications(0))
    assert read_run_table(path, NAME, "json") == b"[]"
    assert read_run_table(path, NAME, "csv") == b"scenario,replication,metric,value,unit\r\n"


#: Reads argv[1] as a table and prints the outcome and the process's peak memory in MiB.
_MEASURED = """
import resource, sys
from pathlib import Path
from ithax.service.run_table import UnreadableTable, read_run_table
before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
try:
    print("read", len(read_run_table(Path(sys.argv[1]), "replications", "json")))
except UnreadableTable as refused:
    print("refused", refused)
print((resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before) // 1024)
"""


def measured(path: Path) -> tuple[str, int]:
    """What a process of its own made of the table at ``path``, and the MiB its peak grew."""
    child = subprocess.run(
        [sys.executable, "-c", _MEASURED, str(path)],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    outcome, grown = child.stdout.splitlines()
    return outcome, int(grown)


@pytest.mark.skipif(sys.platform == "win32", reason="the resource module is POSIX only")
def test_the_review_s_table_is_refused_without_growing_the_process(tmp_path: Path) -> None:
    """8,000,000 repeated rows in a zstd file, which took 4.2 GB (#563)."""
    rows = 8_000_000
    zeros = pa.array(numpy.zeros(rows, numpy.int32))
    texts = pa.DictionaryArray.from_arrays(zeros, ["the same text value"])
    numbers = pa.array(numpy.zeros(rows))
    table = pa.table(
        {
            "scenario": texts,
            "replication": zeros.cast(pa.int64()),
            "metric": texts,
            "value": numbers,
            "unit": texts,
        }
    )
    path = written(tmp_path, table, compression="zstd")
    assert path.stat().st_size < 1_000_000
    outcome, grown = measured(path)
    assert outcome.startswith("refused") and "8000000 rows" in outcome
    assert grown < 100


@pytest.mark.skipif(sys.platform == "win32", reason="the resource module is POSIX only")
def test_a_long_text_in_every_row_is_written_within_a_few_times_the_limit(tmp_path: Path) -> None:
    """A file of under 2 KB whose 250 rows name one text of 1 MB, four bytes a character in
    memory for its one emoji: as one JSON text a batch it took 2 GB (#563)."""
    texts = pa.array(["x" * 1_000_000 + "\N{GRINNING FACE}"] * 250)
    path = written(tmp_path, replications(250, metric=texts), compression="zstd")
    assert path.stat().st_size < 5_000
    outcome, grown = measured(path)
    assert outcome.startswith("read")
    assert grown < 4 * run_table.MAX_TABLE_BYTES // 2**20
