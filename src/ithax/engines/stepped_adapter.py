"""``SteppedAdapter``: what the adapters of the stepped engines share (#605).

A stepped engine advances a model in fixed steps of ``time_step`` (``system_dynamics``,
``agent``). Its adapter gives ``capabilities``, writes its engine's own files in ``prepare``
and advances the model in ``simulate``; the base owns the work folder (``input.json``, and the
two tables, the step check and the falls below zero under ``output/``), the grid every engine
reads its times from, and ``collect``. Nothing is written when ``simulate`` was cancelled.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from functools import partial
from pathlib import Path
from typing import Any

from ithax.engines.adapter import CancelToken, Capabilities, Progress, Results, Table
from ithax.engines.run_tables import read_run_table
from ithax.engines.stepped import (
    REPLICATIONS_SCHEMA,
    TIMESERIES_SCHEMA,
    Series,
    replications_table,
    timeseries_table,
)
from ithax.engines.system_dynamics.step_check import step_issue
from ithax.files import atomic_write, atomic_write_with, remove
from ithax.model.exact import to_float
from ithax.model.issues import Issue
from ithax.model.model import Experiment, Model
from ithax.model.steps import step_in_words
from ithax.model.units import UNIT_SIZES
from ithax.strict_json import encode_json, read_json_object_file

__all__ = ["INPUT_FILE", "Simulated", "SteppedAdapter", "as_float"]

INPUT_FILE = "input.json"
REPLICATIONS_FILE = Path("output") / "replications.parquet"
TIMESERIES_FILE = Path("output") / "timeseries.parquet"
#: What halving the step showed (``step_check.as_record``; #805).
STEP_FILE = Path("output") / "step_check.json"
#: When each stock that is not allowed to fell below zero, by scenario (#818).
BELOW_FILE = Path("output") / "below_zero.json"


@dataclass(frozen=True)
class Simulated:
    """What a run found: its measures in scenario and replication order, what halving the step
    moved (``step_check.as_record``), and when a stock fell below zero (``Results``;
    empty for an engine without stocks)."""

    series: Sequence[Series]
    step_check: Mapping[str, Any]
    below_zero: Mapping[str, Mapping[str, float]]


class SteppedAdapter(ABC):
    """The part of ``EngineAdapter`` that does not depend on the stepped engine."""

    name: str
    version: str

    @abstractmethod
    def capabilities(self) -> Capabilities: ...

    @abstractmethod
    def prepare(
        self, model: Model, experiment: Experiment, unit: str, workdir: Path
    ) -> dict[str, Any]:
        """Writes the engine's own files, and gives its keys of ``input.json``, which hold
        everything ``simulate`` needs beside ``_grid``'s."""

    @abstractmethod
    def simulate(
        self,
        workdir: Path,
        engine_input: Mapping[str, Any],
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> Simulated | None:
        """Runs every scenario and replication; ``None`` when ``cancel`` was set."""

    def unit(self, model: Model, step: Fraction) -> str:
        """The unit the step is shown in: the model's ``time_unit``."""
        if model.time_unit is None:
            raise ValueError("a stepped model needs its time unit")
        return model.time_unit

    def method(self, step: str) -> str:
        """The method in the label (spec 5), given the step in words."""
        return f"step {step}"

    def judged(self, step: str) -> str:
        """The method as W212 names it, given the step in words."""
        return self.method(step)

    def validate(self, model: Model) -> list[Issue]:
        """Checks beyond the common ones (codes E300 to E399): none."""
        return []

    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None:
        """Writes ``input.json`` and the engine's files for experiment ``experiment_id``."""
        index, experiment = next(
            (at, item) for at, item in enumerate(model.experiments) if item.id == experiment_id
        )
        grid = experiment.grid
        if grid is None:
            raise ValueError("a stepped experiment needs its time grid")
        unit = self.unit(model, grid.time_step)
        words = step_in_words(grid.time_step / UNIT_SIZES[unit], unit)
        workdir.mkdir(parents=True, exist_ok=True)
        engine_input = {
            **self.prepare(model, experiment, unit, workdir),
            # Last, so that no key of the engine's takes the place of the grid's.
            "experiment": index,
            "steps": int(grid.length / grid.time_step),
            "steps_per_record": int(grid.record_interval / grid.time_step),
            "step_s": _pair(grid.time_step),
            "step_exact": _pair(grid.time_step / UNIT_SIZES[unit]),
            "unit": unit,
            "method": self.method(words),
            "judged": self.judged(words),
        }
        atomic_write(workdir / INPUT_FILE, encode_json(engine_input))

    def run(
        self,
        workdir: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> None:
        """Runs the engine, then writes the two tables and the step check; nothing when
        cancelled."""
        engine_input = read_json_object_file(workdir / INPUT_FILE)
        for output in (REPLICATIONS_FILE, TIMESERIES_FILE, STEP_FILE, BELOW_FILE):
            remove(workdir / output)
        found = self.simulate(workdir, engine_input, on_progress, cancel, workers)
        if found is None:
            return
        for table, path in (
            (timeseries_table(found.series), TIMESERIES_FILE),
            (replications_table(found.series), REPLICATIONS_FILE),
        ):
            (workdir / path).parent.mkdir(parents=True, exist_ok=True)
            atomic_write_with(workdir / path, partial(_write_parquet, table))
        atomic_write(workdir / STEP_FILE, encode_json(dict(found.step_check)))
        atomic_write(workdir / BELOW_FILE, encode_json(dict(found.below_zero)))

    def collect(self, workdir: Path) -> Results:
        """The two tables ``run`` wrote, W212 when halving the step moves a key number, and the
        method; ``FileNotFoundError`` when ``run`` did not finish."""
        engine_input = read_json_object_file(workdir / INPUT_FILE)
        replications = read_run_table(workdir / REPLICATIONS_FILE, REPLICATIONS_SCHEMA)
        timeseries = read_run_table(workdir / TIMESERIES_FILE, TIMESERIES_SCHEMA)
        issue = step_issue(
            read_json_object_file(workdir / STEP_FILE),
            Fraction(*engine_input["step_exact"]),
            engine_input["unit"],
            engine_input["judged"],
        )
        return Results(
            tables={"replications": replications, "timeseries": timeseries},
            warnings=[] if issue is None else [issue],
            method=engine_input["method"],
            below_zero=read_json_object_file(workdir / BELOW_FILE),
        )


def _write_parquet(table: Table, target: Path) -> None:
    import pyarrow.parquet as pq

    pq.write_table(table, target)


def _pair(value: Fraction) -> list[int]:
    """A fraction as ``input.json`` holds it, exactly: ``[numerator, denominator]``."""
    return [value.numerator, value.denominator]


def as_float(value: int | float | Fraction) -> float:
    """``value`` as a float; one that no float holds is an error of the program, since the
    loader has refused it."""
    converted = to_float(value)
    if converted is None:
        raise ValueError(f"{value} is beyond the largest float")
    return converted
