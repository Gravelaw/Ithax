"""The ``system_dynamics`` adapter: stocks and flows on PySD through XMILE (spec 5).

Registered in ``pyproject.toml`` as entry point ``pysd`` in group ``ithax.engines``. Its
``capabilities()`` reports the model layer's ``system_dynamics`` catalogue, PySD's licence
(MIT) and invocation (imported, ``in-process``; ``docs/decisions/2026-12-06-pysd-dependency.md``).

- ``translate`` writes two XMILE files per scenario, ``scenario-<n>.xmile`` and, at half the
  step, ``scenario-<n>-half.xmile``, each with that scenario's parameter values written in,
  and ``input.json`` with the run's times.
- ``run`` has PySD translate each file (PySD writes its Python beside it, inside
  ``workdir``) and run it with ``run(time_step=..., saveper=...)``. The step is never
  passed through ``params``, which PySD 3.15.0 ignores (spec 5). The run is
  taken in chunks of at most ``CHUNK_STEPS`` steps, continued with
  ``initial_condition="current"``, so ``cancel`` is checked between chunks; the trial gave
  results equal to an unbroken run, bit for bit. PySD gives every step, and
  ``ithax.engines.stepped`` thins the curve (#808). Then it writes the ``replications`` and
  ``timeseries`` tables, and what the run at half the step moved (``step_check``, #805);
  nothing when cancelled.
- ``collect`` reads them, with the method for the label: "Euler, step 1/64 d".

PySD 3.15.0 raises a chardet ``DeprecationWarning`` on import; ``_known_warnings`` filters
exactly this one, by message and module (spec 5, #278, #706).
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
from ithax.engines.run_tables import read_run_table
from ithax.engines.stepped import (
    REPLICATIONS_SCHEMA,
    TAIL,
    TIMESERIES_SCHEMA,
    Recorder,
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
from ithax.engines.system_dynamics.step_check import (
    CLOSE,
    Moved,
    Terms,
    as_record,
    in_steps,
    instant,
    moved,
    overshoot,
    share_for,
    step_issue,
    terms,
    unseen,
)
from ithax.engines.system_dynamics.xmile import engine_name, initial_name, step_name, xmile_text
from ithax.files import atomic_write, atomic_write_with, remove
from ithax.model.catalogue import SYSTEM_DYNAMICS_TYPES
from ithax.model.exact import to_float
from ithax.model.issues import Issue, pointer
from ithax.model.model import Model, Scenario
from ithax.model.steps import step_in_words, step_share
from ithax.model.units import UNIT_SIZES, Quantity
from ithax.model.validation.system_dynamics import expressions_of
from ithax.strict_json import encode_json, read_json_object_file

__all__ = ["CHUNK_STEPS", "INPUT_FILE", "PysdAdapter"]

INPUT_FILE = "input.json"
REPLICATIONS_FILE = Path("output") / "replications.parquet"
TIMESERIES_FILE = Path("output") / "timeseries.parquet"
#: What the run at half the step showed (``step_check.as_record``).
STEP_FILE = Path("output") / "step_check.json"
#: When each stock that is not allowed to fell below zero, by scenario (#818).
BELOW_FILE = Path("output") / "below_zero.json"
#: The most steps PySD takes between two checks of ``cancel``: about 0.5 s in the trial,
#: where 150,000 steps of four flows took 1.7 s.
CHUNK_STEPS = 40_000
#: The most values PySD holds at once, which bounds the steps of a model of many components.
CHUNK_CELLS = 400_000
#: The one warning PySD 3.15.0 raises (spec 5 "System dynamics"): message, module.
KNOWN_WARNINGS = (("chardet.universaldetector is deprecated", "pysd.py_backend.utils"),)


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
        index, experiment = next(
            (at, item) for at, item in enumerate(model.experiments) if item.id == experiment_id
        )
        grid, unit = experiment.grid, model.time_unit
        if grid is None or unit is None:
            raise ValueError("a system_dynamics experiment needs its time grid and time unit")
        size = UNIT_SIZES[unit]
        steps = int(grid.length / grid.time_step)
        step = grid.time_step / size
        workdir.mkdir(parents=True, exist_ok=True)
        files = []
        for number, scenario in enumerate(experiment.scenarios):
            names = f"scenario-{number}.xmile", f"scenario-{number}-half.xmile"
            value = partial(_value, model, scenario)
            for name, times in zip(names, (1, 2), strict=True):
                text = xmile_text(model, value, steps * times, step / times, ithax.__version__)
                atomic_write(workdir / name, text)
            files.append(
                {
                    "id": scenario.id,
                    "file": names[0],
                    "half": names[1],
                    "terms": _added(model, value, _float(step)),
                    "unseen": _unseen(model, scenario.id, value, step, steps),
                    "instant": _instant(model, value, step * steps),
                }
            )
        engine_input = {
            "experiment": index,
            "steps": steps,
            "step_s": _pair(grid.time_step),
            "steps_per_record": int(grid.record_interval / grid.time_step),
            "method": f"Euler, step {step_in_words(grid.time_step / size, unit)}",
            "step_exact": _pair(grid.time_step / size),
            "unit": unit,
            "scenarios": files,
            "measures": [
                {
                    "name": engine_name(item.id),
                    "measure": f"{item.id}.value",
                    "unit": f"1/{unit}" if item.type == "flow" else "1",
                    "stock": item.type == "stock",
                    "floor": item.type == "stock" and not item.settings.get("can_be_negative"),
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
        """Runs every scenario, each again at half the step, then writes the two tables and
        what halving the step moved; nothing when cancelled."""
        engine_input = read_json_object_file(workdir / INPUT_FILE)
        for output in (REPLICATIONS_FILE, TIMESERIES_FILE, STEP_FILE, BELOW_FILE):
            remove(workdir / output)
        series: list[Series] = []
        checks: list[_Check] = []
        below: dict[str, dict[str, float]] = {}
        for index, scenario in enumerate(engine_input["scenarios"]):
            whole, half = _passes(engine_input, scenario, index)
            found = _run_scenario(workdir, engine_input, whole, cancel, on_progress)
            if found is None:
                return
            check = _checked(workdir, engine_input, scenario, half, found, cancel, on_progress)
            if check is None:
                return
            checks.append(check)
            below[scenario["id"]] = _below_zero(engine_input, found)
            series += _series(engine_input, scenario["id"], found)
        for table, path in (
            (timeseries_table(series), TIMESERIES_FILE),
            (replications_table(series), REPLICATIONS_FILE),
        ):
            (workdir / path).parent.mkdir(parents=True, exist_ok=True)
            atomic_write_with(workdir / path, partial(_write_parquet, table))
        atomic_write(workdir / STEP_FILE, encode_json(_step_record(engine_input, checks)))
        atomic_write(workdir / BELOW_FILE, encode_json(below))

    def collect(self, workdir: Path) -> Results:
        """The two tables ``run`` wrote, W212 when halving the step moved a key number, and
        the method; ``FileNotFoundError`` when ``run``
        did not finish."""
        engine_input = read_json_object_file(workdir / INPUT_FILE)
        replications = read_run_table(workdir / REPLICATIONS_FILE, REPLICATIONS_SCHEMA)
        timeseries = read_run_table(workdir / TIMESERIES_FILE, TIMESERIES_SCHEMA)
        method = str(engine_input["method"])
        issue = step_issue(
            read_json_object_file(workdir / STEP_FILE),
            Fraction(*engine_input["step_exact"]),
            engine_input["unit"],
            method,
        )
        return Results(
            tables={"replications": replications, "timeseries": timeseries},
            warnings=[] if issue is None else [issue],
            method=method,
            below_zero=read_json_object_file(workdir / BELOW_FILE),
        )


def _unseen(
    model: Model, scenario: str, value: Callable[[str], float], step: Fraction, steps: int
) -> dict[str, Any] | None:
    """The first stretch of time in an expression that no step falls in (#1024), and how many
    times shorter a step puts ten in it: ``None`` at a single time, which no step mends."""
    trees = expressions_of(model)
    for item in model.components:
        if item.type == "stock" or item.id not in trees:
            continue  # a stock's expression is its value at time 0
        found = unseen(trees[item.id], value, step / 2, step * steps)
        if found is not None:
            start, end = found
            width = Fraction(end) - Fraction(start)
            share = step_share(step / width / Fraction(CLOSE)) if width else None
            return {
                "component": item.id,
                "scenario": scenario,
                "start": start,
                "end": end,
                "share": share,
            }
    return None


def _instant(
    model: Model, value: Callable[[str], float], length: Fraction
) -> dict[str, Any] | None:
    """The first flow or auxiliary that gives a value at one time only, and that time."""
    trees = expressions_of(model)
    for item in model.components:
        if item.type != "stock" and item.id in trees:
            time = instant(trees[item.id], value, length)
            if time is not None:
                return {"component": item.id, "time": time}
    return None


def _added(model: Model, value: Callable[[str], float], step: float) -> list[Terms]:
    """What each component adds up (``step_check.terms``), in component order; a stock adds
    the amounts its flows move in a step."""
    trees = expressions_of(model)
    found: list[Terms] = []
    for item in model.components:
        if item.type != "stock":
            found.append(terms(trees[item.id], value))
            continue
        flows = [
            flow.id
            for flow in model.components
            if flow.type == "flow"
            and item.id in (flow.settings.get("from"), flow.settings.get("to"))
        ]
        found.append((dict.fromkeys(flows, step), 0.0))
    return found


@dataclass(frozen=True)
class _Pass:
    """One run of one scenario: at the model's step, or again at half of it. ``step`` is in
    ``time_unit``; ``span`` is the part of the whole run's progress before it and its own."""

    scenario: str
    file: str
    steps: int
    step: Fraction
    step_s: Fraction
    every: int
    words: str
    span: tuple[Fraction, Fraction]
    first: bool


@dataclass(frozen=True)
class _Check:
    """What one scenario's run at half the step showed: the key numbers that moved, why it
    stopped if it did, and how fast a stock overshot at the model's step (``overshoot``)."""

    moved: list[Moved]
    stopped: str | None
    growth: float | None


def _passes(
    engine_input: Mapping[str, Any], scenario: Mapping[str, Any], index: int
) -> tuple[_Pass, _Pass]:
    """A scenario's two runs. The second takes twice the steps, so two thirds of its time."""
    total = len(engine_input["scenarios"])
    words = f"Scenario {index + 1:,} of {total:,}"
    step, step_s = Fraction(*engine_input["step_exact"]), Fraction(*engine_input["step_s"])
    steps, every = engine_input["steps"], engine_input["steps_per_record"]
    third = Fraction(1, 3 * total)
    before = Fraction(index, total)
    return (
        _Pass(
            scenario["id"],
            scenario["file"],
            steps,
            step,
            step_s,
            every,
            words,
            (before, third),
            index == 0,
        ),
        _Pass(
            scenario["id"],
            scenario["half"],
            2 * steps,
            step / 2,
            step_s / 2,
            2 * every,
            f"{words}, checked at half the step",
            (before + third, 2 * third),
            False,
        ),
    )


def _checked(
    workdir: Path,
    engine_input: Mapping[str, Any],
    scenario: Mapping[str, Any],
    half: _Pass,
    found: Recorder,
    cancel: CancelToken,
    on_progress: Callable[[Progress], None],
) -> _Check | None:
    """The scenario run again at half the step, against ``found``; ``None`` when cancelled. A
    value that is not finite there does not stop the run, whose own values are: W212 says so."""
    measures = [measure["measure"] for measure in engine_input["measures"]]
    growth = _growth(engine_input, found.tail)
    try:
        again = _run_scenario(workdir, engine_input, half, cancel, on_progress)
    except RunIssue as stopped:
        return _Check([], stopped.issue.message, growth)
    if again is None:
        return None
    added = scenario["terms"]
    return _Check(moved(half.scenario, measures, found, again, added), None, growth)


def _step_record(engine_input: Mapping[str, Any], checks: list[_Check]) -> dict[str, Any]:
    """``STEP_FILE``: every scenario's check together."""
    grew = [check.growth for check in checks if check.growth is not None]
    return as_record(
        engine_input["experiment"],
        [item for check in checks for item in check.moved],
        next((check.stopped for check in checks if check.stopped is not None), None),
        max(grew, default=None),
        next((item["unseen"] for item in engine_input["scenarios"] if item["unseen"]), None),
        next((item["instant"] for item in engine_input["scenarios"] if item["instant"]), None),
    )


def _below_zero(engine_input: Mapping[str, Any], found: Recorder) -> dict[str, float]:
    """When each stock that is not allowed to fell below zero, in seconds, by its id (#818)."""
    return {
        measure["measure"].removesuffix(".value"): time
        for column, measure in enumerate(engine_input["measures"])
        if measure["floor"] and (time := found.below_zero_at(column)) is not None
    }


def _growth(engine_input: Mapping[str, Any], rows: np.ndarray) -> float | None:
    """The fastest ``overshoot`` of the stocks in the last steps' ``rows``."""
    found = [
        growth
        for column, measure in enumerate(engine_input["measures"])
        if measure["stock"] and (growth := overshoot(rows[:, column])) is not None
    ]
    return max(found, default=None)


def _run_scenario(
    workdir: Path,
    engine_input: Mapping[str, Any],
    pass_: _Pass,
    cancel: CancelToken,
    on_progress: Callable[[Progress], None],
) -> Recorder | None:
    """Each measure at every step of one pass, by the order of ``measures``; ``None`` when
    ``cancel`` was set."""
    with _known_warnings():
        columns = [measure["name"] for measure in engine_input["measures"]]
        try:
            model = _load(workdir, pass_.file)
        except TooDeep as failed:
            name = None if failed.name is None else _measure_name(failed.name, columns)
            raise RunIssue(too_deep_issue(pass_.scenario, name, engine_input)) from failed
        recorder = Recorder(len(columns), pass_.step_s, pass_.every)
        steps, done = pass_.steps, 0
        per_chunk = max(1, min(CHUNK_STEPS, CHUNK_CELLS // max(1, len(columns))))
        if pass_.first:  # the first pass starts: what came before is the run's start (#739)
            on_progress(Progress(0.0, f"{pass_.words}, 0 of {steps:,} steps"))
        while done < steps:  # bound: ``done`` rises by at least 1 to ``steps``
            if cancel.is_set():
                return None
            upto = min(steps, done + per_chunk)
            values = _chunk(model, _Place(pass_, done, upto, recorder), columns, engine_input)
            recorder.add(values if done == 0 else values[1:])  # a later chunk repeats its start
            done = upto
            before, share = pass_.span
            # Exact, so the last is 1 and none is above it (review of #805).
            fraction = _float(before + share * Fraction(done, steps))
            on_progress(Progress(fraction, f"{pass_.words}, {done:,} of {steps:,} steps"))
        return recorder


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
    """A chunk of one pass: steps ``done`` to ``upto``, after those in ``before``."""

    pass_: _Pass
    done: int
    upto: int
    before: Recorder


def _chunk(
    model: object, place: _Place, columns: list[str], engine_input: Mapping[str, Any]
) -> np.ndarray:
    """One chunk's values at every step, its start included. The model runs in steps
    (``dt`` 1), so every time PySD keeps is a whole number of steps and its float tolerance
    on times drops none (review of PR #486); the row count is checked all the same. This is
    the one handler for values: every operation is checked where it happens (``checked``) and
    every component is computed at every step, so a value that is not a finite real number
    stops the run with E409 at the step and component where it first appears."""
    scenario = place.pass_.scenario
    more = {} if place.done == 0 else {"initial_condition": "current"}
    try:
        with np.errstate(all="ignore"):  # every value is checked by ``value``
            frame: Any = getattr(model, "run")(  # noqa: B009  # PySD ships no types
                time_step=1,
                saveper=1,
                final_time=place.upto,
                return_columns=columns,
                **more,
            )
    except _ARITHMETIC as stopped:
        step = int(getattr(model, "time")())  # noqa: B009  # the step that failed
        name = _failing_name(model, stopped, columns)
        growth = _growth(engine_input, _last_rows(model, place, columns))
        raise RunIssue(not_finite_issue(place.pass_, name, step, engine_input, growth)) from stopped
    except TOO_DEEP as stopped:  # a chain of components too long for Python's stack
        name = _failing_name(model, stopped, columns)
        raise RunIssue(too_deep_issue(scenario, name, engine_input)) from stopped
    if len(frame) != place.upto - place.done + 1:
        raise RuntimeError(
            f"PySD returned {len(frame):,} values for steps {place.done} to {place.upto} "
            f"of scenario {scenario!r}; expected {place.upto - place.done + 1}"
        )
    return np.asarray(frame[columns].to_numpy(), dtype=float)


def _last_rows(model: object, place: _Place, columns: list[str]) -> np.ndarray:
    """The last whole rows PySD held when a run stopped, after those of the chunks before."""
    namespace: Mapping[str, str] = getattr(model, "namespace")  # noqa: B009
    kept: Any = getattr(getattr(model, "output", None), "handler", None)
    held: Mapping[str, list[float]] = getattr(kept, "ds", None) or {}
    lists = [held.get(namespace.get(name, name), []) for name in columns]
    whole = min((len(each) for each in lists), default=0)
    rows = np.array([each[max(0, whole - TAIL) : whole] for each in lists], dtype=float).T
    rows = rows[1:] if place.done > 0 and whole <= TAIL else rows  # it repeats the last row
    return np.concatenate([place.before.tail, rows.reshape(-1, len(columns))])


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
    pass_: _Pass,
    name: str | None,
    step: int,
    engine_input: Mapping[str, Any],
    growth: float | None,
) -> Issue:
    """E409 (spec 5 "System dynamics"): a value of the run is not a finite real number, from
    a division by zero, the logarithm of 0 or less, an exponential beyond the floats, or a
    negative number to a power that is not whole. ``name`` is the engine name of the
    component, when one is known; ``step`` is the step where the value first appears. When a
    stock had overshot further each step (``growth``), the step is the cause, not the
    expression (#805)."""
    ids = {
        measure["name"]: measure["measure"].split(".")[0] for measure in engine_input["measures"]
    }
    component = ids.get(name) if name is not None else None
    unit = engine_input["unit"]
    when = f"{_float(pass_.step * step):g} {unit}"
    where = f"{component!r}" if component else "a value"
    stop = f"The run of scenario {pass_.scenario!r} was stopped: "
    if growth is not None:
        step_text = step_in_words(pass_.step, unit)
        return Issue(
            code="E409",
            component=None,
            path=pointer("experiments", engine_input["experiment"], "time_step"),
            message=(
                f"{stop}the step is too long. At a step of {step_text} the values swung above "
                f"and below their balance, further each step, until {where} was not a finite "
                f"real number at time {when}."
            ),
            hint=in_steps(pass_.step, unit, share_for(growth)) + ".",
        )
    return Issue(
        code="E409",
        component=component,
        path="",
        message=(
            f"{stop}{where} is not a finite real number at time {when}, from a division by "
            "zero, the logarithm of 0 or less, an exponential beyond the largest number, or "
            "a negative number to a power that is not whole."
        ),
        hint="Guard the expression, for example with max(x, 1e-9) before ln, a division or "
        "a power. If the values swing from step to step, divide 'time_step' by 10 instead.",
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
            "3.15.0: products of sums nested about 20 levels, a chain of about 480 "
            "components that each need the next, or a sum of about 9,900 terms; the limits "
            "move with the Python version)."
        ),
        hint="Split the expression into auxiliaries, or shorten the chain of components.",
    )


def _series(engine_input: Mapping[str, Any], scenario: str, found: Recorder) -> list[Series]:
    times = found.times_s()
    return [
        Series(
            scenario,
            0,
            measure["measure"],
            measure["unit"],
            times,
            found.curve(column),
            found.statistics(column),
        )
        for column, measure in enumerate(engine_input["measures"])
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
