"""The ``system_dynamics`` adapter: stocks and flows on PySD through XMILE (spec 5).

Registered in ``pyproject.toml`` as entry point ``pysd`` in group ``ithax.engines``. Its
``capabilities()`` reports the model layer's ``system_dynamics`` catalogue, PySD's licence
(MIT) and invocation (imported, ``in-process``; ``docs/decisions/2026-12-06-pysd-dependency.md``).

- ``translate`` writes one XMILE file per scenario, ``scenario-<n>.xmile``, each with that
  scenario's parameter values written in, and ``input.json`` with the run's times.
- ``run`` has PySD translate each file (PySD writes its Python beside it, inside
  ``workdir``) and run it with ``run(time_step=..., saveper=...)``. The step is never
  passed through ``params``, which PySD 3.14.3 ignored in the trial (spec 5). The run is
  taken in chunks of at most ``CHUNK_STEPS`` steps, continued with
  ``initial_condition="current"``, so ``cancel`` is checked between chunks; the trial gave
  results equal to an unbroken run, bit for bit. Then it writes the ``replications`` and
  ``timeseries`` tables (``ithax.engines.stepped``); nothing when cancelled.
- ``collect`` reads both tables, with the method for the label: "Euler, step 1/64 d".

PySD 3.14.3 raises a chardet ``DeprecationWarning`` on import and a pandas
``set_index(inplace=...)`` deprecation on each run; ``_known_warnings`` filters exactly
these two, by message and module (spec 5, #278).
"""

from __future__ import annotations

import warnings
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from fractions import Fraction
from functools import partial
from importlib import metadata
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

import ithax
from ithax.engines.adapter import CancelToken, Capabilities, Progress, Results, Table
from ithax.engines.stepped import (
    REPLICATIONS_SCHEMA,
    TIMESERIES_SCHEMA,
    Series,
    replications_table,
    timeseries_table,
)
from ithax.engines.system_dynamics.xmile import engine_name, xmile_text
from ithax.files import atomic_write, atomic_write_with
from ithax.model.catalogue import SYSTEM_DYNAMICS_TYPES
from ithax.model.exact import to_float
from ithax.model.issues import Issue
from ithax.model.model import Model, Scenario
from ithax.model.units import UNIT_SIZES, Quantity
from ithax.strict_json import encode_json, read_json_object_file

__all__ = ["CHUNK_STEPS", "INPUT_FILE", "PysdAdapter"]

INPUT_FILE = "input.json"
REPLICATIONS_FILE = Path("output") / "replications.parquet"
TIMESERIES_FILE = Path("output") / "timeseries.parquet"
#: The most steps PySD takes between two checks of ``cancel``: about 0.5 s in the trial,
#: where 150,000 steps of four flows took 1.7 s.
CHUNK_STEPS = 40_000
#: The two warnings PySD 3.14.3 raises (spec 5 "System dynamics"): message, module.
KNOWN_WARNINGS = (
    ("chardet.universaldetector is deprecated", "pysd.py_backend.utils"),
    ("The inplace keyword in DataFrame.set_index is deprecated", "pysd.py_backend.output"),
)


@contextmanager
def _known_warnings() -> Iterator[None]:
    with warnings.catch_warnings():
        for message, module in KNOWN_WARNINGS:
            warnings.filterwarnings(
                "ignore", message=message, category=DeprecationWarning, module=module
            )
        yield


class PysdAdapter:
    """The PySD adapter for the ``system_dynamics`` domain."""

    name: str = "pysd"
    version: str = metadata.version("pysd")

    def capabilities(self) -> Capabilities:
        """The ``system_dynamics`` domain and its three types, no special hardware, MIT,
        imported into the process."""
        return Capabilities(
            domains=("system_dynamics",),
            component_types=SYSTEM_DYNAMICS_TYPES,
            hardware=(),
            parallel_modes=(),
            licence="MIT",
            invocation="in-process",
            distribution="pysd",
        )

    def validate(self, model: Model) -> list[Issue]:
        """Checks beyond the common ones (codes E300 to E399): none."""
        return []

    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None:
        """Writes one XMILE file per scenario of experiment ``experiment_id`` and
        ``input.json``."""
        experiment = next(item for item in model.experiments if item.id == experiment_id)
        grid, unit = experiment.grid, model.time_unit
        if grid is None or unit is None:
            raise ValueError("a system_dynamics experiment needs its time grid and time unit")
        size = UNIT_SIZES[unit]
        times = {
            "start": 0.0,
            "stop": _float(grid.length / size),
            "dt": _float(grid.time_step / size),
        }
        workdir.mkdir(parents=True, exist_ok=True)
        files = []
        for index, scenario in enumerate(experiment.scenarios):
            name = f"scenario-{index}.xmile"
            text = xmile_text(model, _values(model, scenario).__getitem__, times, ithax.__version__)
            atomic_write(workdir / name, text)
            files.append({"id": scenario.id, "file": name})
        engine_input = {
            "dt": times["dt"],
            "saveper": _float(grid.record_interval / size),
            "saveper_exact": _pair(grid.record_interval / size),
            "records": int(grid.length / grid.record_interval),
            "record_s": _pair(grid.record_interval),
            "steps_per_record": int(grid.record_interval / grid.time_step),
            "method": f"Euler, step {_step_text(grid.time_step / size)} {unit}",
            "scenarios": files,
            "measures": [
                {
                    "name": engine_name(item.id),
                    "measure": f"{item.id}.value",
                    "unit": f"1/{unit}" if item.type == "flow" else "1",
                }
                for item in model.components
            ],
        }
        atomic_write(workdir / INPUT_FILE, encode_json(engine_input))

    def run(
        self,
        workdir: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> None:
        """Runs every scenario, then writes the two tables; nothing when cancelled."""
        engine_input = read_json_object_file(workdir / INPUT_FILE)
        for output in (REPLICATIONS_FILE, TIMESERIES_FILE):
            (workdir / output).unlink(missing_ok=True)
        series: list[Series] = []
        scenarios = engine_input["scenarios"]
        for index, scenario in enumerate(scenarios):
            frame = _run_scenario(workdir, engine_input, scenario, cancel, on_progress, index)
            if frame is None:
                return
            series += _series(engine_input, scenario["id"], frame)
        warmup = {scenario["id"]: 0.0 for scenario in scenarios}
        for table, path in (
            (timeseries_table(series), TIMESERIES_FILE),
            (replications_table(series, warmup), REPLICATIONS_FILE),
        ):
            (workdir / path).parent.mkdir(parents=True, exist_ok=True)
            atomic_write_with(workdir / path, partial(_write_parquet, table))

    def collect(self, workdir: Path) -> Results:
        """The two tables ``run`` wrote, and the method; ``FileNotFoundError`` when ``run``
        did not finish."""
        engine_input = read_json_object_file(workdir / INPUT_FILE)
        replications = pq.read_table(workdir / REPLICATIONS_FILE, schema=REPLICATIONS_SCHEMA)
        timeseries = pq.read_table(workdir / TIMESERIES_FILE, schema=TIMESERIES_SCHEMA)
        return Results(
            tables={"replications": replications, "timeseries": timeseries},
            warnings=[],
            method=str(engine_input["method"]),
        )


def _run_scenario(
    workdir: Path,
    engine_input: Mapping[str, Any],
    scenario: Mapping[str, str],
    cancel: CancelToken,
    on_progress: Callable[[Progress], None],
    index: int,
) -> dict[str, list[float]] | None:
    """Each measure's values in one scenario, by engine name, at every record from 0 to
    the end; ``None`` when ``cancel`` was set."""
    with _known_warnings():
        import pysd

        model = pysd.read_xmile(str(workdir / scenario["file"]))
        records, per_chunk = (
            engine_input["records"],
            max(1, CHUNK_STEPS // engine_input["steps_per_record"]),
        )
        columns = [measure["name"] for measure in engine_input["measures"]]
        saveper = Fraction(*engine_input["saveper_exact"])
        found: dict[str, list[float]] = {name: [] for name in columns}
        done = 0
        total = len(engine_input["scenarios"])
        while done < records:  # bound: ``done`` rises by at least 1 to ``records``
            if cancel.is_set():
                return None
            upto = min(records, done + per_chunk)
            more = {} if done == 0 else {"initial_condition": "current"}
            frame = model.run(
                time_step=engine_input["dt"],
                saveper=engine_input["saveper"],
                final_time=_float(upto * saveper),
                return_columns=columns,
                **more,
            )
            skip = 0 if done == 0 else 1  # a continued chunk repeats its start
            for name in columns:
                found[name] += [float(value) for value in frame[name].to_numpy()[skip:]]
            done = upto
            on_progress(
                Progress(
                    (index + done / records) / total,
                    f"Scenario {index + 1} of {total}, {done} of {records} records",
                )
            )
        return found


def _series(
    engine_input: Mapping[str, Any], scenario: str, found: Mapping[str, list[float]]
) -> list[Series]:
    record = Fraction(*engine_input["record_s"])
    times = [_float(record * k) for k in range(engine_input["records"] + 1)]
    return [
        Series(
            scenario,
            0,
            measure["measure"],
            measure["unit"],
            times,
            found[measure["name"]],
        )
        for measure in engine_input["measures"]
    ]


def _values(model: Model, scenario: Scenario) -> dict[str, float]:
    values: dict[str, float] = {}
    for parameter_id, parameter in model.parameters.items():
        value = scenario.set.get(parameter_id, parameter.value)
        if isinstance(value, Quantity):
            raise ValueError(f"parameter {parameter_id!r} is a quantity; E152 refuses it")
        values[parameter_id] = _float(value)
    return values


def _write_parquet(table: Table, target: Path) -> None:
    pq.write_table(table, target)


def _pair(value: Fraction) -> list[int]:
    """A fraction as ``input.json`` holds it, exactly: ``[numerator, denominator]``."""
    return [value.numerator, value.denominator]


def _float(value: int | float | Fraction) -> float:
    converted = to_float(value)
    if converted is None:
        raise ValueError(f"{value} is beyond the largest float")
    return converted


def _step_text(step: Fraction) -> str:
    """A step in the time unit as the label writes it: a unit fraction as ``1/64``, else
    its decimal (spec 5 "The method in the label")."""
    if step.numerator == 1 and step.denominator > 1:
        return f"1/{step.denominator}"
    return str(step.numerator) if step.denominator == 1 else repr(_float(step))
