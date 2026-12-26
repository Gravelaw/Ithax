"""The ``agent`` adapter: well-mixed populations on Mesa (spec 5 "Agent-based models").

Registered in ``pyproject.toml`` as entry point ``mesa`` in group ``ithax.engines``. Its
``capabilities()`` reports the model layer's ``agent`` catalogue, Mesa's licence
(Apache-2.0) and invocation (imported, ``in-process``;
``docs/decisions/2026-12-06-mesa-dependency.md``).

- ``translate`` writes ``input.json``: each scenario's populations and transitions, every
  rate in SI units with that scenario's parameter values, and the run's steps.
- ``run`` runs each scenario and replication in this process, or with more ``workers`` in
  processes of their own (``ithax.engines.pool``): it builds one ``WellMixed``
  Mesa model per scenario and replication, its generator
  from ``<seed>:<replication>:@agents`` (``ithax.model.streams.agent_generator``), steps it
  and counts each population's states at every step, of which the curve keeps those every
  ``record_interval`` (``ithax.engines.stepped``, #808); ``cancel`` is
  asked before the build and each step, and within a step. Then it writes the
  ``replications`` and ``timeseries`` tables (``ithax.engines.stepped``), whose statistics start
  at ``warmup``, and what halving the step moves (``step_check``); nothing when cancelled.
- ``collect`` reads both tables, and gives W212 when a key number moved.

Replications are numbered from the experiment's ``first_replication``, as in spec 1.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from fractions import Fraction
from functools import lru_cache, partial
from importlib import import_module, metadata
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ithax.engines.adapter import CancelToken, Capabilities, Progress, Results, Table
from ithax.engines.pool import Cancelled, KeepsWorkers, Task
from ithax.engines.run_tables import read_run_table
from ithax.engines.stepped import (
    REPLICATIONS_SCHEMA,
    TIMESERIES_SCHEMA,
    Recorder,
    Series,
    replications_table,
    timeseries_table,
)
from ithax.engines.system_dynamics.step_check import Moved, as_record, step_issue
from ithax.files import atomic_write, atomic_write_with, remove
from ithax.model.catalogue import AGENT_TYPES
from ithax.model.exact import to_float
from ithax.model.issues import Issue
from ithax.model.model import Component, Model, ParamRef, Scenario
from ithax.model.steps import step_in_words, step_unit
from ithax.model.streams import agent_generator
from ithax.model.units import UNIT_SIZES, Quantity
from ithax.strict_json import encode_json, read_json_object_file

if TYPE_CHECKING:
    from ithax.engines.agent.wellmixed import Population, Transition

__all__ = ["INPUT_FILE", "MesaAdapter"]

INPUT_FILE = "input.json"
STEP_FILE = Path("output") / "step_check.json"
REPLICATIONS_FILE = Path("output") / "replications.parquet"
TIMESERIES_FILE = Path("output") / "timeseries.parquet"
#: What a process that runs replications imports before the first.
WORKER_MODULES = ("ithax.engines.agent.wellmixed",)

#: The most agents the processes of one run hold together, set when each agent took about 300
#: bytes (as an array it takes far less): a larger population runs its replications in fewer
#: processes, as few as one (review of #1038).
MAX_AGENTS_AT_ONCE = 1_000_000


class MesaAdapter(KeepsWorkers):
    """The Mesa adapter for the ``agent`` domain."""

    name: str = "mesa"
    version: str = metadata.version("mesa")

    def capabilities(self) -> Capabilities:
        """The ``agent`` domain and its two types, no special hardware, parallel replications,
        Apache-2.0, imported into the process."""
        return Capabilities(
            domains=("agent",),
            component_types=AGENT_TYPES,
            hardware=(),
            parallel_modes=("replications",),
            licence="Apache-2.0",
            invocation="in-process",
            distribution="mesa",
        )

    def validate(self, model: Model) -> list[Issue]:
        """Checks beyond the common ones (codes E300 to E399): none."""
        return []

    def at_most(self, model: Model) -> int:
        """How many replications run at once at most (``FewerAtOnce``)."""
        counts = [item.settings["count"] for item in model.components if item.type == "population"]
        return _at_most(sum(int(count) for count in counts if isinstance(count, int | float)))

    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None:
        """Writes ``input.json`` for experiment ``experiment_id``."""
        index, experiment = next(
            (index, item)
            for index, item in enumerate(model.experiments)
            if item.id == experiment_id
        )
        grid = experiment.grid
        if grid is None:
            raise ValueError("an agent experiment needs its time grid")
        engine_input = {
            "experiment": index,
            "seed": experiment.seed,
            "first_replication": experiment.first_replication,
            "replications": experiment.replications,
            "step_s": _float(grid.time_step),
            "steps": int(grid.length / grid.time_step),
            "record_every": int(grid.record_interval / grid.time_step),
            "step_exact_s": [grid.time_step.numerator, grid.time_step.denominator],
            "method": _method(grid.time_step),
            "warmup_steps": math.ceil(grid.warmup / grid.time_step),
            "scenarios": [_scenario(model, scenario) for scenario in experiment.scenarios],
        }
        workdir.mkdir(parents=True, exist_ok=True)
        atomic_write(workdir / INPUT_FILE, encode_json(engine_input))

    def run(
        self,
        workdir: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> None:
        """Runs every scenario and replication, then writes the two tables; nothing when
        cancelled."""
        engine_input = read_json_object_file(workdir / INPUT_FILE)
        for output in (REPLICATIONS_FILE, TIMESERIES_FILE, STEP_FILE):
            remove(workdir / output)
        scenarios = engine_input["scenarios"]
        first, count = engine_input["first_replication"], engine_input["replications"]
        tasks = [(at, rep) for at in range(len(scenarios)) for rep in range(first, first + count)]
        found: dict[Task, list[Series]] = {}

        def begin() -> None:
            scenario = scenarios[0]["id"]
            on_progress(Progress(0.0, f"Scenario {scenario}, replication 0 of {len(tasks):,}"))

        def record(task: Task, series: list[Series]) -> None:
            found[task] = series
            scenario = scenarios[task[0]]["id"]
            message = f"Scenario {scenario}, replication {len(found):,} of {len(tasks):,}"
            on_progress(Progress(len(found) / len(tasks), message))

        # Loaded here, so the first replication's time does not hold Mesa's import (#739).
        import_module(WORKER_MODULES[0])
        moves: list[Moved] = []
        for scenario in scenarios:  # before the replications, so the run ends with the last one
            moved = _step_check(engine_input, scenario, cancel)
            if moved is None:
                return
            moves += moved
        agents = sum(population["count"] for population in scenarios[0]["populations"])
        at_once = min(workers, _at_most(agents))
        if at_once == 1:
            begin()
            for task in tasks:
                one = run_pair(engine_input, task, cancel.is_set)
                if one is None:
                    return
                record(task, one)
        else:
            with self.replication_workers(at_once, len(tasks), WORKER_MODULES) as processes:
                if not processes.run(run_task, workdir, tasks, begin, record, cancel):
                    return
        # In scenario and replication order, whichever ended first.
        series = [one for task in tasks for one in found[task]]
        for table, path in (
            (timeseries_table(series), TIMESERIES_FILE),
            (replications_table(series), REPLICATIONS_FILE),
        ):
            (workdir / path).parent.mkdir(parents=True, exist_ok=True)
            atomic_write_with(workdir / path, partial(_write_parquet, table))
        from ithax.engines.agent.step_check import TOLERANCE

        checks = as_record(engine_input["experiment"], moves, None, None, tolerance=TOLERANCE)
        atomic_write(workdir / STEP_FILE, encode_json(checks))

    def collect(self, workdir: Path) -> Results:
        """The two tables ``run`` wrote, W212 when halving the step moves a key number, and the
        method; ``FileNotFoundError`` when ``run`` did not finish."""
        replications = read_run_table(workdir / REPLICATIONS_FILE, REPLICATIONS_SCHEMA)
        timeseries = read_run_table(workdir / TIMESERIES_FILE, TIMESERIES_SCHEMA)
        engine_input = read_json_object_file(workdir / INPUT_FILE)
        method = engine_input["method"]
        step = Fraction(*engine_input["step_exact_s"])
        unit = step_unit(step)
        shown = f"step {step_in_words(step / UNIT_SIZES[unit], unit)}, with chance left out"
        issue = step_issue(
            read_json_object_file(workdir / STEP_FILE), step / UNIT_SIZES[unit], unit, shown
        )
        tables = {"replications": replications, "timeseries": timeseries}
        return Results(tables=tables, warnings=[] if issue is None else [issue], method=method)


def _at_most(agents: int) -> int:
    """How many processes of ``agents`` each ``MAX_AGENTS_AT_ONCE`` leaves room for."""
    return max(1, MAX_AGENTS_AT_ONCE // max(1, agents))


def _scenario(model: Model, scenario: Scenario) -> dict[str, Any]:
    populations = [item for item in model.components if item.type == "population"]
    transitions = [item for item in model.components if item.type == "transition"]
    return {
        "id": scenario.id,
        "populations": [
            {
                "id": item.id,
                "count": item.settings["count"],
                "states": list(item.settings["states"]),  # type: ignore[arg-type]
                "initial": dict(item.settings["initial"]),  # type: ignore[arg-type]
            }
            for item in populations
        ],
        "transitions": [_transition(model, scenario, item) for item in transitions],
    }


def _transition(model: Model, scenario: Scenario, item: Component) -> dict[str, Any]:
    rate = item.settings["rate"]
    if isinstance(rate, ParamRef):
        parameter = model.parameters[rate.parameter]
        rate = scenario.set.get(rate.parameter, parameter.value)
    if not isinstance(rate, Quantity):
        raise ValueError(f"the rate of {item.id!r} is not a rate quantity")
    return {
        "population": item.settings["population"],
        "from": item.settings["from"],
        "to": item.settings["to"],
        "rate_per_s": rate.magnitude,
        "contact": item.settings.get("contact"),
    }


@lru_cache(maxsize=1)
def _input(workdir: Path) -> dict[str, Any]:
    """In a worker process: the engine input, read once for all its pairs. A folder's input does
    not change while a process lives: a search has a folder for each setting."""
    return read_json_object_file(workdir / INPUT_FILE)


def run_task(workdir: Path, task: Task, cancelled: Cancelled) -> list[Series] | None:
    """One pair in a worker process."""
    return run_pair(_input(workdir), task, cancelled)


def run_pair(
    engine_input: Mapping[str, Any], task: Task, cancelled: Cancelled
) -> list[Series] | None:
    """One replication of one scenario; ``None`` when it was cancelled."""
    scenario, replication = engine_input["scenarios"][task[0]], task[1]
    found = _replication(engine_input, scenario, replication, cancelled)
    return None if found is None else _series(scenario, replication, found)


def _parts(scenario: Mapping[str, Any]) -> tuple[list[Population], list[Transition]]:
    from ithax.engines.agent.wellmixed import Population, Transition

    return (
        [
            Population(item["id"], item["count"], tuple(item["states"]), item["initial"])
            for item in scenario["populations"]
        ],
        [
            Transition(
                item["population"], item["from"], item["to"], item["rate_per_s"], item["contact"]
            )
            for item in scenario["transitions"]
        ],
    )


def _step_check(
    engine_input: Mapping[str, Any], scenario: Mapping[str, Any], cancel: CancelToken
) -> list[Moved] | None:
    from ithax.engines.agent.step_check import checked

    return checked(
        scenario["id"],
        *_parts(scenario),
        Fraction(*engine_input["step_exact_s"]),
        engine_input["steps"],
        engine_input["warmup_steps"],
        agent_generator(engine_input["seed"], engine_input["first_replication"]),
        cancel,
    )


def _replication(
    engine_input: Mapping[str, Any],
    scenario: Mapping[str, Any],
    replication: int,
    cancelled: Cancelled,
) -> Recorder | None:
    # Mesa is imported where it runs, not with the adapter at every service start (#658).
    from ithax.engines.agent import wellmixed

    try:
        model = wellmixed.WellMixed(
            *_parts(scenario),
            engine_input["step_s"],
            agent_generator(engine_input["seed"], replication),
            cancelled,
        )
    except wellmixed.Cancelled:
        return None
    try:
        return wellmixed.recorded(
            model,
            Fraction(*engine_input["step_exact_s"]),
            engine_input["record_every"],
            engine_input["steps"],
            engine_input["warmup_steps"],
        )
    finally:
        del model.people  # Mesa keeps a model in a reference cycle, so it is freed late


def _method(step: Fraction) -> str:
    """The method in the label (spec 5): the step, and what the range beside it leaves out."""
    unit = step_unit(step)
    words = step_in_words(step / UNIT_SIZES[unit], unit)
    return f"step {words} (the range covers chance, not the step)"


def _series(scenario: Mapping[str, Any], replication: int, found: Recorder) -> list[Series]:
    times = found.times_s()
    measures = [
        f"{population['id']}.{state}"
        for population in scenario["populations"]
        for state in population["states"]
    ]
    return [
        Series(
            scenario["id"],
            replication,
            measure,
            "1",
            times,
            found.curve(column),
            found.statistics(column),
        )
        for column, measure in enumerate(measures)
    ]


def _write_parquet(table: Table, target: Path) -> None:
    import pyarrow.parquet as pq

    pq.write_table(table, target)


def _float(value: int | float | Fraction) -> float:
    converted = to_float(value)
    if converted is None:
        raise ValueError(f"{value} is beyond the largest float")
    return converted
