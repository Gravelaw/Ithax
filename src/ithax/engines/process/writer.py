"""The ``replications`` and ``timeseries`` tables of a run, written as its replications finish
(spec 1 "Tables for the ``process`` domain"; #813).

A replication's samples are arrays from the worker that ran it to the file: one value takes 8
bytes on the way, where a row of Python objects took over 200, and a large run ended at its
memory limit while the rows were gathered. Rows are in scenario and replication order, so a
replication that finished early is held until those before it are written, and the table does
not depend on ``workers``. Each part of a file (a Parquet row group) holds whole replications,
so a reader may take the table a part at a time (``ithax.engines.run_tables.table_parts``).
"""

from __future__ import annotations

import contextlib
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import TracebackType
from typing import Any, BinaryIO, Self

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from ithax.engines.process.replication import SERIES_UNIT, Outcome, Task
from ithax.files import move, remove, temporary_path

__all__ = ["PART_ROWS", "REPLICATIONS_SCHEMA", "TIMESERIES_SCHEMA", "RunWriter"]

#: Spec 1 "Tables for the ``process`` domain".
REPLICATIONS_SCHEMA = pa.schema(
    [
        ("scenario", pa.string()),
        ("replication", pa.int64()),
        ("metric", pa.string()),
        ("value", pa.float64()),
        ("unit", pa.string()),
    ]
)

#: Spec 1 "Tables for the ``process`` domain".
TIMESERIES_SCHEMA = pa.schema(
    [
        ("scenario", pa.string()),
        ("replication", pa.int64()),
        ("metric", pa.string()),
        ("time_s", pa.float64()),
        ("value", pa.float64()),
        ("unit", pa.string()),
    ]
)

#: Short replications share a part of the file until it has this many rows.
PART_ROWS = 100_000


class _File:
    """One table's file, written a part at a time beside ``path`` and moved at the end."""

    def __init__(self, path: Path, schema: pa.Schema) -> None:
        self._schema = schema
        self._temporary = temporary_path(path)
        self._parts: list[pa.Table] = []
        self._rows = 0
        path.parent.mkdir(parents=True, exist_ok=True)
        remove(path)
        self._file: BinaryIO = self._temporary.open("wb")
        self._writer = pq.ParquetWriter(self._file, schema)

    def add(self, columns: Sequence[pa.Array]) -> None:
        """The rows of one replication, written with those waiting once they fill a part."""
        self._parts.append(pa.table(columns, schema=self._schema))
        self._rows += self._parts[-1].num_rows
        if self._rows >= PART_ROWS:
            self._write()

    def _write(self) -> None:
        if self._rows > 0:
            self._writer.write_table(pa.concat_tables(self._parts), row_group_size=self._rows)
        self._parts, self._rows = [], 0

    def close(self) -> None:
        """Writes what waits and the file's end."""
        self._write()
        self._writer.close()
        self._file.close()

    def place(self, path: Path) -> None:
        """Moves the closed file to ``path``."""
        path.parent.mkdir(parents=True, exist_ok=True)
        move(self._temporary, path)

    def discard(self) -> None:
        """Lets go of a file that was not put in place, and removes it. Closing it writes its end
        and what is still buffered, for which the disk may have no room: that says nothing about
        a file to be removed, and would hide why the run stopped (review of PR #1016)."""
        if not self._file.closed:
            with contextlib.suppress(OSError):
                self._writer.close()
            with contextlib.suppress(OSError):
                self._file.close()
        with contextlib.suppress(OSError):  # another program holds it (Windows)
            remove(self._temporary)


def _repeated(text: str, count: int) -> pa.Array:
    return pa.repeat(pa.scalar(text, pa.string()), count)


class RunWriter:
    """Both tables of the run of ``engine_input``, into the files ``replications`` and
    ``timeseries``. Leaving the ``with`` block without ``finish`` leaves neither."""

    def __init__(
        self, engine_input: Mapping[str, Any], replications: Path, timeseries: Path
    ) -> None:
        experiment = engine_input["experiment"]
        self._scenarios = [scenario["id"] for scenario in engine_input["scenarios"]]
        self._first = int(experiment["first_replication"])
        self._count = int(experiment["replications"])
        self._next: Task = (0, self._first)
        self._waiting: dict[Task, Outcome] = {}
        #: How many replications it was given.
        self.kept = 0
        self._paths = replications, timeseries
        self._replications = _File(replications, REPLICATIONS_SCHEMA)
        try:
            self._timeseries = _File(timeseries, TIMESERIES_SCHEMA)
        except BaseException:
            self._replications.discard()
            raise

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        try:
            self._replications.discard()
        finally:
            self._timeseries.discard()

    def keep(self, task: Task, outcome: Outcome) -> None:
        """Writes a finished replication, or holds it until those before it are written."""
        self.kept += 1
        self._waiting[task] = outcome
        while (found := self._waiting.pop(self._next, None)) is not None:
            self._add(self._next, found)
            scenario, replication = self._next
            last = replication + 1 == self._first + self._count
            self._next = (scenario + 1, self._first) if last else (scenario, replication + 1)

    def finish(self, folder: Path | None = None) -> None:
        """Puts both files, with the replications kept so far, in place, or into ``folder``."""
        for task in sorted(self._waiting):
            self._add(task, self._waiting.pop(task))
        files = self._replications, self._timeseries
        for file in files:
            file.close()
        for file, path in zip(files, self._paths, strict=True):
            # Once both are whole: a full disk leaves neither.
            file.place(path if folder is None else folder / path.name)

    def _add(self, task: Task, outcome: Outcome) -> None:
        scenario = self._scenarios[task[0]]
        metrics, values, units = zip(*outcome.rows, strict=True)
        self._replications.add(
            [
                _repeated(scenario, len(values)),
                pa.repeat(task[1], len(values)),
                pa.array(metrics, pa.string()),
                pa.array(values, pa.float64()),
                pa.array(units, pa.string()),
            ]
        )
        series = outcome.series
        rows, samples = series.values.size, len(series.times_s)
        names = np.repeat(np.arange(len(series.metrics)), samples)
        self._timeseries.add(
            [
                _repeated(scenario, rows),
                pa.repeat(task[1], rows),
                pa.array(series.metrics, pa.string()).take(pa.array(names)),
                pa.array(np.tile(series.times_s, len(series.metrics))),
                pa.array(series.values.ravel()),
                _repeated(SERIES_UNIT, rows),
            ]
        )
