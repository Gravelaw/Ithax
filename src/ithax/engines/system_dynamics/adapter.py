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

import traceback
import warnings
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from fractions import Fraction
from functools import partial
from importlib import metadata
from pathlib import Path
from typing import Any

import numpy as np

import ithax
from ithax.engines.adapter import CancelToken, Capabilities, Progress, Results, RunIssue, Table
from ithax.engines.stepped import (
    REPLICATIONS_SCHEMA,
    TIMESERIES_SCHEMA,
    Series,
    replications_table,
    timeseries_table,
)
from ithax.engines.system_dynamics.checked import (
    TOO_DEEP,
    NotFinite,
    TooDeep,
    checked_source,
)
from ithax.engines.system_dynamics.xmile import engine_name, initial_name, step_name, xmile_text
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
        steps = int(grid.length / grid.time_step)
        step = grid.time_step / size
        workdir.mkdir(parents=True, exist_ok=True)
        files = []
        for index, scenario in enumerate(experiment.scenarios):
            name = f"scenario-{index}.xmile"
            value = partial(_value, model, scenario)
            atomic_write(workdir / name, xmile_text(model, value, steps, step, ithax.__version__))
            files.append({"id": scenario.id, "file": name})
        engine_input = {
            "records": int(grid.length / grid.record_interval),
            "record_s": _pair(grid.record_interval),
            "steps_per_record": int(grid.record_interval / grid.time_step),
            "method": f"Euler, step {_step_text(grid.time_step / size)} {unit}",
            "step_exact": _pair(grid.time_step / size),
            "unit": unit,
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
        import pyarrow.parquet as pq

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
        columns = [measure["name"] for measure in engine_input["measures"]]
        try:
            model = _load(workdir, scenario["file"])
        except TooDeep as failed:
            name = None if failed.name is None else _measure_name(failed.name, columns)
            raise RunIssue(too_deep_issue(scenario["id"], name, engine_input)) from failed
        records, per_chunk = (
            engine_input["records"],
            max(1, CHUNK_STEPS // engine_input["steps_per_record"]),
        )
        found: dict[str, list[float]] = {name: [] for name in columns}
        done = 0
        total = len(engine_input["scenarios"])
        if index == 0:  # the first scenario starts: what came before is the run's start (#739)
            on_progress(Progress(0.0, f"Scenario 1 of {total}, 0 of {records} records"))
        while done < records:  # bound: ``done`` rises by at least 1 to ``records``
            if cancel.is_set():
                return None
            upto = min(records, done + per_chunk)
            values = _chunk(model, _Place(scenario["id"], done, upto), columns, engine_input)
            skip = 0 if done == 0 else 1  # a continued chunk repeats its start
            for column, name in enumerate(columns):
                found[name] += [float(value) for value in values[skip:, column]]
            done = upto
            on_progress(
                Progress(
                    (index + done / records) / total,
                    f"Scenario {index + 1} of {total}, {done} of {records} records",
                )
            )
        return found


def _load(workdir: Path, file: str) -> object:
    """The scenario's model, its Python checked (``checked_source``): PySD writes it beside
    the XMILE file, and the checked copy is loaded, not initialised, so the initial values
    are computed inside ``_chunk``'s handler."""
    import pysd

    written = (workdir / file).with_suffix(".py")
    checked = workdir / f"checked-{written.name}"
    # The one place for the class (fifth review of PR #486): whatever nests too deeply for
    # PySD's parser, for CPython's compiler or for the rewrite is ``TooDeep``, E411.
    try:
        pysd.read_xmile(str(workdir / file), initialize=False)
    except TOO_DEEP as failed:
        raise TooDeep(None) from failed
    atomic_write(checked, checked_source(written.read_text("utf-8")).encode("utf-8"))
    try:
        model: object = pysd.load(str(checked), initialize=False)
    except TOO_DEEP as failed:
        raise TooDeep(None) from failed
    return model


#: What a run raises when a value is not a finite real number: Python's float errors and
#: ``NotFinite`` from the checked module. Every one is E409.
_ARITHMETIC = (ZeroDivisionError, OverflowError, NotFinite)


@dataclass(frozen=True)
class _Place:
    """A chunk of one scenario: records ``done`` to ``upto``."""

    scenario: str
    done: int
    upto: int


def _chunk(
    model: object, place: _Place, columns: list[str], engine_input: Mapping[str, Any]
) -> np.ndarray:
    """One chunk's records. The model runs in steps (``dt`` 1), so every time PySD keeps
    is a whole number of steps and its float tolerance on times drops no record (review of
    PR #486); the row count is checked all the same. This is the one handler for values:
    every operation is checked where it happens (``checked``) and every component is
    computed at every step, so a value that is not a finite real number stops the run with
    E409 at the step and component where it first appears."""
    every = engine_input["steps_per_record"]
    more = {} if place.done == 0 else {"initial_condition": "current"}
    try:
        with np.errstate(all="ignore"):  # every value is checked by ``value``
            frame: Any = getattr(model, "run")(  # noqa: B009  # PySD ships no types
                time_step=1,
                saveper=every,
                final_time=place.upto * every,
                return_columns=columns,
                **more,
            )
    except _ARITHMETIC as stopped:
        step = int(getattr(model, "time")())  # noqa: B009  # the step that failed
        name = _failing_name(model, stopped, columns)
        raise RunIssue(not_finite_issue(place.scenario, name, step, engine_input)) from stopped
    except TOO_DEEP as stopped:  # a chain of components too long for Python's stack
        name = _failing_name(model, stopped, columns)
        raise RunIssue(too_deep_issue(place.scenario, name, engine_input)) from stopped
    if len(frame) != place.upto - place.done + 1:
        raise RuntimeError(
            f"PySD returned {len(frame)} records for records {place.done} to {place.upto} "
            f"of scenario {place.scenario!r}; expected {place.upto - place.done + 1}"
        )
    return np.asarray(frame[columns].to_numpy(), dtype=float)


def _failing_name(model: object, stopped: BaseException, columns: list[str]) -> str | None:
    """The engine name of the component whose value failed: the innermost frame of the
    traceback that is a component's function, its Python name mapped back through the
    model's ``namespace`` (an id like ``a__b`` is not ``c_a__b`` in Python); a stock's hidden
    initial value names its stock, and a flow's hidden step amount its flow."""
    namespace: Mapping[str, str] = getattr(model, "namespace")  # noqa: B009
    names = {python: name for name, python in namespace.items()}
    for frame in reversed(traceback.extract_tb(stopped.__traceback__)):
        name = _measure_name(names.get(frame.name, ""), columns)
        if name is not None:
            return name
    return None


def _measure_name(name: str, columns: list[str]) -> str | None:
    """The engine name of the component an XMILE name stands for: itself, or for a hidden
    name the component it belongs to (a stock's initial value, a flow's step amount)."""
    for hidden in _HIDDEN:
        if name.startswith(hidden):
            name = engine_name(name.removeprefix(hidden))
    return name if name in columns else None


_HIDDEN = (initial_name(""), step_name(""))


def not_finite_issue(
    scenario: str, name: str | None, step: int, engine_input: Mapping[str, Any]
) -> Issue:
    """E409 (spec 5 "System dynamics"): a value of the run is not a finite real number, from
    a division by zero, the logarithm of 0 or less, an exponential beyond the floats, or a
    negative number to a power that is not whole. ``name`` is the engine name of the
    component, when one is known; ``step`` is the step where the value first appears."""
    ids = {
        measure["name"]: measure["measure"].split(".")[0] for measure in engine_input["measures"]
    }
    component = ids.get(name) if name is not None else None
    when = Fraction(*engine_input["step_exact"]) * step
    where = f"{component!r}" if component else "a value"
    return Issue(
        code="E409",
        component=component,
        path="",
        message=(
            f"The run of scenario {scenario!r} was stopped: {where} is not a finite real "
            f"number at time {_float(when):g} {engine_input['unit']}, from a division by "
            "zero, the logarithm of 0 or less, an exponential beyond the largest number, or "
            "a negative number to a power that is not whole."
        ),
        hint="Guard the expression, for example with max(x, 1e-9) before ln, a division or "
        "a power.",
    )


def too_deep_issue(scenario: str, name: str | None, engine_input: Mapping[str, Any]) -> Issue:
    """E411 (spec 5 "System dynamics"): the engine cannot take the model, which validation
    accepted, because an expression, or the model, is nested too deeply or is too long for
    PySD's parser or for CPython (fifth review of PR #486)."""
    ids = {
        measure["name"]: measure["measure"].split(".")[0] for measure in engine_input["measures"]
    }
    component = ids.get(name) if name is not None else None
    where = f"the expression of {component!r}" if component else "an expression of the model"
    return Issue(
        code="E411",
        component=component,
        path="",
        message=(
            f"The run of scenario {scenario!r} could not start: {where} is nested too deeply "
            "or is too long for the engine, PySD, or for Python (approximately, with PySD "
            "3.14.3: products of sums nested about 20 levels, a chain of about 480 "
            "components that each need the next, or a sum of about 9,900 terms; the limits "
            "move with the Python version)."
        ),
        hint="Split the expression into auxiliaries, or shorten the chain of components.",
    )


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


def _value(model: Model, scenario: Scenario, parameter_id: str) -> float:
    """A parameter's number in the scenario. Only the parameters an expression names are
    asked for (review of PR #486: an unused quantity, or an unused whole number beyond the
    floats, once made translate raise); for those, E152 and E123 have refused a quantity
    and a value no float holds."""
    value = scenario.set.get(parameter_id, model.parameters[parameter_id].value)
    if isinstance(value, Quantity):
        raise ValueError(f"parameter {parameter_id!r} is a quantity; E152 refuses it")
    return _float(value)


def _write_parquet(table: Table, target: Path) -> None:
    import pyarrow.parquet as pq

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
