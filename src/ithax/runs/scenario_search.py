"""A search within each scenario (#254; M5-21; spec 2 "Simulation-based optimization",
"Scenarios").

An experiment with a ``search`` and no listed scenarios runs one search, as before. One that
lists scenarios runs the search once per scenario, in the listed order: the scenario's
``set`` becomes the values of its parameters, so the baseline of that search is the
scenario's setting, and the search varies its variables from there. Each search's runs go to
``engine/<scenario id>-search-<n>`` (and ``-select-``, ``-confirm-``), all with the
experiment's seed, so every scenario's confirmation draws the same replication numbers
(common random numbers across scenarios, as for any experiment).

The run's ``summary.json`` is the process layout of spec 1 over every scenario's best
confirmation: ``scenarios`` holds each scenario with its ``set`` (the scenario's values with
its best search values over them) and confirmed metrics, ``differences`` compares the
scenarios' bests on paired replications, and ``tables/`` holds every best confirmation's
tables with ``scenario`` set to the scenario's id. ``searches`` maps each scenario id to its
search object, in spec 2's layout.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pyarrow as pa

from ithax.engines.adapter import Progress, Results, Table
from ithax.model.issues import Issue
from ithax.model.model import Model, Scenario
from ithax.runs.live import CandidateProgress
from ithax.runs.search import (
    SCENARIO,
    Evaluate,
    SearchResult,
    run_search,
    search_of,
    search_summary,
)
from ithax.runs.summary import build_summary

__all__ = ["SearchRun", "run_experiment_search", "scenario_model"]


@dataclass(frozen=True)
class SearchRun:
    """A finished search run: the tables to write and ``summary.json``."""

    results: Results
    summary: dict[str, Any]


def scenario_model(model: Model, experiment_id: str, scenario: Scenario) -> Model:
    """The model with ``scenario``'s ``set`` as its parameters' values and experiment
    ``experiment_id`` running its search over the implicit ``default`` scenario."""
    parameters = {
        name: replace(parameter, value=scenario.set[name]) if name in scenario.set else parameter
        for name, parameter in model.parameters.items()
    }
    _, experiment, _ = search_of(model, experiment_id)
    changed = replace(experiment, scenarios=(Scenario(SCENARIO, {}),), default_scenario_added=True)
    experiments = tuple(changed if item is experiment else item for item in model.experiments)
    return replace(model, parameters=parameters, experiments=experiments)


def _share(
    report: Callable[[Progress], None], index: int, count: int, label: str
) -> Callable[[Progress], None]:
    """Maps one scenario's progress onto its share of the whole run."""

    def on_progress(progress: Progress) -> None:
        fraction = (index + progress.fraction) / count
        message = f"Scenario {label}: {progress.message}"
        if isinstance(progress, CandidateProgress) and progress.candidate is not None:
            candidate = replace(progress.candidate, scenario=label)
            report(CandidateProgress(fraction, message, candidate=candidate))
        else:
            report(Progress(fraction, message))

    return on_progress


def _relabel(table: Table, scenario_id: str) -> Table:
    index = table.schema.get_field_index("scenario")
    if index < 0:
        return table
    column = pa.array([scenario_id] * table.num_rows, table.schema.field(index).type)
    return table.set_column(index, "scenario", column)


def _combined_results(found: Sequence[tuple[Scenario, SearchResult]]) -> Results:
    names = list(dict.fromkeys(name for _, result in found for name in result.best_results.tables))
    tables = {
        name: pa.concat_tables(
            [
                _relabel(result.best_results.tables[name], scenario.id)
                for scenario, result in found
                if name in result.best_results.tables
            ]
        )
        for name in names
    }
    warnings = [issue for _, result in found for issue in result.best_results.warnings]
    return Results(tables, warnings)


def _combined_summary(
    model: Model,
    experiment_id: str,
    found: Sequence[tuple[Scenario, Model, SearchResult]],
    results: Results,
    warnings: Sequence[Issue],
) -> dict[str, Any]:
    _, experiment, search = search_of(model, experiment_id)
    scenarios = tuple(
        Scenario(
            scenario.id,
            {**scenario.set, **dict(zip(search.variables, result.best.values, strict=True))},
        )
        for scenario, _, result in found
    )
    best = replace(
        experiment,
        scenarios=scenarios,
        default_scenario_added=False,
        first_replication=search.replications,
        search=None,
    )
    experiments = tuple(best if item is experiment else item for item in model.experiments)
    summary = build_summary(
        replace(model, experiments=experiments), experiment_id, results, warnings
    )
    summary["searches"] = {
        scenario.id: search_summary(local, experiment_id, result)["search"]
        for scenario, local, result in found
    }
    return summary


def run_experiment_search(
    model: Model,
    experiment_id: str,
    workdir: Path,
    evaluate: Evaluate,
    on_progress: Callable[[Progress], None],
    warnings: Sequence[Issue] = (),
    stop: Callable[[], bool] = lambda: False,
) -> SearchRun | None:
    """Runs the search of experiment ``experiment_id``, once or once per listed scenario;
    ``None`` when cancelled. ``stop`` is asked while a Pareto front is found (#350)."""
    _, experiment, _ = search_of(model, experiment_id)
    if experiment.default_scenario_added:
        result = run_search(model, experiment_id, workdir, evaluate, on_progress, stop=stop)
        if result is None:
            return None
        return SearchRun(
            result.best_results, search_summary(model, experiment_id, result, warnings)
        )
    found: list[tuple[Scenario, Model, SearchResult]] = []
    count = len(experiment.scenarios)
    for index, scenario in enumerate(experiment.scenarios):
        local = scenario_model(model, experiment_id, scenario)
        report = _share(on_progress, index, count, scenario.id)
        result = run_search(
            local, experiment_id, workdir, evaluate, report, f"{scenario.id}-", stop
        )
        if result is None:
            return None
        found.append((scenario, local, result))
    results = _combined_results([(scenario, result) for scenario, _, result in found])
    return SearchRun(results, _combined_summary(model, experiment_id, found, results, warnings))
