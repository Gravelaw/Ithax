"""Reading a run's table within limits (#563; spec 3 ``GET .../tables/{name}``; spec 1 "Run
folder and results"): what ``run_table_child`` does, called in this process so that its limits
can be changed. ``test_run_table.py`` runs the child process itself; the route's own tests are
in ``test_runs.py``."""

import csv
import errno
import io
import json
import math
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any, BinaryIO, cast

import numpy
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from ithax.engines import stepped
from ithax.engines.process import writer
from ithax.service import run_table, run_table_child, run_table_part
from ithax.service.run_table import (
    CANNOT_READ,
    NO_ROOM,
    NO_ROOM_STATUS,
    NO_TABLE,
    WHOLE,
    UnreadableTable,
)
from ithax.service.run_table_child import _answer_csv, table_text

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


def limit(monkeypatch: pytest.MonkeyPatch, form: str, size: int) -> None:
    """Sets the most bytes a table may hold for ``form``."""
    name = "MAX_TABLE_BYTES" if form == "json" else "MAX_CSV_BYTES"
    monkeypatch.setattr(run_table_child, name, size)


def refusal(path: Path, name: str = NAME, form: str = "json") -> str:
    with pytest.raises(UnreadableTable) as caught:
        table_text(path, name, form)
    return str(caught.value)


@pytest.fixture
def undecoded(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fails the test when a row is decoded."""

    def decoded(*_: object, **__: object) -> None:
        raise AssertionError("the table was decoded")

    monkeypatch.setattr(pq.ParquetFile, "iter_batches", decoded)


def test_the_layout_is_the_one_every_engine_writes() -> None:
    for engine in (writer, stepped):
        assert tuple(engine.REPLICATIONS_SCHEMA.names) == tuple(run_table.LAYOUT["replications"])
        assert tuple(engine.TIMESERIES_SCHEMA.names) == tuple(run_table.LAYOUT["timeseries"])


def test_a_table_past_the_row_limit_is_refused_from_its_footer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, undecoded: None
) -> None:
    monkeypatch.setattr(run_table_child, "MAX_TABLE_ROWS", 3)
    message = refusal(written(tmp_path, replications(4)))
    assert "4 rows" in message and "3" in message


def test_a_table_at_the_row_limit_is_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run_table_child, "MAX_TABLE_ROWS", 4)
    assert len(json.loads(table_text(written(tmp_path, replications(4)), NAME, "json"))) == 4


def test_a_table_past_the_stated_size_is_refused_from_its_footer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, undecoded: None
) -> None:
    monkeypatch.setattr(run_table_child, "MAX_TABLE_BYTES", 100)
    assert "uncompressed" in refusal(written(tmp_path, replications(4)))


@pytest.mark.parametrize("form", ["json", "csv"])
@pytest.mark.parametrize("character", ["x", "\x01", '"'])
def test_a_text_repeated_in_every_row_counts_once_a_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, form: str, character: str
) -> None:
    """A dictionary holds the text once, so the footer states a few kilobytes."""
    limit(monkeypatch, form, 1_000_000)
    texts = pa.array([character * 1000] * 2000)
    path = written(tmp_path, replications(2000, metric=texts), compression="zstd")
    footer = pq.read_metadata(path).row_group(0)
    assert sum(footer.column(i).total_uncompressed_size for i in range(5)) < 20_000
    assert "decode" in refusal(path, form=form)


@pytest.mark.parametrize(("form", "character"), [("json", "\x01"), ("csv", '"')])
def test_a_text_counts_as_it_is_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, form: str, character: str
) -> None:
    """A control character is six bytes of JSON, a quote two of CSV."""
    limit(monkeypatch, form, 3_000_000)
    plain = written(tmp_path, replications(2000, metric=pa.array(["x" * 1000] * 2000)))
    assert table_text(plain, NAME, form)
    path = written(tmp_path, replications(2000, metric=pa.array([character * 1000] * 2000)))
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


def test_a_csv_has_any_number_of_rows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """#606: it is written to a file a batch at a time; only its bytes are limited."""
    monkeypatch.setattr(run_table_child, "MAX_TABLE_ROWS", 3)
    path = written(tmp_path, replications(4))
    assert len(table_text(path, NAME, "csv").splitlines()) == 5
    monkeypatch.setattr(run_table_child, "MAX_CSV_BYTES", 50)
    assert "uncompressed" in refusal(path, form="csv")


def test_a_csv_the_disk_has_no_room_for_leaves_the_refusal_alone(tmp_path: Path) -> None:
    class Full(io.FileIO):
        """Takes 4,000 bytes, a part of each write."""

        def write(self, data: Any) -> int:
            room = 4000 - self.tell()
            if room <= 0:
                raise OSError(errno.ENOSPC, "No space left on device")
            return super().write(bytes(data)[: min(room, 1500)])

    path = written(tmp_path, replications(1000))
    with Full(tmp_path / "answer", "w+") as sink:
        _answer_csv(path, NAME, WHOLE, cast(BinaryIO, sink))
    assert json.loads((tmp_path / "answer").read_bytes()) == {"refused": NO_ROOM}


def test_a_csv_the_disk_has_no_room_for_at_all_says_so_by_the_exit_status(tmp_path: Path) -> None:
    """Review of PR #1041: neither the head nor a refusal can then be written."""

    class Full(io.FileIO):
        def write(self, data: Any) -> int:
            raise OSError(errno.ENOSPC, "No space left on device")

    asked = {"path": str(written(tmp_path, replications(1))), "name": NAME, "form": "csv"}
    source = io.BytesIO(json.dumps({**asked, "part": asdict(WHOLE)}).encode())
    argv = ["--memory", "1", "--cpu", "1"]
    with Full(tmp_path / "answer", "w+") as sink:
        status = run_table_child.main(argv, source, cast(BinaryIO, sink), lambda *_: None)
    assert status == NO_ROOM_STATUS


def test_a_file_that_is_not_parquet_cannot_be_read(tmp_path: Path) -> None:
    path = tmp_path / "table.parquet"
    path.write_text("x")
    assert refusal(path) == CANNOT_READ


@pytest.mark.parametrize("name", ["table.parquet", "tables/table.parquet"])
def test_a_table_the_run_does_not_have_is_not_called_damaged(tmp_path: Path, name: str) -> None:
    """Review of PR #678: an optimization run has no tables, and nothing of it is damaged."""
    assert refusal(tmp_path / name) == NO_TABLE


@pytest.mark.parametrize(
    ("error", "words"),
    [
        (PermissionError(errno.EACCES, "Permission denied"), "not allowed to open"),
        (PermissionError(errno.EPERM, "Operation not permitted"), "not allowed to open"),
        (OSError(errno.EIO, "Input/output error"), "could not open the table's file: Input/"),
        (OSError(errno.ENOMEM, "Cannot allocate memory"), "could not open the table's file: C"),
        (MemoryError(), "needs more memory"),
    ],
)
def test_a_file_that_cannot_be_opened_is_refused_for_what_the_system_says(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception, words: str
) -> None:
    path, opened = written(tmp_path, replications(1)), Path.open

    def unopened(one: Path, *given: Any, **named: Any) -> Any:
        if one == path:
            raise error
        return opened(one, *given, **named)  # a file the test's own tools read meanwhile

    monkeypatch.setattr(Path, "open", unopened)
    message = refusal(path)
    assert words in message and "damaged" not in message


def test_an_error_the_system_gives_while_the_table_is_read_may_be_damage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """pyarrow raises ``OSError`` for a damaged file too: only the opening's is the system's."""

    def broken(*_: object, **__: object) -> None:
        raise FileNotFoundError(errno.ENOENT, "pyarrow's own")

    path = written(tmp_path, replications(1))
    monkeypatch.setattr(pq, "ParquetFile", broken)
    assert refusal(path) == CANNOT_READ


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
    assert refusal(path) == CANNOT_READ


def test_rows_across_batches_and_row_groups_keep_their_values_and_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run_table_part, "BATCH_ROWS", 3)
    values = [0.1, math.nan, math.inf, None, 5e-324, 1e308, -0.0, 2.0]
    metrics = ["a", 'b",\n', None, "é日", "a", "", "\x01", "a"]
    table = replications(8, value=pa.array(values), metric=pa.array(metrics))
    path = written(tmp_path, table, row_group_size=5)
    shown = [v if v is not None and math.isfinite(v) else None for v in values]
    rows = json.loads(table_text(path, NAME, "json"))
    assert [row["value"] for row in rows] == shown
    assert [row["metric"] for row in rows] == metrics
    assert list(rows[0]) == ["scenario", "replication", "metric", "value", "unit"]
    text = table_text(path, NAME, "csv").decode("utf-8")
    lines = list(csv.reader(io.StringIO(text, newline="")))
    assert lines[0] == list(rows[0])
    assert [line[3] for line in lines[1:]] == ["" if v is None else repr(v) for v in shown]
    assert [line[2] for line in lines[1:]] == [m or "" for m in metrics]


def test_a_table_of_no_rows_is_an_empty_list_or_a_header(tmp_path: Path) -> None:
    path = written(tmp_path, replications(0))
    assert table_text(path, NAME, "json") == b"[]"
    assert table_text(path, NAME, "csv") == b"scenario,replication,metric,value,unit\r\n"


#: Reads argv[1] as a table in the form argv[2]; prints the outcome and the MiB its peak grew.
#: ``VmHWM``, not ``ru_maxrss``: a child starts with its parent's ``ru_maxrss``, so under a
#: large pytest process nothing would seem to grow.
_MEASURED = """
import sys
from pathlib import Path
from ithax.service.run_table import CANNOT_READ, UnreadableTable
from ithax.service.run_table_child import table_text
def peak():
    lines = Path("/proc/self/status").read_text().splitlines()
    return next(int(line.split()[1]) for line in lines if line.startswith("VmHWM"))
before = peak()
try:
    print("read", len(table_text(Path(sys.argv[1]), "replications", sys.argv[2])))
except UnreadableTable as refused:
    print("refused", refused)
print((peak() - before) // 1024)
"""


def measured(path: Path, form: str = "json") -> tuple[str, int]:
    """What a process of its own made of the table at ``path``, and the MiB its peak grew."""
    child = subprocess.run(
        [sys.executable, "-c", _MEASURED, str(path), form],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    outcome, grown = child.stdout.splitlines()
    return outcome, int(grown)


@pytest.mark.skipif(sys.platform != "linux", reason="the peak is read from /proc")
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
    assert outcome.startswith("refused") and "8,000,000 rows" in outcome
    assert grown < 100


@pytest.mark.skipif(sys.platform != "linux", reason="the peak is read from /proc")
@pytest.mark.parametrize("form", ["json", "csv"])
@pytest.mark.parametrize("text", ["\x01" * 100_000_000 + "\U0001f600", "x" * 250_000_000])
def test_one_long_text_in_one_row_is_refused_before_it_is_made(
    tmp_path: Path, text: str, form: str
) -> None:
    """Review of PR #664: a file of a few kilobytes with a truthful footer took 4 GiB, its
    text's size counted by writing it. Arrow holds the decoded text: twice, while it reads."""
    table = replications(1, metric=pa.array([text]))
    path = written(tmp_path, table, compression="zstd", use_dictionary=False)
    assert path.stat().st_size < 10_000
    outcome, grown = measured(path, form)
    assert outcome.startswith("refused") and "4,096 bytes" in outcome
    assert grown < 4 * run_table.MAX_TABLE_BYTES // 2**20


def short_text_size(text: str) -> int:
    """``_json_size`` that fails when a long text was made to count it."""
    assert len(text) < 100, "a long text was made before it was refused"
    return len(text)


@pytest.mark.parametrize("kind", [pa.string(), pa.large_string()], ids=str)
def test_the_longest_text_is_4096_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: pa.DataType
) -> None:
    longest = "é" * 2048
    path = written(tmp_path, replications(1, metric=pa.array([longest], kind)))
    assert json.loads(table_text(path, NAME, "json"))[0]["metric"] == longest
    path = written(tmp_path, replications(1, metric=pa.array([longest + "a"], kind)))
    monkeypatch.setattr(run_table_child, "_json_size", short_text_size)
    assert "4,096 bytes" in refusal(path)


def test_texts_past_the_size_limit_are_refused_before_one_is_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run_table_child, "MAX_TABLE_BYTES", 100_000)
    monkeypatch.setattr(run_table_child, "_json_size", short_text_size)
    path = written(tmp_path, replications(1000, metric=pa.array(["m" * 1000] * 1000)))
    assert "decode" in refusal(path)


@pytest.mark.skipif(sys.platform != "linux", reason="the peak is read from /proc")
@pytest.mark.parametrize("form", ["json", "csv"])
def test_the_largest_table_read_grows_the_process_a_few_times_the_limit(
    tmp_path: Path, form: str
) -> None:
    """The longest text in as many rows as the limit takes, four bytes a character in memory
    for its one emoji."""
    texts = pa.array(["x" * 4000 + "\N{GRINNING FACE}"] * 65_000)
    path = written(tmp_path, replications(65_000, metric=texts), compression="zstd")
    assert path.stat().st_size < 100_000
    outcome, grown = measured(path, form)
    assert outcome.startswith("read")
    assert grown < 4 * run_table.MAX_TABLE_BYTES // 2**20
