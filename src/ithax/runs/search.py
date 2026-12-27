"""The simulation-based search (spec 2 "Simulation-based optimization"; spec 1 "Experiments";
AKS-109, following ``docs/research/spec-2-simulation-based-optimization.md``, AKS-132).

Optuna is a search driver inside the experiment manager, not an adapter (spec 2). The search
never runs a model itself: each candidate evaluation is one ``translate``, ``run`` and
``collect`` of the model's adapter in its own subfolder of ``engine/`` (spec 1 "Division of
labour"), done by the ``evaluate`` function the caller gives (in-process for
``run_experiment``, through a spawned worker for the local target).

- **Variables** are the parameters ``search.variables`` names, each between its ``min`` and
  ``max``.
- **Candidates.** A candidate is one value per variable. It is run as the experiment with
  one scenario, ``default``, whose ``set`` holds the candidate's values, the experiment's
  seed (common random numbers: the stream key holds no candidate), and
  ``search.replications`` replications at the search stage. The baseline, every variable at
  its parameter's ``value``, is always the first candidate.
- **Exhaustive or Optuna.** When every variable is an ``integer`` parameter and the number
  of combinations is at most ``budget``, every combination is run, the baseline first and
  the others in order (the first variable slowest). Otherwise Optuna's TPE sampler proposes
  candidates by the recipe of the research note: logging at ``WARNING``; the sampler seed is
  the first draw ``integers(0, 2**32)`` of the stream ``<seed>:0:optimizer``
  (``ithax.model.streams.optimizer_generator``); ``TPESampler(seed=...)`` with every other
  argument at its default; an in-memory study in the objective's direction; the baseline
  enqueued as trial 0; ask and tell one trial at a time; ``suggest_int`` for an ``integer``
  variable, on its offset from ``min`` (``_Codec``; review of PR #405), ``suggest_float``
  for a ``number`` and for a ``quantity`` (in seconds), in
  ``variables`` order; one ``Trial.set_constraint`` per constraint, ``value - mean`` for
  ``>=`` and ``mean - value`` for ``<=`` (feasible at 0 or less), ``math.inf`` when the mean
  is undefined; the objective's mean told, or ``TrialState.FAIL`` when it is undefined. A
  suggestion already evaluated is not run again: the trial is told the stored results and
  does not count against ``budget``. Asking stops when ``budget`` distinct candidates, the
  baseline included, have been evaluated, or after ``ASK_LIMIT_FACTOR`` x ``budget`` asks.
- **Feasible** means the objective's mean is defined and every constraint of the model's
  ``constraints`` holds on the means (a constraint on an undefined mean does not).
- **Confirmation.** The baseline, then the best ``CONFIRM_GROUP`` candidates other than the
  baseline by search-stage mean objective among those feasible at the search stage (ties by
  candidate order), are run again with the experiment's ``replications``; feasibility is
  judged again on the confirmed means. When none of a group is feasible on confirmation, the
  next group is confirmed, until one is or none remain. The confirmation replications are
  numbered from ``search.replications`` (owner decision 2026-11-07, item 6; #79): they draw
  streams the search stage never used, and every confirmation draws the same ones (common
  random numbers). Each evaluation records its stage, folder, seed and replication range,
  listed in the summary as the candidate's ``evaluations``.
- **Best.** The confirmed feasible candidate, baseline included, with the best confirmed mean
  objective (ties by candidate order); ``status`` ``feasible``. When no confirmed candidate is
  feasible, the baseline, with ``status`` ``infeasible``. ``separated`` says whether the paired
  difference of the objective between the best and the confirmed feasible runner-up (same
  replication numbers, at the experiment's ``confidence``) excludes zero; ``False`` with no
  runner-up.

- **Several objectives** (#350, #401): the exhaustive path as above; otherwise pymoo's
  NSGA-II (``pareto.NsgaII``, ``method`` ``pymoo``) in place of TPE, asked a population at a
  time, with the same seed, the baseline first, stopping as TPE does; the front is then
  confirmed and found by ``ithax.runs.pareto``.

Optuna's and pymoo's sequences repeat on the same Optuna or pymoo and numpy versions only
(research note), so ``optimizer_record`` names the method and its library's version for the
manifest.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from fractions import Fraction
from pathlib import Path
from typing import Any, Literal

import optuna
import pymoo
from optuna.trial import Trial, TrialState

from ithax.engines.adapter import Progress, Results, Table
from ithax.model.exact import to_float
from ithax.model.issues import Issue
from ithax.model.model import (
    Experiment,
    Model,
    Parameter,
    ParameterValue,
    Scenario,
    Search,
)
from ithax.model.streams import optimizer_generator
from ithax.model.units import Dimension, Quantity
from ithax.runs import pareto
from ithax.runs.fidelity import is_sketch
from ithax.runs.live import Candidate as LiveCandidate
from ithax.runs.live import CandidateProgress, as_measured
from ithax.runs.ranking import (
    MAX_COMPARED,
    Selection,
    run_kn,
    selection_entry,
    selection_reason,
)
from ithax.runs.statistics import MetricEstimate, across_replications, paired
from ithax.runs.summary import build_summary

__all__ = [
    "ASK_LIMIT_FACTOR",
    "CONFIRM_GROUP",
    "DEPARTURES",
    "SCENARIO",
    "Candidate",
    "Evaluate",
    "Evaluation",
    "Method",
    "PlannedRuns",
    "SearchResult",
    "candidate_model",
    "combination_count",
    "combinations",
    "optimizer_record",
    "planned_replications",
    "run_search",
    "search_method",
    "search_of",
    "search_summary",
    "setting_codecs",
    "tpe_seed",
]

#: Asking stops after this many asks per candidate of the budget (research note decision 7).
ASK_LIMIT_FACTOR = 10
#: How many candidates besides the baseline each confirmation group holds (spec 2).
CONFIRM_GROUP = 3
#: The one scenario a candidate is run as (spec 1 "Experiments": the implicit scenario).
SCENARIO = "default"

#: How a search proposes its candidates.
Method = Literal["exhaustive", "optuna", "pymoo"]
#: The two stages of a candidate's evaluation (spec 2 "Simulation-based optimization").
Stage = Literal["search", "selection", "confirmation"]

#: Runs one candidate evaluation: ``evaluate(model, experiment_id, folder, on_progress)``
#: creates ``folder`` (a subfolder of ``engine/`` that does not exist yet), calls the
#: adapter's ``translate``, ``run`` and ``collect`` in it and returns the results, or
#: ``None`` when the run was cancelled. An error raises.
Evaluate = Callable[[Model, str, Path, Callable[[Progress], None]], Results | None]


@dataclass(frozen=True)
class Evaluation:
    """One candidate evaluation: the ``default`` scenario's metrics across its
    replications, whether it is feasible on them, the objective metric's value in each
    replication (for ``separated``), and what ``collect`` returned while it is kept.

    The search keeps ``results`` only where the summary may need the tables: the baseline's
    confirmation and the best confirmation so far. Every other evaluation keeps its metrics
    and drops its tables (``results`` ``None``), so the driving process's memory does not
    grow with the budget (review of PR #32); the tables stay in the evaluation's folder.
    """

    results: Results | None
    metrics: Mapping[str, MetricEstimate]
    feasible: bool
    objective_values: Mapping[int, float]
    record: Mapping[str, Any] = field(default_factory=dict)


@dataclass
class Candidate:
    """A candidate: its number (0 is the baseline), one value per variable in
    ``search.variables`` order, its search-stage evaluation and, once confirmed, its
    confirmation."""

    index: int
    values: tuple[ParameterValue, ...]
    search: Evaluation
    confirmation: Evaluation | None = None
    #: KN's runs of this candidate (#108), in order, their tables dropped.
    selections: list[Evaluation] = field(default_factory=list)

    @property
    def latest(self) -> Evaluation:
        """The confirmation when there is one, otherwise the search-stage evaluation."""
        return self.search if self.confirmation is None else self.confirmation


@dataclass(frozen=True)
class SearchResult:
    """What a search found."""

    method: Method
    variables: tuple[str, ...]
    candidates: tuple[Candidate, ...]
    best: Candidate
    status: Literal["feasible", "infeasible"]
    separated: bool
    asks: int
    #: How the best was chosen; ``None`` for a Pareto search, which has a front instead.
    selection: Selection | None
    #: A Pareto search's front (#350), ordered by the first objective from worst to best.
    front: tuple[Candidate, ...] = ()
    #: Whether candidates on the search stage's front were left unconfirmed by the cap.
    front_truncated: bool = False

    @property
    def best_results(self) -> Results:
        """The best candidate's confirmation results (it is always confirmed, and its
        tables are kept)."""
        assert self.best.confirmation is not None
        assert self.best.confirmation.results is not None
        return self.best.confirmation.results


def confirmation_first(search: Search) -> int:
    """The number of a confirmation's first replication: ``search.replications`` (#79), or
    the requested count a ``sketch`` keeps (#253)."""
    return search.replications if search.confirmation_first is None else search.confirmation_first


def search_of(model: Model, experiment_id: str) -> tuple[int, Experiment, Search]:
    """The experiment's index, the experiment and its search; ``ValueError`` when the model
    has no such experiment or it has no search."""
    for index, experiment in enumerate(model.experiments):
        if experiment.id == experiment_id:
            if experiment.search is None:
                raise ValueError(f"experiment {experiment_id!r} has no search")
            return index, experiment, experiment.search
    raise ValueError(f"the model has no experiment {experiment_id!r}")


def _number(value: ParameterValue) -> int | float:
    return value.magnitude if isinstance(value, Quantity) else value


def _difference(first: float, second: float) -> float:
    """``first - second``, without end where a whole number is too large for a float, as two
    floats' own difference is (#1102)."""
    try:
        return first - second
    except OverflowError:
        return math.inf if first > second else -math.inf


def _bounds(parameter: Parameter) -> tuple[int | float, int | float]:
    # Validation (E171) refuses a search variable without both bounds.
    assert parameter.min is not None and parameter.max is not None
    return _number(parameter.min), _number(parameter.max)


def combinations(model: Model, search: Search) -> list[tuple[int, ...]] | None:
    """Every combination of the variables' values, the first variable slowest, when every
    variable is an ``integer`` parameter; ``None`` otherwise (a ``number`` or ``quantity``
    variable has no finite set of values). It lists them all, so it is called only once
    ``combination_count`` is known to fit the budget."""
    parameters = [model.parameters[name] for name in search.variables]
    if any(parameter.type != "integer" for parameter in parameters):
        return None
    ranges = []
    for parameter in parameters:
        low, high = _bounds(parameter)
        ranges.append(range(int(low), int(high) + 1))
    return list(itertools.product(*ranges))


def combination_count(model: Model, search: Search) -> int | None:
    """The number of combinations, the product of each variable's range length
    (``max`` - ``min`` + 1), counted without listing them, when every variable is an
    ``integer`` parameter; ``None`` otherwise."""
    count = 1
    for name in search.variables:
        parameter = model.parameters[name]
        if parameter.type != "integer":
            return None
        low, high = _bounds(parameter)
        count *= int(high) - int(low) + 1
    return count


def search_method(model: Model, search: Search) -> Method:
    """``exhaustive`` when the integer combinations fit the budget, else ``optuna`` for one
    objective and ``pymoo`` (NSGA-II) for several (#401). The combinations are counted,
    never listed, here (a range may hold 10⁹ values)."""
    count = combination_count(model, search)
    if count is not None and count <= search.budget:
        return "exhaustive"
    return "pymoo" if len(search.objectives) > 1 else "optuna"


@dataclass(frozen=True)
class PlannedRuns:
    """The replications a search of one scenario plans, by stage (#111; reviews of PR #635):
    the search stage, KN's first stage, and the first confirmation. The interface's run
    count (``ui/src/experiment/runCount.ts``) and the progress bar are both this plan; a run
    can take more (KN's later rounds, further confirmation groups) or fewer (Optuna stopping
    when settings repeat, KN choosing the baseline, candidates infeasible or without a value
    for the objective)."""

    search: int
    selection: int
    confirmation: int
    #: Which ways a run can depart from this plan (``DEPARTURES``), decided here from the
    #: rules the search itself follows, so the interface only says them (review r635f).
    departures: frozenset[str] = frozenset()

    @property
    def total(self) -> int:
        return self.search + self.selection + self.confirmation


def _indifference_zone(search: Search) -> float | None:
    """The search's indifference zone as a float (a real quantity), or ``None``."""
    zone = search.indifference_zone
    return None if zone is None else float(_number(zone))


#: The ways a search's runs can depart from its plan, by stage and direction (#111; reviews
#: r635d to r635f of PR #635): KN's later rounds (selection, more); KN choosing the baseline,
#: confirmed alone (confirmation, fewer); KN run though planned out, as the candidates
#: compared fall to ``ranking.MAX_COMPARED`` or fewer (selection more, confirmation fewer:
#: the baseline and KN's choice, not the best three); further confirmation
#: groups (confirmation, more); Optuna stopping when settings repeat (every stage, fewer);
#: candidates with an undefined objective left out (selection and confirmation, fewer); and
#: candidates breaking a constraint left out (confirmation, fewer).
DEPARTURES = (
    "kn_more",
    "baseline_only",
    "kn_if_short",
    "groups_more",
    "optuna_short",
    "undefined_fewer",
    "constraint_fewer",
)


def _kn_rule(model: Model, search: Search) -> bool:
    """Whether KN's rule (``_Searcher.select``, ``ranking.selection_reason``) allows KN apart
    from the number of candidates compared: no sketch, one objective, an indifference zone
    and no constraints."""
    if is_sketch(model) or len(search.objectives) > 1:
        return False
    return selection_reason(_indifference_zone(search), bool(model.constraints), 2) is None


def _plans_kn(model: Model, search: Search, candidates: int) -> bool:
    """Whether the search plans KN: its rule, with every candidate compared."""
    zone, constrained = _indifference_zone(search), bool(model.constraints)
    return _kn_rule(model, search) and selection_reason(zone, constrained, candidates) is None


def _departures(
    model: Model, search: Search, candidates: int, confirmed: int, exhaustive: bool
) -> frozenset[str]:
    """``DEPARTURES`` that can apply to a search planned with ``candidates``, ``confirmed``
    first: none for a front, whose plan is a ceiling."""
    if len(search.objectives) > 1:
        return frozenset()
    kn = _plans_kn(model, search, candidates)
    found = {
        "kn_more": kn,
        "baseline_only": kn,
        "kn_if_short": _kn_rule(model, search) and candidates > MAX_COMPARED,
        "groups_more": candidates > confirmed,
        # One candidate, the baseline, is always run and confirmed (review r635g).
        "optuna_short": not exhaustive and candidates > 1,
        "undefined_fewer": candidates > 1,
        "constraint_fewer": bool(model.constraints) and candidates > 1,
    }
    return frozenset(key for key, applies in found.items() if applies)


def planned_replications(model: Model, experiment_id: str) -> PlannedRuns:
    """What a search of experiment ``experiment_id`` of ``model`` (as it is run: a sketch's
    replications already cut) plans in one scenario: every combination when they fit the
    budget, otherwise ``budget`` candidates, times ``search.replications``; KN's first stage,
    every candidate again, when KN applies; then the experiment's ``replications`` for the
    baseline and the best ``CONFIRM_GROUP``, the baseline and KN's choice, or the baseline
    and at most ``pareto.CONFIRM_LIMIT`` of a front."""
    _, experiment, search = search_of(model, experiment_id)
    count = combination_count(model, search)
    exhaustive = search_method(model, search) == "exhaustive" and count is not None
    candidates = count if exhaustive and count is not None else search.budget
    stage = candidates * search.replications
    kn = _plans_kn(model, search, candidates)
    others = pareto.CONFIRM_LIMIT if len(search.objectives) > 1 else CONFIRM_GROUP
    others = 1 if kn else others
    confirmed = 1 + min(others, candidates - 1)
    departures = _departures(model, search, candidates, confirmed, exhaustive)
    return PlannedRuns(stage, stage if kn else 0, confirmed * experiment.replications, departures)


def optimizer_record(method: Method) -> dict[str, str | None]:
    """The manifest's ``optimizer``: ``{name, version}``, the Optuna or pymoo version for a
    sampled search and ``None`` for an exhaustive one."""
    if method == "optuna":
        return {"name": "optuna", "version": optuna.__version__}
    if method == "pymoo":
        return {"name": "pymoo", "version": pymoo.__version__}
    return {"name": "exhaustive", "version": None}


def tpe_seed(seed: int) -> int:
    """The TPE sampler's seed, and NSGA-II's (#401): the first draw in [0, 2³²) of the stream
    ``<seed>:0:optimizer`` (``numpy.random.RandomState`` accepts no larger seed)."""
    return int(optimizer_generator(seed).integers(0, 2**32))


#: The widest integer span whose every offset a float holds exactly (2⁵³).
EXACT_SPAN = 2**53


class _Codec:
    """A variable's values to and from a sampler's numbers, for TPE and NSGA-II alike
    (reviews of PR #405). An ``integer`` variable whose span ``max - min`` is at most 2⁵³ is
    sampled as its offset from ``min`` (a Python ``int`` for TPE, an exact float for
    NSGA-II) and decoded as ``min`` plus the rounded offset; a wider one (``wide``), whose
    offsets no float holds, is sampled like a real, as its fraction of its span, and decoded
    exactly as ``min + round(fraction * span)``. Either is kept within ``[min, max]``, so a
    value no float holds is never rounded and no span overflows. A ``number`` or
    ``quantity`` variable is sampled as its value (in seconds) by TPE and as its fraction of
    its range by NSGA-II. The first candidate is always the baseline itself."""

    def __init__(self, parameter: Parameter) -> None:
        self.parameter = parameter
        self.low, self.high = _bounds(parameter)
        span = int(self.high) - int(self.low) if parameter.type == "integer" else 0
        #: An integer whose offsets a float holds; a wide one is sampled as a fraction.
        self.integer = parameter.type == "integer" and span <= EXACT_SPAN
        self.wide = parameter.type == "integer" and span > EXACT_SPAN
        self.span = span

    def upper(self) -> int | float:
        """TPE's upper bound; its lower bound is ``lower()``."""
        if self.wide:
            return 1.0
        return self.span if self.integer else float(self.high)

    def lower(self) -> int | float:
        if self.wide:
            return 0.0
        return 0 if self.integer else float(self.low)

    def encode(self, value: ParameterValue) -> int | float:
        if self.wide:
            return self.to_unit(value)
        number = _number(value)
        return int(number) - int(self.low) if self.integer else float(number)

    def decode(self, raw: int | float) -> ParameterValue:
        if self.wide:
            return self.from_unit(float(raw))
        if self.integer:
            return _value(self.parameter, min(int(self.high), int(self.low) + max(0, round(raw))))
        return _value(self.parameter, min(float(self.high), max(float(self.low), float(raw))))

    # NSGA-II's space: an integer as its offset, a real or a wide integer as its fraction
    # of its range, so pymoo's operators work at one scale whatever the variable's.

    def unit_upper(self) -> float:
        """NSGA-II's upper bound; its lower bound is 0."""
        return _exact_float(self.span) if self.integer else 1.0

    def to_unit(self, value: ParameterValue) -> float:
        if self.integer:
            return _exact_float(int(_number(value)) - int(self.low))
        if self.wide:
            offset = int(_number(value)) - int(self.low)
            return _exact_float(Fraction(offset, self.span))
        # Halves, so neither the difference nor the span overflows near the float limit.
        low, number = float(self.low) / 2, float(_number(value)) / 2
        span = float(self.high) / 2 - low
        return min(1.0, max(0.0, (number - low) / span)) if span > 0 else 0.0

    def from_unit(self, raw: float) -> ParameterValue:
        fraction = min(1.0, max(0.0, raw))
        if self.wide:
            offset = round(Fraction(fraction) * self.span)
            return _value(self.parameter, int(self.low) + offset)
        if self.integer:
            return self.decode(raw)
        found = float(self.low) * (1 - fraction) + float(self.high) * fraction
        return self.decode(found)


def _exact_float(number: int | Fraction) -> float:
    """An integer offset of at most 2⁵³, or a fraction of at most 1, as a float: the one
    conversion of a search variable's integers (``ithax.model.exact.to_float``), bounded by
    the codec's branches so it never leaves the floats."""
    found = to_float(number)
    assert found is not None  # an offset within 2⁵³ or a fraction within [0, 1]
    return found


def setting_codecs(parameters: Sequence[Parameter]) -> list[_Codec]:
    """The codecs of a search's variables, in ``variables`` order."""
    return [_Codec(parameter) for parameter in parameters]


def _value(parameter: Parameter, raw: int | float) -> ParameterValue:
    """A suggested or enumerated value as the parameter's type holds it."""
    if parameter.type == "integer":
        return int(raw)
    if parameter.type == "number":
        return float(raw)
    return Quantity(float(raw), Dimension.TIME)


def candidate_model(
    model: Model,
    experiment_id: str,
    values: Sequence[ParameterValue],
    replications: int,
    first_replication: int = 0,
) -> Model:
    """The model with experiment ``experiment_id`` set to run one candidate: one ``default``
    scenario whose ``set`` gives each variable its value, ``replications`` replications
    numbered from ``first_replication`` (#79) and no search; everything else, the seed
    included, is unchanged."""
    _, experiment, search = search_of(model, experiment_id)
    scenario = Scenario(SCENARIO, dict(zip(search.variables, values, strict=True)))
    changed = replace(
        experiment,
        replications=replications,
        first_replication=first_replication,
        scenarios=(scenario,),
        default_scenario_added=True,
        search=None,
    )
    experiments = tuple(changed if item is experiment else item for item in model.experiments)
    return replace(model, experiments=experiments)


class _Judge:
    """The objective and constraints of a search, judged on a scenario's means."""

    def __init__(self, model: Model, search: Search, confidence: float) -> None:
        objectives = {objective.id: objective for objective in model.objectives}
        self.objective = objectives[search.objective]
        #: Every objective, the first being ``objective`` (#350).
        self.goals = [objectives[name] for name in search.objectives or (search.objective,)]
        self.constraints = model.constraints
        self.confidence = confidence

    def mean(self, metrics: Mapping[str, MetricEstimate], metric: str) -> float | None:
        found = metrics.get(metric)
        return None if found is None else found.estimate.mean

    def objective_mean(self, metrics: Mapping[str, MetricEstimate]) -> float | None:
        return self.mean(metrics, self.objective.metric)

    def margins(self, metrics: Mapping[str, MetricEstimate]) -> list[float]:
        """Each constraint's violation, feasible at 0 or less: ``value - mean`` for ``>=``,
        ``mean - value`` for ``<=``, ``math.inf`` for an undefined mean."""
        margins = []
        for constraint in self.constraints:
            mean = self.mean(metrics, constraint.metric)
            value = _number(constraint.value)
            if mean is None:
                margins.append(math.inf)
            elif constraint.op == ">=":
                margins.append(_difference(value, mean))
            else:
                margins.append(_difference(mean, value))
        return margins

    def objective_values(self, results: Results) -> dict[int, float]:
        """The objective metric's value in each replication of the ``replications`` table."""
        table = results.tables.get("replications")
        return {} if table is None else _values_by_replication(table, self.objective.metric)

    def evaluation(self, results: Results) -> Evaluation:
        table = results.tables.get("replications")
        metrics = (
            {}
            if table is None
            else across_replications(table, [SCENARIO], self.confidence)[SCENARIO]
        )
        feasible = self.point(metrics) is not None and all(
            pareto.satisfied(margin) for margin in self.margins(metrics)
        )
        values = {} if table is None else _values_by_replication(table, self.objective.metric)
        return Evaluation(results, metrics, feasible, values)

    def point(self, metrics: Mapping[str, MetricEstimate]) -> list[float] | None:
        """Each objective's mean as a minimization (a maximized one negated), or ``None``
        when one is undefined."""
        means = [self.mean(metrics, goal.metric) for goal in self.goals]
        if any(mean is None for mean in means):
            return None
        return [
            mean if goal.sense == "minimize" else -mean
            for mean, goal in zip(means, self.goals, strict=True)
            if mean is not None
        ]

    def rank(self, candidate: Candidate) -> tuple[float, int]:
        """A sort key for a feasible candidate (its mean objective is defined): the better
        mean of its latest evaluation first, then the earlier candidate."""
        mean = self.objective_mean(candidate.latest.metrics)
        assert mean is not None  # only feasible candidates are ranked
        return (mean if self.objective.sense == "minimize" else -mean, candidate.index)


class _Progress:
    """Maps each evaluation's progress onto the whole search: every evaluation weighs its
    replication count against the planned total, and the reported fraction never falls and
    stays below 1 (the run target sets 1 when the run is done)."""

    def __init__(self, report: Callable[[Progress], None], total: float) -> None:
        self._report = report
        self._total = total
        self._done = 0.0
        self._last = 0.0

    def stage(self, weight: float, label: str) -> Callable[[Progress], None]:
        done = self._done
        self._done += weight
        if self._done > self._total:
            self._total = self._done

        def on_progress(progress: Progress) -> None:
            fraction = min(0.99, (done + progress.fraction * weight) / self._total)
            self._last = max(self._last, fraction)
            self._report(Progress(self._last, f"{label}: {progress.message}"))

        return on_progress

    def finished(self, candidate: LiveCandidate) -> None:
        """Reports a candidate's end, at the fraction it left."""
        message = f"Search, candidate {candidate.number + 1}: finished"
        self._report(CandidateProgress(self._last, message, candidate=candidate))


class _Searcher:
    def __init__(
        self,
        model: Model,
        experiment_id: str,
        workdir: Path,
        evaluate: Evaluate,
        on_progress: Callable[[Progress], None],
        prefix: str = "",
    ) -> None:
        _, self.experiment, self.search = search_of(model, experiment_id)
        self.prefix = prefix
        self.model = model
        self.experiment_id = experiment_id
        self.workdir = workdir
        self.evaluate = evaluate
        self.parameters = [model.parameters[name] for name in self.search.variables]
        self.codecs = setting_codecs(self.parameters)
        self.judge = _Judge(model, self.search, self.experiment.confidence)
        self.method = search_method(model, self.search)
        total = planned_replications(model, experiment_id).total
        self.progress = _Progress(on_progress, float(total))
        self.candidates: list[Candidate] = []
        #: The candidate KN selected, once it has (#108).
        self.selected: int | None = None
        #: Whether the search has several objectives and returns a front (#350).
        self.pareto = len(self.search.objectives) > 1
        #: Asked while the front is found, which runs in this process (review of PR #385).
        self.stop: Callable[[], bool] = lambda: False

    def _run(
        self, values: Sequence[ParameterValue], stage: Stage, folder: str, label: str
    ) -> Evaluation | None:
        """One evaluation: the search stage runs replications 0 to ``search.replications``
        - 1, a confirmation the experiment's ``replications`` from ``search.replications``
        on, so it draws streams the search stage never used (#79)."""
        replications, first = (
            (self.search.replications, 0)
            if stage == "search"
            else (self.experiment.replications, confirmation_first(self.search))
        )
        return self._run_range(values, stage, folder, label, replications, first)

    def _run_range(
        self,
        values: Sequence[ParameterValue],
        stage: Stage,
        folder: str,
        label: str,
        replications: int,
        first: int,
    ) -> Evaluation | None:
        folder = self.prefix + folder
        model = candidate_model(self.model, self.experiment_id, values, replications, first)
        on_progress = self.progress.stage(float(replications), label)
        results = self.evaluate(model, self.experiment_id, self.workdir / folder, on_progress)
        if results is None:
            return None
        record = {
            "stage": stage,
            "folder": f"engine/{folder}",
            "seed": self.experiment.seed,
            "first_replication": first,
            "replications": replications,
        }
        if stage == "selection":
            # KN needs only the objective in each replication: no statistics, whose sums
            # could overflow on values KN itself handles exactly (review of #367).
            return Evaluation(None, {}, False, self.judge.objective_values(results), record)
        return replace(self.judge.evaluation(results), record=record)

    def _drop_tables(self, evaluation: Evaluation) -> Evaluation:
        return replace(evaluation, results=None)

    def add(self, values: tuple[ParameterValue, ...]) -> Candidate | None:
        index = len(self.candidates)
        label = f"Search, candidate {index + 1}"
        found = self._run(values, "search", f"search-{index:03d}", label)
        if found is None:
            return None
        # The search stage needs only the metrics: its tables are dropped at once.
        candidate = Candidate(index, values, self._drop_tables(found))
        self.candidates.append(candidate)
        self.progress.finished(self._live(candidate))
        return candidate

    def _live(self, candidate: Candidate) -> LiveCandidate:
        """The candidate as the Run monitor lists it (#116)."""
        found = candidate.search
        return LiveCandidate(
            candidate.index,
            as_measured(
                (name, _number(value), value.unit if isinstance(value, Quantity) else "1")
                for name, value in zip(self.search.variables, candidate.values, strict=True)
            ),
            as_measured(
                (goal.metric, item.estimate.mean, item.unit)
                for goal in self.judge.goals
                if (item := found.metrics.get(goal.metric)) is not None
            ),
            found.feasible,
        )

    def baseline(self) -> tuple[ParameterValue, ...]:
        return tuple(parameter.value for parameter in self.parameters)

    def exhaustive(self) -> bool:
        baseline = self.baseline()
        found = combinations(self.model, self.search)
        assert found is not None
        if self.add(baseline) is None:
            return False
        for raw in found:
            values = tuple(_value(p, v) for p, v in zip(self.parameters, raw, strict=True))
            if values != baseline and self.add(values) is None:
                return False
        return True

    def _study(self) -> optuna.Study:
        """TPE on the objective, in its sense."""
        optuna.logging.set_verbosity(optuna.logging.WARNING)
        sampler = optuna.samplers.TPESampler(seed=tpe_seed(self.experiment.seed))
        return optuna.create_study(direction=self.judge.objective.sense, sampler=sampler)

    def _driver(self) -> pareto.NsgaII:
        """pymoo's NSGA-II on the variables, the baseline first (#401)."""
        space = pareto.Space(
            lows=(0.0,) * len(self.codecs),
            highs=tuple(codec.unit_upper() for codec in self.codecs),
            integer=tuple(codec.integer for codec in self.codecs),
        )
        first = [
            codec.to_unit(value) for codec, value in zip(self.codecs, self.baseline(), strict=True)
        ]
        return pareto.NsgaII(
            space,
            objectives=len(self.judge.goals),
            constraints=len(self.judge.constraints),
            population=pareto.population_size(self.search.budget),
            seed=tpe_seed(self.experiment.seed),
            first=first,
            same=lambda raw: self.unscaled(raw, first=list(raw) == first),
        )

    def nsga_ii(self) -> tuple[bool, int]:
        """Asks NSGA-II a population at a time and tells it each candidate's means; stops as
        ``optuna`` does: at ``budget`` distinct candidates or after ``ASK_LIMIT_FACTOR`` x
        ``budget`` asks, even within a population (that population is not told), and when
        NSGA-II can propose no new point (review of PR #405)."""
        driver = self._driver()
        seen: dict[tuple[ParameterValue, ...], Candidate] = {}
        asks = 0
        limit = ASK_LIMIT_FACTOR * self.search.budget
        while len(self.candidates) < self.search.budget and asks < limit:
            points: list[list[float] | None] = []
            margins: list[list[float]] = []
            asked = driver.ask()
            if not asked:
                break
            for raw in asked:
                if len(self.candidates) >= self.search.budget or asks >= limit:
                    return True, asks
                asks += 1
                values = self.unscaled(raw, first=asks == 1)
                candidate = seen.get(values) or self.add(values)
                if candidate is None:
                    return False, asks
                seen[values] = candidate
                points.append(self.judge.point(candidate.search.metrics))
                margins.append(self.judge.margins(candidate.search.metrics))
            driver.tell(points, margins)
        return True, asks

    def optuna(self) -> tuple[bool, int]:
        study = self._study()
        names = self.search.variables
        baseline = zip(names, self.baseline(), strict=True)
        study.enqueue_trial(
            {
                name: codec.encode(value)
                for (name, value), codec in zip(baseline, self.codecs, strict=True)
            }
        )
        seen: dict[tuple[ParameterValue, ...], Candidate] = {}
        asks = 0
        while len(self.candidates) < self.search.budget:
            if asks >= ASK_LIMIT_FACTOR * self.search.budget:
                break
            trial = study.ask()
            asks += 1
            values = self.decoded(
                [
                    self._suggest(trial, n, codec)
                    for n, codec in zip(names, self.codecs, strict=True)
                ],
                first=asks == 1,
            )
            candidate = seen.get(values)
            if candidate is None:
                candidate = self.add(values)
                if candidate is None:
                    return False, asks
                seen[values] = candidate
            metrics = candidate.search.metrics
            for constraint, margin in zip(
                self.judge.constraints, self.judge.margins(metrics), strict=True
            ):
                trial.set_constraint(constraint.id, margin)
            mean = self.judge.objective_mean(metrics)
            if mean is None:
                study.tell(trial, state=TrialState.FAIL)
            else:
                study.tell(trial, mean)
        return True, asks

    def decoded(self, raw: Sequence[int | float], *, first: bool) -> tuple[ParameterValue, ...]:
        """A sampler's numbers as the variables' values; the first candidate is the
        baseline, exactly, whatever the sampler holds for it."""
        if first:
            return self.baseline()
        return tuple(codec.decode(number) for codec, number in zip(self.codecs, raw, strict=True))

    def unscaled(self, raw: Sequence[float], *, first: bool) -> tuple[ParameterValue, ...]:
        """A point of NSGA-II's space as the variables' values: the setting the search
        counts once, and the one pymoo's duplicate check compares; the first candidate is
        the baseline, exactly."""
        if first:
            return self.baseline()
        return tuple(codec.from_unit(value) for codec, value in zip(self.codecs, raw, strict=True))

    def _suggest(self, trial: Trial, name: str, codec: _Codec) -> int | float:
        if codec.integer:
            return trial.suggest_int(name, int(codec.lower()), int(codec.upper()))
        # A real in its units, or a wide integer as its fraction of its span.
        return trial.suggest_float(name, float(codec.lower()), float(codec.upper()))

    def confirm(self, candidate: Candidate) -> bool:
        label = f"Confirmation, candidate {candidate.index + 1}"
        found = self._run(candidate.values, "confirmation", f"confirm-{candidate.index:03d}", label)
        if found is None:
            return False
        candidate.confirmation = found
        self._keep_needed_tables()
        return True

    def _confirmed_feasible(self) -> list[Candidate]:
        """The confirmed feasible candidates, best first."""
        return sorted(
            (
                item
                for item in self.candidates
                if item.confirmation is not None and item.confirmation.feasible
            ),
            key=self.judge.rank,
        )

    def _keep_needed_tables(self) -> None:
        """Drops the tables of every confirmation but the baseline's, the best so far and
        the setting KN selected."""
        if self.pareto:  # the front is known only once every confirmation is in
            return
        feasible = self._confirmed_feasible()
        keep = {0} if not feasible else {0, feasible[0].index}
        if self.selected is not None:
            keep.add(self.selected)
        for item in self.candidates:
            if item.index not in keep and item.confirmation is not None:
                item.confirmation = self._drop_tables(item.confirmation)

    def confirmation(self) -> bool:
        if not self.confirm(self.candidates[0]):
            return False
        judge = self.judge
        waiting = sorted(
            (item for item in self.candidates[1:] if item.search.feasible),
            key=judge.rank,
        )
        while waiting:
            group, waiting = waiting[:CONFIRM_GROUP], waiting[CONFIRM_GROUP:]
            for candidate in group:
                if not self.confirm(candidate):
                    return False
            if any(item.latest.feasible for item in group):
                break
        return True

    def _kn_run(self, key: int, first: int, count: int) -> Mapping[int, float] | None:
        """KN's runner: ``count`` replications of candidate ``key`` from ``first``."""
        candidate = self.candidates[key]
        number = len(candidate.selections)
        found = self._run_range(
            candidate.values,
            "selection",
            f"select-{key:03d}-{number:03d}",
            f"Selection, candidate {key + 1}",
            count,
            first,
        )
        if found is None:
            return None
        candidate.selections.append(self._drop_tables(found))
        return found.objective_values

    def select(self) -> Selection | None:
        """The selection after the search stage (``ithax.runs.ranking``): KN when the rule
        gives it, then the baseline's and the selected candidate's confirmation; otherwise,
        or when KN is cut short, the top-three confirmation. ``None`` when cancelled."""
        compared = [
            item.index
            for item in self.candidates
            if self.judge.objective_mean(item.search.metrics) is not None
        ]
        delta = _indifference_zone(self.search)
        confidence = self.experiment.confidence
        # A sketch's reason comes first, whatever else applies: KN never runs in a sketch,
        # and its statement says Standard fidelity is needed (#253; review of #382).
        reason = (
            "sketch_preview"
            if is_sketch(self.model)
            else selection_reason(delta, bool(self.judge.constraints), len(compared))
        )
        if reason is None and delta is not None:
            maximize = self.judge.objective.sense == "maximize"
            first = self.search.replications
            outcome = run_kn(compared, first, first, delta, 1 - confidence, maximize, self._kn_run)
            if outcome.cancelled:
                return None
            if outcome.selected is not None:
                chosen = self.candidates[outcome.selected]
                # The selected setting keeps its tables whatever its confirmed mean, and
                # the baseline is confirmed once even when KN selects it (review of #367).
                self.selected = chosen.index
                if not self.confirm(self.candidates[0]):
                    return None
                if chosen.index != 0 and not self.confirm(chosen):
                    return None
                return Selection("kn", True, delta, confidence, len(compared), None, chosen.index)
            reason = "replication_cap" if outcome.capped else "stopped_early"
            if not self.confirmation():
                return None
            return Selection(
                "top_three",
                False,
                delta,
                confidence,
                len(compared),
                reason,
                in_contention=outcome.in_contention,
                cap=outcome.cap,
            )
        if not self.confirmation():
            return None
        return Selection("top_three", False, delta, confidence, len(compared), reason)

    def _points(self, confirmed: bool) -> dict[int, list[float]]:
        """The feasible candidates' points, on their confirmations or search stages."""
        points: dict[int, list[float]] = {}
        for item in self.candidates:
            evaluation = item.confirmation if confirmed else item.search
            point = None if evaluation is None else self.judge.point(evaluation.metrics)
            if evaluation is not None and evaluation.feasible and point is not None:
                points[item.index] = point
        return points

    def confirm_front(self) -> bool | None:
        """Confirms the baseline and the search stage's front, at most
        ``pareto.CONFIRM_LIMIT`` of it by crowding distance; whether any was left out, or
        ``None`` when cancelled."""
        try:
            chosen, truncated = pareto.to_confirm(self._points(confirmed=False), self.stop)
        except pareto.Stopped:
            return None
        for index in [0, *(key for key in chosen if key != 0)]:
            if not self.confirm(self.candidates[index]):
                return None
        return truncated

    def front_result(self, asks: int, truncated: bool) -> SearchResult:
        """The front on the confirmed means (exact dominance), ordered by the first
        objective from worst to best; the best is its last point, or the baseline with
        ``infeasible`` when no confirmed candidate is feasible."""
        points = self._points(confirmed=True)
        keys = sorted(pareto.non_dominated(points), key=lambda key: (-points[key][0], key))
        front = tuple(self.candidates[key] for key in keys)
        best = front[-1] if front else self.candidates[0]
        for item in self.candidates:
            if item.index not in (0, best.index) and item.confirmation is not None:
                item.confirmation = self._drop_tables(item.confirmation)
        status: Literal["feasible", "infeasible"] = "feasible" if front else "infeasible"
        return SearchResult(
            self.method,
            self.search.variables,
            tuple(self.candidates),
            best,
            status,
            False,
            asks,
            None,
            front,
            truncated,
        )

    def result(self, asks: int, selection: Selection) -> SearchResult:
        feasible = self._confirmed_feasible()
        if selection.selected is not None:
            chosen = [item for item in feasible if item.index == selection.selected]
            if chosen:
                feasible = chosen + [item for item in feasible if item is not chosen[0]]
            else:  # KN's choice is undefined on confirmation: no guarantee stands
                selection = replace(selection, guarantee=False, reason="stopped_early")
        if not feasible:
            return SearchResult(
                self.method,
                self.search.variables,
                tuple(self.candidates),
                self.candidates[0],
                "infeasible",
                False,
                asks,
                selection,
            )
        best = feasible[0]
        separated = len(feasible) > 1 and _separated(
            best, feasible[1], self.experiment.confidence, self.judge.objective.sense
        )
        return SearchResult(
            self.method,
            self.search.variables,
            tuple(self.candidates),
            best,
            "feasible",
            separated,
            asks,
            selection,
        )


def _values_by_replication(table: Table, metric: str) -> dict[int, float]:
    """The ``default`` scenario's value of ``metric`` in each replication of a
    ``replications`` table."""
    rows = zip(
        *(
            table.column(name).to_pylist()
            for name in ("scenario", "replication", "metric", "value")
        ),
        strict=True,
    )
    return {
        rep: value for scenario, rep, name, value in rows if (scenario, name) == (SCENARIO, metric)
    }


def _separated(best: Candidate, other: Candidate, confidence: float, sense: str) -> bool:
    """Whether the best is clearly better than ``other``: the paired difference of the
    objective between the two confirmed candidates excludes zero (spec 2 "Between
    scenarios": same replication numbers, NaN pairs left out, n ≥ 2 and |mean| >
    half-width) and favours the best in the objective's sense. A KN selection can confirm
    worse than the runner-up; it is then not "separated" (review of #367)."""
    assert best.confirmation is not None and other.confirmation is not None
    first = best.confirmation.objective_values
    second = other.confirmation.objective_values
    found = paired(first, second, confidence)
    if not found.separated or found.mean is None:
        return False
    return found.mean < 0 if sense == "minimize" else found.mean > 0


def run_search(
    model: Model,
    experiment_id: str,
    workdir: Path,
    evaluate: Evaluate,
    on_progress: Callable[[Progress], None] | None = None,
    prefix: str = "",
    stop: Callable[[], bool] = lambda: False,
) -> SearchResult | None:
    """Runs the search of experiment ``experiment_id``; each evaluation goes to a subfolder
    of ``workdir``: ``search-<n>`` for candidate n's search stage and ``confirm-<n>`` for its
    confirmation (n from 000, the baseline), each name after ``prefix`` (a search within a
    scenario, #254). Returns ``None`` when an evaluation was cancelled, or when ``stop``
    became true while a Pareto front was being found (#350)."""
    searcher = _Searcher(
        model, experiment_id, workdir, evaluate, on_progress or (lambda progress: None), prefix
    )
    searcher.stop = stop
    asks = 0
    if searcher.method == "exhaustive":
        finished = searcher.exhaustive()
    elif searcher.method == "pymoo":
        finished, asks = searcher.nsga_ii()
    else:
        finished, asks = searcher.optuna()
    if not finished:
        return None
    if searcher.pareto:
        truncated = searcher.confirm_front()
        return None if truncated is None else searcher.front_result(asks, truncated)
    selection = searcher.select()
    if selection is None:
        return None
    return searcher.result(asks, selection)


def _si_set(variables: Sequence[str], values: Sequence[ParameterValue]) -> dict[str, int | float]:
    return {name: _number(value) for name, value in zip(variables, values, strict=True)}


def search_summary(
    model: Model, experiment_id: str, result: SearchResult, warnings: Sequence[Issue] = ()
) -> dict[str, Any]:
    """The ``summary.json`` dict of a search run: the process layout of the best candidate's
    confirmation (its one ``default`` scenario with the best candidate's ``set``, the warm-up
    check on its time series, and the experiment's ``replications``), followed by
    ``search``: ``{status, method, tried, best: {set}, objective: {metric, before, after},
    separated,
    candidates: [{set, metrics, feasible, confirmed, evaluations}]}``. ``before`` is the
    baseline's confirmed mean objective and ``after`` the best's; a candidate's ``metrics``
    and ``feasible`` are from its confirmation when it has one, otherwise from the search
    stage. ``evaluations`` lists each of its runs, the search stage first, as ``{stage,
    folder, seed, first_replication, replications}``, so every mean can be traced back to
    its streams (#79)."""
    _, experiment, search = search_of(model, experiment_id)
    best = result.best
    assert best.confirmation is not None
    best_model = candidate_model(
        model, experiment_id, best.values, experiment.replications, confirmation_first(search)
    )
    summary = build_summary(best_model, experiment_id, result.best_results, warnings)
    objectives = {objective.id: objective for objective in model.objectives}
    metric = objectives[search.objective].metric
    baseline = result.candidates[0]
    assert baseline.confirmation is not None

    def mean(evaluation: Evaluation) -> float | None:
        found = evaluation.metrics.get(metric)
        return None if found is None else found.estimate.mean

    summary["search"] = {
        "status": result.status,
        # #85 (M5-23): how the candidates were chosen, and how many distinct settings ran;
        # an Optuna search samples them, so its best is the best of those tried.
        "method": result.method,
        "tried": len(result.candidates),
        "best": {"set": _si_set(result.variables, best.values)},
        "objective": {
            "metric": metric,
            "before": mean(baseline.confirmation),
            "after": mean(best.confirmation),
        },
        "separated": result.separated,
    }
    if result.selection is not None:
        found = selection_entry(result.selection, _unit(best, metric))
        summary["search"]["selection"] = found
    if search.objectives:
        summary["search"].update(_front_entries(model, search, experiment.replications, result))
    summary["search"]["candidates"] = [
        _candidate_entry(result, candidate) for candidate in result.candidates
    ]
    return summary


def _front_entries(
    model: Model, search: Search, replications: int, result: SearchResult
) -> dict[str, Any]:
    """A Pareto search's ``objectives`` (each ``{id, metric, sense}``), ``front`` (each
    point's ``set`` and its objectives' confirmed estimates), ``front_truncated`` and
    ``front_basis`` (#350)."""
    goals = [next(o for o in model.objectives if o.id == name) for name in search.objectives]
    front = []
    for candidate in result.front:
        assert candidate.confirmation is not None
        metrics = candidate.confirmation.metrics
        estimates = {g.metric: metrics[g.metric].as_dict() for g in goals}
        front.append({"set": _si_set(result.variables, candidate.values), "metrics": estimates})
    return {
        "objectives": [{"id": g.id, "metric": g.metric, "sense": g.sense} for g in goals],
        "front": front,
        "front_truncated": result.front_truncated,
        "front_basis": pareto.front_basis(replications),
    }


def _unit(candidate: Candidate, metric: str) -> str:
    """The unit of ``metric`` in the candidate's latest evaluation ("" when undefined)."""
    found = candidate.latest.metrics.get(metric)
    return "" if found is None else found.unit


def _candidate_entry(result: SearchResult, candidate: Candidate) -> dict[str, Any]:
    """A candidate in ``search.candidates``: its set, metrics, feasibility, whether it was
    confirmed, and its evaluations (#79)."""
    return {
        "set": _si_set(result.variables, candidate.values),
        "metrics": {name: item.as_dict() for name, item in candidate.latest.metrics.items()},
        "feasible": candidate.latest.feasible,
        "confirmed": candidate.confirmation is not None,
        "evaluations": [
            dict(item.record)
            for item in (candidate.search, *candidate.selections, candidate.confirmation)
            if item is not None
        ],
    }
