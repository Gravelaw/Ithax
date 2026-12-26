"""A run's tables written as its replications finish (#813): ``ithax.engines.process.writer``."""

import errno
import io
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq
import pytest
from conftest import written

from ithax.engines.process import writer
from ithax.engines.process.replication import Outcome, Samples, Task
from ithax.engines.process.writer import RunWriter
from ithax.engines.run_tables import table_parts

ENGINE: dict[str, Any] = {
    "scenarios": [{"id": "one"}, {"id": "two"}],
    "experiment": {"replications": 2, "first_replication": 5},
}
TASKS: list[Task] = [(0, 5), (0, 6), (1, 5), (1, 6)]


def outcome(task: Task) -> Outcome:
    """Values that say which replication they are of."""
    base = 100.0 * task[0] + 10.0 * task[1]
    times = np.array([0.0, 60.0, 120.0])
    values = np.array([[base, base + 1, base + 2], [base + 3, base + 4, base + 5]])
    return Outcome(
        [("till.arrived", base, "1")], Samples(("till.stock", "model.wip"), times, values)
    )


def test_each_row_holds_its_own_replication_metric_time_and_value(tmp_path: Path) -> None:
    tables = written(tmp_path, ENGINE, {task: outcome(task) for task in TASKS})
    assert tables["replications"].to_pylist() == [
        {"scenario": s, "replication": r, "metric": "till.arrived", "value": v, "unit": "1"}
        for s, r, v in [("one", 5, 50.0), ("one", 6, 60.0), ("two", 5, 150.0), ("two", 6, 160.0)]
    ]
    rows = tables["timeseries"].to_pylist()
    assert len(rows) == 4 * 2 * 3
    assert [tuple(row.values()) for row in rows[6:12]] == [
        ("one", 6, "till.stock", 0.0, 60.0, "1"),
        ("one", 6, "till.stock", 60.0, 61.0, "1"),
        ("one", 6, "till.stock", 120.0, 62.0, "1"),
        ("one", 6, "model.wip", 0.0, 63.0, "1"),
        ("one", 6, "model.wip", 60.0, 64.0, "1"),
        ("one", 6, "model.wip", 120.0, 65.0, "1"),
    ]


def test_a_replication_is_written_once_those_before_it_are(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whatever order they finish in; and each part of the file holds whole replications."""
    monkeypatch.setattr(writer, "PART_ROWS", 10)  # two replications of six samples
    path = tmp_path / "timeseries.parquet"
    with RunWriter(ENGINE, tmp_path / "replications.parquet", path) as run:
        for task in [(1, 6), (0, 6), (1, 5)]:
            run.keep(task, outcome(task))
        assert len(run._waiting) == 3
        run.keep((0, 5), outcome((0, 5)))
        assert run._waiting == {}
        assert not path.exists()  # in place only at the end
        run.finish()
    in_order = written(tmp_path / "again", ENGINE, {task: outcome(task) for task in TASKS})
    assert pq.read_table(path).equals(in_order["timeseries"])
    parts = list(table_parts(in_order, "timeseries"))
    assert [part.num_rows for part in parts] == [12, 12]
    assert [set(part["scenario"].to_pylist()) for part in parts] == [{"one"}, {"two"}]


def test_what_is_kept_is_written_though_a_replication_before_it_is_missing(tmp_path: Path) -> None:
    tables = written(tmp_path, ENGINE, {task: outcome(task) for task in [(1, 5), (0, 6)]})
    assert tables["replications"]["value"].to_pylist() == [60.0, 150.0]


@pytest.mark.parametrize("fails", [False, True])
def test_a_run_that_does_not_finish_leaves_no_file(tmp_path: Path, fails: bool) -> None:
    """Nor the tables of a run before it in the same folder."""
    written(tmp_path, ENGINE, {(0, 5): outcome((0, 5))})
    paths = tmp_path / "replications.parquet", tmp_path / "timeseries.parquet"
    try:
        with RunWriter(ENGINE, *paths) as run:
            run.keep((0, 5), outcome((0, 5)))
            if fails:
                raise RuntimeError("the engine stopped")
    except RuntimeError:
        assert fails
    assert list(tmp_path.iterdir()) == []


def test_samples_are_equal_by_value() -> None:
    first, second = outcome((0, 5)).series, outcome((0, 5)).series
    assert first == second
    assert first != outcome((0, 6)).series
    assert first != "samples"


@pytest.mark.parametrize("fails_at", ["open", "close"])
def test_a_fault_of_the_second_table_leaves_neither(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fails_at: str
) -> None:
    """Second review of PR #1016: as it is opened, and as both are finished."""
    opened, made = Path.open, []

    def second_fails(path: Path, mode: str = "r", *others: Any, **named: Any) -> Any:
        if mode != "wb":
            return opened(path, mode, *others, **named)
        made.append(path)
        if len(made) == 1:
            return opened(path, mode)
        if fails_at == "open":
            raise OSError(errno.ENOSPC, "No space left on device")
        return io.BufferedWriter(FullDisk(path, mode), 100_000)

    monkeypatch.setattr(Path, "open", second_fails)
    with (
        pytest.raises(OSError, match="No space left"),
        RunWriter(ENGINE, tmp_path / "a.parquet", tmp_path / "b.parquet") as run,
    ):
        run.keep((0, 5), outcome((0, 5)))
        run.finish()
    assert len(made) == 2 and list(tmp_path.iterdir()) == []


class FullDisk(io.FileIO):
    """A file whose disk has no room for more than its first bytes."""

    def write(self, data: Any) -> int:
        if self.tell() + len(data) > 600:
            raise OSError(errno.ENOSPC, "No space left on device")
        return super().write(data)


@pytest.mark.parametrize("finishes", [False, True])
def test_a_full_disk_leaves_no_file_and_does_not_hide_why_the_run_stopped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, finishes: bool
) -> None:
    """Review of PR #1016: neither table, nor a temporary file, is left."""
    opened = Path.open

    def full(path: Path, mode: str = "r", *others: Any, **named: Any) -> Any:
        if mode != "wb":  # pytest reads its own files meanwhile
            return opened(path, mode, *others, **named)
        return io.BufferedWriter(FullDisk(path, mode), 100_000)

    monkeypatch.setattr(Path, "open", full)
    expected = "No space left" if finishes else "the model stopped"
    with (
        pytest.raises((OSError, RuntimeError), match=expected),
        RunWriter(
            ENGINE, tmp_path / "replications.parquet", tmp_path / "timeseries.parquet"
        ) as run,
    ):
        run.keep((0, 5), outcome((0, 5)))
        if finishes:
            run.finish()
        raise RuntimeError("the model stopped")
    assert list(tmp_path.iterdir()) == []
