"""Part B of the meaning pass: experiments and searches (E170, E171) and metric names
(E174, E123).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from types import MappingProxyType

from ithax.model.catalogue import (
    MEASURE_KINDS,
    MeasureKind,
    component_metrics,
)
from ithax.model.domain import domains
from ithax.model.issues import Issue
from ithax.model.model import (
    Component,
    Experiment,
    Model,
    Search,
)
from ithax.model.units import Dimension, Quantity
from ithax.model.validation._common import (
    Segment,
    _first_by_id,
    _issue,
    _listed,
    _number_text,
    _quantity_text,
    _quote,
    _time_text,
    _words,
)


def experiment_issues(model: Model) -> list[Issue]:
    """Spec 1 "Experiments".

    - E170: ``length`` not above 0 s, ``warmup`` below 0 s or not less than ``length``,
      ``replications`` below 2, ``confidence`` outside (0, 1), ``record_interval`` not
      above 0 s, a search ``budget`` below 1 or search ``replications`` below 2, a search
      ``indifference_zone`` not above 0 or of another kind than its objective's metric
      (format 0.6, #108).
    - E171: ``search.objective``, or an id in ``search.objectives`` (format 0.10, #350),
      that is not the id of an objective in ``objectives``; a
      search variable that is a parameter without both ``min`` and ``max``; a search with
      no variables (none listed, or no parameter with both ``min`` and ``max``); a search
      variable named a second time (at the repeat). A search in an experiment that lists
      scenarios is no longer E171: it runs within each scenario (#254).
    - E150: a search variable that is not a parameter (a reference to an unknown
      parameter).
    """
    issues: list[Issue] = []
    objectives = [objective.id for objective in model.objectives]
    for index, experiment in enumerate(model.experiments):
        issues += _experiment_values(index, experiment, model.domain)
        issues += _step_issues(index, experiment, model.domain)
        search = experiment.search
        if search is None:
            continue
        name = _quote(experiment.id)
        search_at = ("experiments", index, "search")
        issues += _zone_issues(model, search, search_at, name)
        named = (
            [
                (("objectives", n), f"Objective {n + 1} in the 'objectives'", item)
                for n, item in enumerate(search.objectives)
            ]
            if search.objectives
            else [(("objective",), "The 'objective'", search.objective)]
        )
        for where, what, item in named:
            if item in objectives:
                continue
            issues.append(
                _issue(
                    "E171",
                    (*search_at, *where),
                    f"{what} of the search of experiment {name} is "
                    f"{_quote(item)}, which is not the id of an objective in "
                    "'objectives'.",
                    f"Name one of the objectives{_listed(objectives)}."
                    if objectives
                    else "Add an objective to 'objectives' and name its id here.",
                )
            )
        if not search.variables:
            issues.append(
                _issue(
                    "E171",
                    (*search_at, "variables"),
                    f"The search of experiment {name} has no parameters to vary: its "
                    "'variables' is empty, or, when it lists none, no parameter has both a "
                    "'min' and a 'max'.",
                    "Give a parameter a 'min' and a 'max', and list it in 'variables'.",
                )
            )
        for number, variable in enumerate(search.variables):
            parameter = model.parameters.get(variable)
            opening = (
                f"Variable {number + 1} in the 'variables' of the search of experiment {name} "
                f"is {_quote(variable)}"
            )
            first = search.variables.index(variable)
            if first < number:
                issues.append(
                    _issue(
                        "E171",
                        (*search_at, "variables", number),
                        f"{opening}, which variable {first + 1} already names; the search "
                        "varies each parameter once.",
                        f"Remove the repeated {_quote(variable)} from 'variables'.",
                    )
                )
            elif parameter is None:
                issues.append(
                    _issue(
                        "E150",
                        (*search_at, "variables", number),
                        f"{opening}, which is not a parameter.",
                        f"Add a parameter {_quote(variable)} to 'parameters', or correct the name.",
                    )
                )
            elif parameter.min is None or parameter.max is None:
                issues.append(
                    _issue(
                        "E171",
                        (*search_at, "variables", number),
                        f"{opening}, a parameter without both a 'min' and a 'max'; the search "
                        "varies each variable between the two.",
                        f"Give {_quote(variable)} a 'min' and a 'max', or remove it from "
                        "'variables'.",
                    )
                )
    return issues


def _zone_issues(model: Model, search: Search, at: tuple[Segment, ...], name: str) -> list[Issue]:
    """E170 for a search's ``indifference_zone`` (#108): it must be above 0, and of the
    kind the objective's metric is measured in, as a constraint's ``value`` is."""
    zone = search.indifference_zone
    if zone is None:
        return []
    path = (*at, "indifference_zone")
    owner = f"The 'indifference_zone' of the search of experiment {name}"
    magnitude = zone.magnitude if isinstance(zone, Quantity) else zone
    if not magnitude > 0:
        return [
            _issue(
                "E170",
                path,
                f"{owner} is {_constraint_value_text(zone)}; it must be above 0.",
                "Give the smallest difference in the objective worth telling apart, above 0.",
            )
        ]
    metric = next((o.metric for o in model.objectives if o.id == search.objective), None)
    kind = None if metric is None else MEASURE_KINDS.get(metric.partition(".")[2])
    if kind is None or _value_fits(zone, kind):
        return []
    return [
        _issue(
            "E170",
            path,
            f"{owner} is {_constraint_value_text(zone)}, but the objective's metric "
            f"{_quote(metric or '')} {_MEASURED[kind]}.",
            _KIND_HINT[kind],
        )
    ]


@dataclass(frozen=True)
class CompareTimes:
    """An experiment's times as its checks compare them (``compared_times``)."""

    length: Fraction | float
    warmup: Fraction | float
    record_interval: Fraction | float
    time_step: Fraction | float | None


def compared_times(experiment: Experiment) -> CompareTimes:
    """The times every check of an experiment compares (review of PR #456): a stepped
    experiment's are its grid's, exactly as written (spec 5 "Experiments": "every check
    below is exact, on the written decimals"); any other experiment's, or a stepped one
    whose times did not all read exactly (an issue says so), are the floats in seconds."""
    grid = experiment.grid
    if grid is not None:
        return CompareTimes(grid.length, grid.warmup, grid.record_interval, grid.time_step)
    step = experiment.time_step
    return CompareTimes(
        experiment.length.magnitude,
        experiment.warmup.magnitude,
        experiment.record_interval.magnitude,
        None if step is None else step.magnitude,
    )


def _step_issues(index: int, experiment: Experiment, domain: str) -> list[Issue]:
    """A stepped experiment's grid (spec 5 "Experiments"; #437), compared exactly as
    written (``Experiment.grid``):

    - E170: ``time_step`` not above 0 s;
    - E407: ``length`` not a whole multiple of ``time_step``;
    - E401: ``record_interval`` not a whole multiple of ``time_step``, or not dividing
      ``length``; in ``agent``, a ``warmup`` not a whole multiple of ``record_interval``.

    Each later check waits for the one before it, since it would only repeat it.
    """
    step = experiment.time_step
    exact = compared_times(experiment).time_step
    if not domains()[domain].stepped or step is None or exact is None:
        return []
    at = ("experiments", index)
    name = _quote(experiment.id)
    if exact <= 0:
        return [
            _issue(
                "E170",
                (*at, "time_step"),
                f"The 'time_step' of experiment {name} is {_time_text(step.magnitude)}; it "
                "must be above 0 s.",
                "Use a time step above 0 s.",
            )
        ]
    return _grid_issues(at, experiment, domain)


def _grid_issues(at: tuple[Segment, ...], experiment: Experiment, domain: str) -> list[Issue]:
    """E407 and E401 for a stepped experiment whose ``time_step`` is above 0 s."""
    grid, step = experiment.grid, experiment.time_step
    if grid is None or step is None or grid.length <= 0:
        return []
    name = _quote(experiment.id)
    step_text = f"its 'time_step', {_time_text(step.magnitude)}"
    if (grid.length / grid.time_step).denominator != 1:
        return [
            _issue(
                "E407",
                (*at, "length"),
                f"The 'length' of experiment {name}, "
                f"{_time_text(experiment.length.magnitude)}, is not a whole number of steps "
                f"of {step_text}.",
                "Use a 'length' that is a whole multiple of 'time_step', or a 'time_step' "
                "that divides it.",
            )
        ]
    interval = f"its 'record_interval', {_time_text(experiment.record_interval.magnitude)}"
    if (grid.record_interval / grid.time_step).denominator != 1 or grid.record_interval <= 0:
        problem = f"{interval}, is not a whole number of steps of {step_text}"
    elif (grid.length / grid.record_interval).denominator != 1:
        problem = (
            f"{interval}, does not divide its 'length', {_time_text(experiment.length.magnitude)}"
        )
    else:
        return _warmup_issues(at, experiment, domain)
    return [
        _issue(
            "E401",
            (*at, "record_interval"),
            f"In experiment {name}, {problem}, so the last sample would not fall at the end "
            "of the run.",
            "Use a 'record_interval' that is a whole number of time steps and divides "
            "'length', or leave it out for the default.",
        )
    ]


def _warmup_issues(at: tuple[Segment, ...], experiment: Experiment, domain: str) -> list[Issue]:
    """E401 for an agent ``warmup`` that is not a whole number of recording intervals."""
    grid = experiment.grid
    if domain != "agent" or grid is None or (grid.warmup / grid.record_interval).denominator == 1:
        return []
    name = _quote(experiment.id)
    return [
        _issue(
            "E401",
            (*at, "warmup"),
            f"The 'warmup' of experiment {name}, {_time_text(experiment.warmup.magnitude)}, "
            "is not a whole number of its 'record_interval', "
            f"{_time_text(experiment.record_interval.magnitude)}, so the statistics would "
            "start between two samples.",
            "Use a 'warmup' that is a whole multiple of 'record_interval'.",
        )
    ]


def _experiment_values(index: int, experiment: Experiment, domain: str) -> list[Issue]:
    """E170 for the values of one experiment and of its search. A deterministic domain's
    run has one replication (spec 5), so its ``replications`` is not checked."""
    issues: list[Issue] = []
    at = ("experiments", index)
    name = _quote(experiment.id)

    def e170(key: str, text: str, hint: str, *, search: bool = False) -> None:
        path = (*at, "search", key) if search else (*at, key)
        owner = f"the search of experiment {name}" if search else f"experiment {name}"
        issues.append(_issue("E170", path, f"The '{key}' of {owner} {text}.", hint))

    times = compared_times(experiment)
    length, warmup = times.length, times.warmup
    if length <= 0:
        e170(
            "length",
            f"is {_time_text(experiment.length.magnitude)}; it must be above 0 s",
            "Use a length above 0 s.",
        )
    elif warmup < 0:
        e170(
            "warmup",
            f"is {_time_text(experiment.warmup.magnitude)}; it must be at least 0 s",
            "Use a warm-up of 0 s or more.",
        )
    elif warmup >= length:
        e170(
            "warmup",
            f"is {_time_text(experiment.warmup.magnitude)}, which is not less than its "
            f"'length', {_time_text(experiment.length.magnitude)}; no time would be "
            "observed after the warm-up",
            "Shorten 'warmup', or lengthen 'length'.",
        )
    if length > 0 and times.record_interval <= 0:
        e170(
            "record_interval",
            f"is {_time_text(experiment.record_interval.magnitude)}; it must be above 0 s",
            "Use a recording interval above 0 s, or leave it out (default: 'length' / 200).",
        )
    if experiment.replications < 2 and not domains()[domain].deterministic:
        e170(
            "replications",
            f"is {_number_text(experiment.replications)}; it must be at least 2, so that "
            "a confidence interval can be given",
            "Use at least 2 replications; the default is 30.",
        )
    if not 0 < experiment.confidence < 1:
        e170(
            "confidence",
            f"is {_number_text(experiment.confidence)}; it must lie between 0 and 1, both excluded",
            "Use a level such as 0.95, the default.",
        )
    search = experiment.search
    if search is None:
        return issues
    if search.budget < 1:
        e170(
            "budget",
            f"is {_number_text(search.budget)}; it must be at least 1 candidate",
            "Use a budget of at least 1; the default is 50.",
            search=True,
        )
    if search.replications < 2:
        e170(
            "replications",
            f"is {_number_text(search.replications)}; it must be at least 2",
            "Use at least 2 replications per candidate; the default is 10.",
            search=True,
        )
    return issues


def metric_issues(model: Model) -> list[Issue]:
    """Spec 1 "Metric names": ``<component id>.<measure>``, or ``model.<measure>`` for the
    whole model, where the measure is one spec 2 "Statistic definitions" defines for the
    component's type (``MEASURE_KINDS``).

    - E174: an objective's or constraint's ``metric`` that is not such a name: no dot, an
      unknown component, or a measure its type does not report.
    - E123: a constraint's ``value`` of the wrong kind: a time quantity is needed for a
      metric measured in time, a rate quantity (format 0.3, #77) or a plain number of items
      per second for a rate such as throughput, and a plain number for any other.
    """
    issues: list[Issue] = []
    by_id = _first_by_id(model.components)
    for index, objective in enumerate(model.objectives):
        problem = _metric_problem(objective.metric, by_id, model.domain)
        if problem is not None:
            issues.append(
                _metric_issue(
                    ("objectives", index),
                    "objective",
                    objective.id,
                    objective.metric,
                    problem,
                    model.domain,
                )
            )
    for index, constraint in enumerate(model.constraints):
        problem = _metric_problem(constraint.metric, by_id, model.domain)
        if problem is not None:
            issues.append(
                _metric_issue(
                    ("constraints", index),
                    "constraint",
                    constraint.id,
                    constraint.metric,
                    problem,
                    model.domain,
                )
            )
            continue
        kind = _measure_kind(constraint.metric.partition(".")[2], model.domain)
        if kind is None or _value_fits(constraint.value, kind):
            continue
        issues.append(
            _issue(
                "E123",
                ("constraints", index, "value"),
                f"The 'value' of constraint {_quote(constraint.id)} is "
                f"{_constraint_value_text(constraint.value)}, but {_quote(constraint.metric)} "
                f"{_MEASURED[kind]}.",
                _KIND_HINT[kind],
            )
        )
    return issues


# What each kind of metric is measured in, and the hint for a value of another kind (#77:
# a rate takes a rate quantity, from format 0.3, or a plain number of items per second).
_MEASURED: Mapping[MeasureKind, str] = MappingProxyType(
    {
        MeasureKind.TIME: "is measured in time, so a time such as '5 min' is expected",
        MeasureKind.RATE: "is a rate, so a rate such as '30 1/h' or a plain number of items "
        "per second is expected",
        MeasureKind.NUMBER: "is a plain number, so a plain number is expected",
    }
)


_KIND_HINT: Mapping[MeasureKind, str] = MappingProxyType(
    {
        MeasureKind.TIME: "Write a time with its unit, as in '5 min'.",
        MeasureKind.RATE: "Write a rate with its unit, as in '30 1/h', or a plain number of "
        "items per second.",
        MeasureKind.NUMBER: "Write a plain number with no unit.",
    }
)


def _value_fits(value: int | float | Quantity, kind: MeasureKind) -> bool:
    """A time quantity for a time, a rate quantity or a plain number for a rate, a plain
    number for any other metric (spec 1 "Metric names")."""
    if isinstance(value, Quantity):
        return (value.dimension, kind) in {
            (Dimension.TIME, MeasureKind.TIME),
            (Dimension.RATE, MeasureKind.RATE),
        }
    return kind is not MeasureKind.TIME


def _constraint_value_text(value: int | float | Quantity) -> str:
    if not isinstance(value, Quantity):
        return f"the plain number {_number_text(value)}"
    kind = "a rate" if value.dimension is Dimension.RATE else "a time"
    return f"{kind}, {_quantity_text(value.magnitude, value.dimension)}"


def _measure_kind(measure: str, domain: str) -> MeasureKind | None:
    """What a measure is measured in: spec 2's table for ``process``; in a stepped domain
    (spec 5 "Statistic definitions") a ``time_of_max`` is a time and every other statistic
    a plain number, a flow's per ``time_unit`` (#437). ``None`` when it is not known: a measure
    of an extension's domain (#604)."""
    if domains()[domain].stepped:
        return MeasureKind.TIME if measure.endswith(".time_of_max") else MeasureKind.NUMBER
    return MEASURE_KINDS.get(measure)


def _metric_problem(metric: str, by_id: Mapping[str, Component], domain: str) -> str | None:
    """Why ``metric`` is not a metric name of a model of ``domain``, or ``None`` when it is
    one. ``model.<measure>`` is spec 2's, so ``process`` only (review of PR #456)."""
    prefix, dot, measure = metric.partition(".")
    if not dot or not prefix or not measure:
        return (
            "which is not a metric name: a metric is written as a component id, a dot and a "
            "measure, as in 'till.wait.mean'"
        )
    whole = domains()[domain].model_measures
    if prefix == "model" and whole:
        if measure in whole:
            return None
        return f"but the whole model reports only {_words(['model.' + m for m in whole])}"
    component = by_id.get(prefix)
    if component is None:
        return f"but no component has the id {_quote(prefix)}"
    metrics = component_metrics(
        domains()[domain].component_types[component.type], component.settings
    )
    if measure in metrics:
        return None
    if not metrics:
        return f"but {_quote(prefix)} is a {component.type}, which reports no metrics"
    return (
        f"but {_quote(prefix)} is a {component.type}, which reports only "
        f"{_words([f'{prefix}.{m}' for m in metrics])}"
    )


def _metric_issue(
    at: tuple[Segment, ...], noun: str, identifier: str, metric: str, problem: str, domain: str
) -> Issue:
    return _issue(
        "E174",
        (*at, "metric"),
        f"The 'metric' of {noun} {_quote(identifier)} is {_quote(metric)}, {problem}.",
        "Name a metric that spec 5 'Statistic definitions' defines for that component's "
        "type, such as '<stock>.value.final' or '<population>.<state>.mean'."
        if domains()[domain].stepped
        else "Name a metric that spec 2 'Statistic definitions' defines for that component's "
        "type, such as '<server>.wait.mean' or '<sink>.throughput'.",
    )


def metric_problem(model: Model, metric: str) -> str | None:
    """Why ``metric`` is not a metric of ``model``, or ``None`` when it is one (for a
    chain's links, #443)."""
    return _metric_problem(metric, _first_by_id(model.components), model.domain)


def metric_kind(model: Model, metric: str) -> MeasureKind | None:
    """What a metric of ``model`` that ``metric_problem`` accepts is measured in."""
    return _measure_kind(metric.partition(".")[2], model.domain)
