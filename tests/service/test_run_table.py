"""A run's table is read in a child process (#561; spec 3 "Service rules", Outside files are
decoded outside the service). Each read here is a real, fresh process; what it takes and
refuses is ``test_run_table_child.py``'s."""

import errno
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from ithax.model import bounded_child
from ithax.model.bounded_child import ChildFailed, ChildrenEnded, allow_children, end_children
from ithax.model.data_files import READER_SECONDS
from ithax.service import run_table
from ithax.service.run_table import (
    NO_ROOM,
    NO_ROOM_STATUS,
    NO_TABLE,
    NOT_STARTED,
    TABLE_LIMITS,
    WHOLE,
    Part,
    UnreadableTable,
    read_run_table,
    write_run_csv,
)
from ithax.service.run_table_child import table_text
from platforms import posix_only
from properties.hostile_files import aborting_run_table
from service.test_run_table_child import NAME, replications, written

#: The child's own ``main`` runs only in the child (tests/child_coverage.py).
pytestmark = pytest.mark.measures_children


def test_a_table_that_aborts_pyarrow_is_refused_and_this_process_goes_on(tmp_path: Path) -> None:
    path = tmp_path / "table.parquet"
    path.write_bytes(aborting_run_table())
    script = (
        "import sys; from pathlib import Path; "
        "from ithax.service.run_table_child import table_text; "
        "table_text(Path(sys.argv[1]), 'replications', 'json')"
    )
    alone = subprocess.run(
        [sys.executable, "-I", "-c", script, str(path)],
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert not 0 <= alone.returncode < 2**31, "the file no longer aborts pyarrow; find another"
    with pytest.raises(UnreadableTable, match="cannot be read"):
        read_run_table(path, NAME)


@pytest.mark.parametrize("form", ["json", "csv"])
def test_a_table_is_the_same_text_from_the_child_as_read_here(tmp_path: Path, form: str) -> None:
    metric = pa.array(["a", 'b",\n', None, "é日", "\x01"])
    path = written(tmp_path, replications(5, metric=metric))
    part = Part(replication=0, offset=1, limit=3)
    for asked in (WHOLE, part):
        assert read(path, form, asked) == table_text(path, NAME, form, asked)


def read(path: Path, form: str, part: Part = WHOLE) -> bytes:
    if form == "json":
        return read_run_table(path, NAME, part)
    with write_run_csv(path, NAME, part) as written_csv:
        return written_csv.read()


def test_a_csv_that_is_refused_leaves_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#606: the child had written rows before the one it refuses; the refusal is what is read."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    texts = pa.array(["till"] * 5000 + ["x" * 5000])
    path = written(tmp_path, replications(5001, metric=texts))
    with pytest.raises(UnreadableTable, match="more than 4,096 bytes"):
        write_run_csv(path, NAME)
    assert [left.name for left in tmp_path.iterdir()] == ["table.parquet"]


@pytest.mark.parametrize(
    ("number", "words"),
    [(errno.ENOSPC, NO_ROOM), (errno.EMFILE, "temporary file for the table's CSV: Why.")],
)
def test_no_file_for_the_csv_is_said_with_its_cause(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, number: int, words: str
) -> None:
    def fails() -> None:
        raise OSError(number, "Why")

    monkeypatch.setattr(tempfile, "TemporaryFile", fails)
    with pytest.raises(UnreadableTable) as caught:
        write_run_csv(written(tmp_path, replications(1)), NAME)
    assert words in str(caught.value)


def test_no_folder_for_the_csv_names_both_causes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Second review of PR #1041: when each folder is full, Python says ``ENOENT``."""
    table = written(tmp_path, replications(1))
    monkeypatch.setattr(tempfile, "tempdir", None)
    monkeypatch.setattr(tempfile, "_candidate_tempdir_list", lambda: [str(tmp_path / "none")])
    with pytest.raises(UnreadableTable, match="has room, or Ithax may not write") as caught:
        write_run_csv(table, NAME)
    assert "No usable" not in str(caught.value)


def test_a_child_that_could_not_write_a_word_says_the_disk_is_full(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of PR #1041: the table is not called damaged."""

    def child(*_: Any) -> bytes:
        raise ChildFailed("exit", "status 3", NO_ROOM_STATUS)

    monkeypatch.setattr(run_table, "run_child", child)
    with pytest.raises(UnreadableTable) as caught:
        write_run_csv(written(tmp_path, replications(1)), NAME)
    assert str(caught.value) == NO_ROOM


@pytest.mark.parametrize("answer", [b"", b"scenario,replication\n", b'{"refused": 1}\n'])
def test_a_csv_without_its_head_is_a_table_that_cannot_be_read(
    monkeypatch: pytest.MonkeyPatch, answer: bytes
) -> None:
    def child(*arguments: Any) -> bytes:
        arguments[-1].write(answer)
        return b""

    monkeypatch.setattr(run_table, "run_child", child)
    with pytest.raises(UnreadableTable, match="cannot be read"):
        write_run_csv(Path("table.parquet"), NAME)


@posix_only("a path on Windows is always Unicode")
def test_a_path_that_looks_like_an_option_or_is_not_unicode_is_read_or_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    folder = Path("--memory=1")
    folder.mkdir()
    assert read_run_table(written(folder, replications(1)), NAME)
    odd = tmp_path / os.fsdecode(b"\xff")
    odd.mkdir()
    path = odd / "table.parquet"
    path.write_bytes(written(tmp_path, replications(1)).read_bytes())
    with pytest.raises(UnreadableTable):
        read_run_table(path, NAME)


def test_a_refusal_says_what_the_child_said(tmp_path: Path) -> None:
    path = written(tmp_path, replications(1, metric=pa.array(["x" * 5000])))
    with pytest.raises(UnreadableTable, match="more than 4,096 bytes"):
        read_run_table(path, NAME)
    with pytest.raises(UnreadableTable) as caught:
        read_run_table(tmp_path / "absent.parquet", NAME)
    assert str(caught.value) == NO_TABLE


def test_the_reading_process_never_imports_pyarrow(tmp_path: Path) -> None:
    path = written(tmp_path, replications(1))
    script = (
        "import sys; from pathlib import Path; from ithax.service.run_table import write_run_csv; "
        "assert write_run_csv(Path(sys.argv[1]), 'replications').read(); "
        "assert 'pyarrow' not in sys.modules"
    )
    done = subprocess.run(
        [sys.executable, "-I", "-c", script, str(path)],
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr.decode()


@pytest.mark.parametrize(
    "ended",
    [
        "memory",
        "time",
        "answer",
        pytest.param(
            "signal", marks=posix_only("a script with a #! line does not start on Windows")
        ),
        "start",
    ],
)
def test_each_way_the_child_can_end_is_one_refusal_and_the_next_read_works(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ended: str
) -> None:
    path = written(tmp_path, replications(100))
    limits = {
        "memory": replace(TABLE_LIMITS, memory_bytes=16 * 2**20),
        "time": replace(TABLE_LIMITS, wall_seconds=0.001),
        "answer": replace(TABLE_LIMITS, answer_bytes=10),
    }.get(ended, TABLE_LIMITS)
    with monkeypatch.context() as patched:
        if ended == "signal":
            script = tmp_path / "child"
            script.write_text("#!/bin/sh\nkill -ABRT $$\n")
            script.chmod(0o755)
            patched.setattr(sys, "executable", str(script))
        elif ended == "start":
            patched.setattr(sys, "executable", "/nonexistent/python")
        with pytest.raises(UnreadableTable) as caught:
            read_run_table(path, NAME, limits=limits)
    said = str(caught.value)
    if ended == "time":
        assert "more than 0.001 s" in said
    elif ended == "start":  # nothing was read, so nothing is said of the file
        assert said == NOT_STARTED and "damaged" not in said
    else:  # named, or as one of two causes
        assert "more memory" in said
    assert len(json.loads(read_run_table(path, NAME))) == 100


def test_the_first_read_in_line_outwaits_any_read_that_runs() -> None:
    """#655: a slow read ends, or is ended, before the next one gives up its turn."""
    longest = max(TABLE_LIMITS.wall_seconds, READER_SECONDS)
    # Past its wall limit: waits for the child, for each of its three threads and to let go.
    assert longest + 5 * bounded_child._DRAIN_S < bounded_child.TURN_WAIT_S


@posix_only("a script with a #! line does not start on Windows")
def test_a_read_the_service_s_stop_ends_is_not_a_damaged_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#638: the stop ends the child, or lets none start; neither says anything of the table."""
    path = written(tmp_path, replications(100))
    script, started = tmp_path / "child", tmp_path / "started"
    script.write_text(f"#!/bin/sh\ntouch '{started}'\nexec sleep 60\n")
    script.chmod(0o755)
    ends: list[Exception] = []

    def read() -> None:
        try:
            read_run_table(path, NAME)
        except Exception as end:
            ends.append(end)

    try:
        with monkeypatch.context() as patched:
            patched.setattr(sys, "executable", str(script))
            reader = threading.Thread(target=read)
            reader.start()
            deadline = time.monotonic() + 20
            while not started.exists():  # bound: deadline
                assert time.monotonic() < deadline, "the child did not start"
                time.sleep(0.02)  # sleep: between two looks at the folder
            assert end_children(10.0)
            reader.join(10)
        read()  # after the stop: no child starts
    finally:
        allow_children()
    assert [type(end) for end in ends] == [ChildrenEnded, ChildrenEnded]
    assert len(json.loads(read_run_table(path, NAME))) == 100


@pytest.mark.parametrize(
    "answer", [b"", b"x\n", b"[]\n", b"{}\n", b'{"bytes": 3}\nab', b'{"refused": 1}\n']
)
def test_an_answer_outside_the_protocol_is_a_table_that_cannot_be_read(
    monkeypatch: pytest.MonkeyPatch, answer: bytes
) -> None:
    monkeypatch.setattr(run_table, "run_child", lambda *_arguments: answer)
    with pytest.raises(UnreadableTable, match="cannot be read"):
        read_run_table(Path("table.parquet"), NAME)


def test_the_longest_row_fits_the_answer(tmp_path: Path) -> None:
    """The answer's bound is above any table within the limits: a row's numbers at their
    longest, and its column names, take at most ``_ROW_BYTES`` beside its texts."""
    table = pa.table(
        {
            "scenario": [""],
            "replication": [-(2**63)],
            "metric": [""],
            "time_s": [-2.2250738585072014e-308],
            "value": [-1.7976931348623157e-308],
            "unit": [""],
        }
    )
    path = tmp_path / "timeseries.parquet"
    pq.write_table(table, path)
    assert len(table_text(path, "timeseries", "json")) <= run_table._ROW_BYTES
