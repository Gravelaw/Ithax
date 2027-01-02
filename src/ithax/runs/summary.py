"""Building ``summary.json`` from an adapter's ``Results`` (spec 1 "Run folder and results"
and "Division of labour"; AKS-102).

A process run's summary is, in this order: ``model`` (the model's name), ``experiment``,
``fidelity``, ``fidelity_label``, ``replications``, ``confidence``, ``scenarios`` keyed by
scenario id in the experiment's order, each ``{set, metrics}`` with every metric of the
``replications`` table as ``{mean, half_width, unit, n}``; ``differences``, the paired
scenario differences; and ``warnings``: the warnings given (the local run target gives the
load-time warnings W200 to W204, W206 to W209 and W213 to W216, then the adapter's
``validate`` warnings; AKS-103), then the adapter's ``collect`` warnings, then W210 from the
warm-up check (``ithax.runs.warmup``), which runs on the ``timeseries`` table of a plain
experiment.

The summary of a model solved once (its domain has no experiments) is ``model``, then the
adapter's ``solution``, then ``fidelity_label`` and ``warnings``; the manager computes no
statistics for it.

A table the adapter did not return is treated as empty: no metrics, or no warm-up check.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ithax.engines.adapter import Results, Table
from ithax.engines.run_tables import table_parts
from ithax.model.domain import domains
from ithax.model.hours import load_period
from ithax.model.issues import Issue
from ithax.model.model import Experiment, Model, ParameterValue
from ithax.model.units import Quantity, in_unit
from ithax.runs.statistics import across_replications, paired_differences
from ithax.runs.warmup import warmup_check, warmup_warning

__all__ = ["build_summary", "fidelity_label", "format_length"]

# Phase 1 time units above the second, largest first (their sizes: ``UNIT_SIZES``).
_LARGER_TIME_UNITS = ("d", "h", "min")


def _number(value: float) -> str:
    """A whole number without ``.0``, otherwise the shortest repr of the float."""
    return str(int(value)) if value == int(value) else repr(value)


def format_length(seconds: float) -> str:
    """A run length as a whole number in the largest Phase 1 time unit that gives one
    (``d``, ``h``, ``min``), and otherwise in seconds: 720000 s is "200 h"."""
    for symbol in _LARGER_TIME_UNITS:
        count = in_unit(seconds, symbol)
        if count is not None and count >= 1 and count.is_integer():
            return f"{int(count)} {symbol}"
    return f"{_number(seconds)} s"


def fidelity_label(
    fidelity: str,
    replications: int,
    length: float,
    confidence: float,
    *,
    method: str | None = None,
    deterministic: bool = False,
    finished: Sequence[int] | None = None,
) -> str:
    """The text the interface shows (spec 1 "Run folder and results"), such as "Standard:
    30 replications of 200 h, 95% confidence", or "Sketch (preview): 5 replications of
    200 h, 95% confidence" with the count a sketch ran (#253); ``length`` is in seconds.
    An engine's ``method`` follows the fidelity, and a deterministic run states only its
    length: "Standard: Euler, step 1/64 d, 200 d" (spec 5 "The method in the label"). A run
    stopped early states how many replications had ``finished`` in each scenario: "Standard,
    stopped early: 12 of 30 replications of 200 h, 95% confidence", the fewest and the most when
    they differ (#813)."""
    name = "Sketch (preview)" if fidelity == "sketch" else fidelity.capitalize()
    if finished is not None:
        name = f"{name}, stopped early"
    lead = f"{name}: {method}, " if method else f"{name}: "
    if deterministic:
        return f"{lead}{format_length(length)}"
    percent = f"{confidence * 100:g}"
    count = f"{replications:,} replications"
    if finished is not None:
        fewest, most = min(finished), max(finished)
        some = f"{most:,}" if fewest == most else f"{fewest:,} to {most:,}"
        count = f"{some} of {count}"
    return f"{lead}{count} of {format_length(length)}, {percent}% confidence"


def _fidelity(model: Model) -> str:
    fidelity = model.run.fidelity
    if not isinstance(fidelity, str):
        raise ValueError(f"fidelity {fidelity!r} is not text; the run should have been refused")
    return fidelity


def _si(value: ParameterValue) -> int | float:
    """A parameter value in SI units: a quantity as its SI magnitude."""
    return value.magnitude if isinstance(value, Quantity) else value


def _experiment(model: Model, experiment_id: str | None) -> tuple[int, Experiment]:
    for index, experiment in enumerate(model.experiments):
        if experiment.id == experiment_id:
            return index, experiment
    raise ValueError(f"the model has no experiment {experiment_id!r}")


def _finished(experiment: Experiment, replications: Table | None) -> dict[str, int]:
    """How many replications of each scenario ``replications`` holds."""
    counts = dict.fromkeys((scenario.id for scenario in experiment.scenarios), 0)
    if replications is not None:
        for row in replications.group_by(["scenario", "replication"]).aggregate([]).to_pylist():
            counts[row["scenario"]] += 1
    return counts


def build_summary(
    model: Model,
    experiment_id: str | None,
    results: Results,
    warnings: Sequence[Issue] = (),
    *,
    stopped_early: bool = False,
) -> dict[str, Any]:
    """The ``summary.json`` dict of a run of ``model``'s experiment ``experiment_id``.

    ``warnings`` are issues to list before the adapter's (its ``validate`` warnings). When
    ``results.solution`` is set (a model solved once), ``experiment_id`` is not used.
    An experiment the model does not have raises ``ValueError``. With ``stopped_early`` the
    results are of the replications that had finished (#813): ``partial`` counts them for each
    scenario, and a scenario with none is left out of the rest.
    """
    fidelity = _fidelity(model)
    if results.solution is not None:
        return {
            "model": model.meta.name,
            **results.solution,
            "fidelity_label": fidelity.capitalize(),
            "warnings": [issue.as_dict() for issue in (*warnings, *results.warnings)],
        }
    index, experiment = _experiment(model, experiment_id)
    confidence = experiment.confidence
    replications = results.tables.get("replications")
    finished = _finished(experiment, replications) if stopped_early else None
    scenarios = [s for s in experiment.scenarios if finished is None or finished[s.id] > 0]
    scenario_ids = [scenario.id for scenario in scenarios]
    metrics = (
        across_replications(replications, scenario_ids, confidence)
        if replications is not None
        else {scenario: {} for scenario in scenario_ids}
    )
    differences = (
        paired_differences(replications, scenario_ids, confidence)
        if replications is not None
        else []
    )
    issues = [*warnings, *results.warnings]
    # An agent population is meant to change, and a system dynamics run has no warm-up
    # (spec 5 "Experiments").
    domain = domains()[model.domain]
    settles = domain.experiments is not None and domain.experiments.settles
    periods = {each.id: load_period(model, each.set) for each in scenarios}
    if "timeseries" in results.tables and experiment.search is None and settles:
        parts = table_parts(results.tables, "timeseries")
        drifts = warmup_check(
            parts,
            experiment.warmup.magnitude,
            scenario_ids,
            length=experiment.length.magnitude,
            periods=periods,
        )
        warning = warmup_warning(drifts, index)
        if warning is not None:
            issues.append(warning)
    return {
        "model": model.meta.name,
        "experiment": experiment.id,
        "fidelity": fidelity,
        "fidelity_label": fidelity_label(
            fidelity,
            experiment.replications,
            experiment.length.magnitude,
            confidence,
            method=results.method,
            deterministic=domain.deterministic,
            finished=None if finished is None else list(finished.values()),
        ),
        "replications": experiment.replications,
        **({} if finished is None else {"partial": {"finished": finished}}),
        # A sketch's requested count beside the count it ran (#253).
        **(
            {"replications_requested": experiment.replications_requested}
            if experiment.replications_requested is not None
            else {}
        ),
        "confidence": confidence,
        # The run's length and warm-up in seconds, so a later estimate knows its pace was
        # taken at the same ones (#111).
        "length": experiment.length.magnitude,
        "warmup": experiment.warmup.magnitude,
        # Where the load comes and goes, the seconds after which it begins again (#1141).
        **({"load_period": max(periods.values())} if any(periods.values()) else {}),
        "scenarios": {
            scenario.id: {
                "set": {name: _si(value) for name, value in scenario.set.items()},
                "metrics": {
                    metric: item.as_dict() for metric, item in metrics[scenario.id].items()
                },
                # The stocks that fell below zero, and when (#818): only when one did.
                **(
                    {"below_zero": dict(below)}
                    if (below := results.below_zero.get(scenario.id))
                    else {}
                ),
            }
            for scenario in scenarios
        },
        "differences": [pair.as_dict() for pair in differences],
        "warnings": [issue.as_dict() for issue in issues],
    }
