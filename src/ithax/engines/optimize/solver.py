"""HiGHS through Pyomo: the one module that calls Pyomo (spec 2 "Optimization"; AKS-108).

Pyomo calls its ``pyomo.contrib.solver`` interface a development preview whose API may
change, so every call to Pyomo and through it to HiGHS is here, as the research note
``docs/research/spec-2-solver-layer.md`` decided. HiGHS runs in this process through the
``highspy`` extension module; no executable and no subprocess are involved.

``solve(program)`` builds a Pyomo model of a ``LinearProgram`` and solves it with
``SolverFactory("highs")`` from ``pyomo.contrib.solver.common.factory``, called with
``load_solutions=False`` and ``raise_exception_on_nonoptimal_result=False`` so that no
outcome raises. The termination condition decides the status:

- ``convergenceCriteriaSatisfied``: ``optimal``; the variables are loaded, and the
  objective, each constraint's slack and, for a program with no ``integer`` or ``binary``
  variable, each constraint's dual are read;
- ``provenInfeasible`` or ``locallyInfeasible``: ``infeasible``;
- ``unbounded``: ``unbounded``;
- ``infeasibleOrUnbounded``: one more solve with HiGHS's ``presolve`` ``off``, mapped the
  same way;
- ``maxTimeLimit``, ``iterationLimit`` or ``interrupted`` with a plan found, for a program
  with an integer or binary variable: ``feasible`` (#347; E1 M5-1, M5-10), read as an
  optimal answer is but with no duals;
- anything else, and ``infeasibleOrUnbounded`` again, or a limit reached with no plan:
  ``SolverStopped`` naming the condition, which the run target reports as E190.

An ``optimal`` or ``feasible`` answer has a ``gap``: 0 for a program of continuous variables,
otherwise HiGHS's relative gap, |incumbent - bound| / |incumbent|. An answer whose gap is
above HiGHS's default ``mip_rel_gap`` (``PROVEN_GAP``), which a model's ``mip_gap`` setting
lets HiGHS stop at, is ``feasible``, not ``optimal``.

A slack is ``rhs`` minus the left-hand side for ``<=``, the left-hand side minus ``rhs``
for ``>=``, and minus the gap between them for ``==``; a constraint is tight when the
slack is within ``TIGHT_TOLERANCE`` of zero.

Values are cleaned of solver noise (#76; ``docs/research/m13-solver-values.md``): an
``integer`` or ``binary`` variable is reported rounded to its whole number (HiGHS keeps it
within its integrality tolerance of one), and every other number, a continuous value, the
objective, a slack or a dual, within ``NOISE_ULPS`` units in the last place of a whole
number is reported as that number, the units measured at the size of the numbers it is
computed from (a slack's ``rhs`` and terms, the objective's terms); no number is -0.0. The
slacks and the objective are read at the values reported, so they agree with them.

Two cases never reach HiGHS, because Pyomo cannot express them: a constraint with no
terms, whose left-hand side is the constant 0, is judged here (a violated one makes the
program ``infeasible``), and a program with no variables is ``optimal`` with objective 0
when every constraint holds. Every variable enters the objective, with coefficient 0 when
the objective does not name it, so that HiGHS gives a value to a variable that nothing
else uses (Pyomo would leave it unset).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Any, Literal, TypeAlias

import pyomo.environ as pyo
from pyomo.contrib.solver.common.factory import SolverFactory
from pyomo.contrib.solver.common.results import Results, TerminationCondition

from ithax.model.model import LinearConstraint, LinearProgram, SolverSettings

__all__ = [
    "NOISE_ULPS",
    "PROVEN_GAP",
    "TIGHT_TOLERANCE",
    "Outcome",
    "SolverStopped",
    "Status",
    "clean",
    "generated_name",
    "is_alternate",
    "is_tight",
    "options_for",
    "probe_weights",
    "solve",
    "solver_version",
]

#: Spec 2 "Mathematical optimization in the model file": a constraint is tight when its
#: slack is at most this far from 0; at least as loose as HiGHS's default primal
#: (1e-7) and MIP (1e-6) feasibility tolerances (rule-5 reading, owner to confirm).
TIGHT_TOLERANCE = 1e-6

#: How many units in the last place (ulps) from a whole number a number is taken as
#: floating-point noise (#76): HiGHS's arithmetic leaves the product mix 1 or 2 ulps off.
#: 64 ulps is about 1.4e-14 of a value, so a fraction a model means is kept, however large
#: the value (review of PR #164: 1,000,000,000.25 is not 1,000,000,000).
NOISE_ULPS = 64

#: The ``summary.json`` statuses of spec 2 (``feasible`` from #347).
Status = Literal["optimal", "feasible", "infeasible", "unbounded"]

#: HiGHS's default ``mip_rel_gap``: the gap within which HiGHS, and spec 2, call an integer
#: program's answer optimal (HiGHS 1.16.0's option default; spec 2 "Benchmark results").
PROVEN_GAP = 1e-4

#: Termination conditions that stop a solve at a limit, with a plan if HiGHS found one.
_LIMITS = frozenset(
    {
        TerminationCondition.maxTimeLimit,
        TerminationCondition.iterationLimit,
        TerminationCondition.interrupted,
    }
)

# Pyomo ships no type information, so its objects are typed through these names.
_PyomoModel: TypeAlias = pyo.ConcreteModel
_PyomoResults: TypeAlias = Results

_SOLVER = "highs"
_PRESOLVE_OFF: dict[str, object] = {"presolve": "off"}
_STATUSES: dict[TerminationCondition, Status] = {
    TerminationCondition.convergenceCriteriaSatisfied: "optimal",
    TerminationCondition.provenInfeasible: "infeasible",
    TerminationCondition.locallyInfeasible: "infeasible",
    TerminationCondition.unbounded: "unbounded",
}
_SENSES = {"minimize": pyo.minimize, "maximize": pyo.maximize}
_DOMAINS = {"continuous": pyo.Reals, "integer": pyo.Integers, "binary": pyo.Binary}


class SolverStopped(Exception):
    """HiGHS ended without an optimal, infeasible or unbounded answer; ``condition`` is
    the name of Pyomo's termination condition."""

    def __init__(self, condition: str) -> None:
        self.condition = condition
        super().__init__(f"HiGHS ended with the termination condition {condition}")


@dataclass(frozen=True)
class Outcome:
    """What a solve found. For ``optimal``: the objective, each variable's value and each
    constraint's slack, by id, and the duals by constraint id for a program with only
    continuous variables (``None`` otherwise). For ``infeasible`` and ``unbounded``: no
    objective, no values, no slacks and no duals (the point HiGHS holds for an unbounded
    program is not an optimum)."""

    status: Status
    objective: float | None
    values: dict[str, float]
    slacks: dict[str, float]
    duals: dict[str, float] | None
    #: For ``optimal``: whether a probe found a second plan of the same objective (#176).
    alternate: bool = False
    #: For ``optimal`` and ``feasible``: the relative gap (#347); ``None`` when HiGHS gives
    #: no bound, or the plan's objective is 0 and the bound is not.
    gap: float | None = None


def clean(value: float, scale: float = 0.0) -> float:
    """``value`` without floating-point noise: the nearest whole number when within
    ``NOISE_ULPS`` ulps of it, an ulp taken at ``max(1, |value|, |scale|)``, where
    ``scale`` is the size of the numbers ``value`` was computed from (a slack of 5.7e-14
    is 1 ulp of its constraint's 400); otherwise ``value``. Never -0.0."""
    whole = round(value)
    if abs(value - whole) <= NOISE_ULPS * math.ulp(max(1.0, abs(value), abs(scale))):
        return float(whole)  # float(0) is 0.0, so a -0.0 becomes 0.0
    return value


def _size(coefficients: Mapping[str, Any], values: Mapping[str, float], *more: float) -> float:
    """The largest magnitude among ``more`` and the terms coefficient x value."""
    terms = [abs(float(c) * values[name]) for name, c in coefficients.items()]
    return max([0.0, *(abs(x) for x in more), *terms])


def is_tight(slack: float) -> bool:
    """Whether a constraint with ``slack`` is tight: ``|slack| <= TIGHT_TOLERANCE``."""
    return abs(slack) <= TIGHT_TOLERANCE


def solver_version() -> str:
    """HiGHS's version, as ``1.16.0``."""
    return ".".join(str(part) for part in SolverFactory(_SOLVER).version())


@dataclass(frozen=True)
class _Built:
    """A Pyomo model of a program, with its variables and its constraints that have terms,
    by id."""

    model: _PyomoModel
    variables: dict[str, Any]
    constraints: dict[str, Any]


def _constant_slack(constraint: LinearConstraint) -> float:
    """The slack of a constraint with no terms, whose left-hand side is 0."""
    rhs = float(constraint.rhs)
    if constraint.op == "<=":
        return rhs
    if constraint.op == ">=":
        return -rhs
    return -abs(rhs)


def _holds(constraint: LinearConstraint) -> bool:
    """Whether a constraint with no terms holds: ``0 op rhs``, exactly."""
    if constraint.op == "<=":
        return 0 <= constraint.rhs
    if constraint.op == ">=":
        return 0 >= constraint.rhs
    return constraint.rhs == 0


def _pyomo_model(program: LinearProgram) -> _Built:
    model = pyo.ConcreteModel()
    variables: dict[str, Any] = {}
    for variable in program.variables:
        var = pyo.Var(
            domain=_DOMAINS[variable.type],
            bounds=(
                None if variable.lower is None else float(variable.lower),
                None if variable.upper is None else float(variable.upper),
            ),
        )
        model.add_component(f"v_{len(variables)}", var)
        variables[variable.id] = var
    coefficients = program.objective.linear
    model.objective = pyo.Objective(
        expr=pyo.quicksum(
            float(coefficients.get(name, 0)) * var for name, var in variables.items()
        ),
        sense=_SENSES[program.objective.sense],
    )
    constraints: dict[str, Any] = {}
    for constraint in program.constraints:
        if not constraint.linear:
            continue
        body = pyo.quicksum(
            float(coefficient) * variables[name] for name, coefficient in constraint.linear.items()
        )
        rhs = float(constraint.rhs)
        if constraint.op == "<=":
            expression = body <= rhs
        elif constraint.op == ">=":
            expression = body >= rhs
        else:
            expression = body == rhs
        component = pyo.Constraint(expr=expression)
        model.add_component(f"c_{len(constraints)}", component)
        if constraint.id in constraints:
            # A generated constraint named like a model's would overwrite it (review of PR
            # #377); every generated name comes from generated_name, so this never happens.
            raise ValueError(f"the program names the constraint {constraint.id!r} twice")
        constraints[constraint.id] = component
    return _Built(model, variables, constraints)


def generated_name(label: str) -> str:
    """The name of a constraint Ithax adds for a solve (a trade-off's bound, #349): it
    starts with ``#``, which no identifier and no expanded name holds, so it never meets a
    model's constraint (review of PR #377)."""
    return f"#{label}"


def _solve_once(model: _PyomoModel, options: Mapping[str, object]) -> _PyomoResults:
    """One HiGHS solve of ``model`` with HiGHS options ``options``; Pyomo's results."""
    opt = SolverFactory(_SOLVER)
    if not opt.available():
        raise SolverStopped("unavailable")
    return opt.solve(
        model,
        load_solutions=False,
        raise_exception_on_nonoptimal_result=False,
        tee=False,
        solver_options=dict(options),
    )


def _status(results: _PyomoResults, integer: bool = False) -> Status | None:
    """The status of a solve. A limit reached with a plan is ``feasible`` only for a program
    with an integer variable, whose plans HiGHS keeps feasible; a linear program stopped by a
    limit may hold a basis that breaks a constraint, so it has no status."""
    found = results.incumbent_objective is not None
    if integer and found and results.termination_condition in _LIMITS:
        return "feasible"
    return _STATUSES.get(results.termination_condition)


def exact_gap(results: _PyomoResults, continuous: bool) -> Fraction | None:
    """HiGHS's relative gap, |incumbent - bound| / |incumbent|, computed exactly from the
    two floats (0 for a linear program); ``None`` without a finite bound, or for an
    incumbent of 0 with a bound that is not. Exact, so the comparison with ``PROVEN_GAP``
    cannot be turned by rounding (review of PR #375)."""
    if continuous:
        return Fraction(0)
    incumbent, bound = results.incumbent_objective, results.objective_bound
    if incumbent is None or bound is None or not math.isfinite(bound):
        return None
    if incumbent == 0:
        return Fraction(0) if bound == 0 else None
    return abs(Fraction(incumbent) - Fraction(bound)) / abs(Fraction(incumbent))


def reported(exact: Fraction | None) -> float | None:
    """The float ``summary.json`` reports for an exact number: ``None`` for ``None``, or
    for one beyond the largest float, about 1.8e308 (review of PR #375: an incumbent of
    1e-300 with a bound of 1e10). Every exact number the engine reports passes through
    here; ``tests/test_conventions.py`` finds a ``float()`` of one anywhere else."""
    if exact is None:
        return None
    try:
        return float(exact)
    except OverflowError:
        return None


def _gap(results: _PyomoResults, continuous: bool) -> float | None:
    """``exact_gap`` as the float ``summary.json`` reports."""
    return reported(exact_gap(results, continuous))


def options_for(settings: SolverSettings) -> dict[str, object]:
    """HiGHS's options for a model's ``solver`` settings (#347): ``time_limit`` in seconds
    and ``mip_rel_gap``."""
    options: dict[str, object] = {}
    if settings.time_limit is not None:
        options["time_limit"] = float(settings.time_limit)
    if settings.mip_gap is not None:
        options["mip_rel_gap"] = float(settings.mip_gap)
    return options


def _nothing(status: Status) -> Outcome:
    return Outcome(status, None, {}, {}, None)


def solve(
    program: LinearProgram,
    *,
    options: Mapping[str, object] | None = None,
    stop: Callable[[], bool] = lambda: False,
    probe: bool = True,
) -> Outcome:
    """Solves ``program`` with HiGHS; ``options`` are HiGHS options for every solve (the
    adapter passes none). ``stop`` is asked before each alternate-optimum probe, and a
    probe is not started once it is true (review of PR #178: a run's cancel); the outcome
    then says no alternate. ``SolverStopped`` when HiGHS gives no answer of the three."""
    if not all(_holds(item) for item in program.constraints if not item.linear):
        return _nothing("infeasible")
    continuous = all(variable.type == "continuous" for variable in program.variables)
    constant = {item.id: _constant_slack(item) for item in program.constraints if not item.linear}
    if not program.variables:
        cleaned = {
            item.id: clean(constant[item.id], float(item.rhs)) for item in program.constraints
        }
        # A program with no variables is a linear one: its gap is 0 (review of PR #375).
        return Outcome("optimal", 0.0, {}, cleaned, dict.fromkeys(constant, 0.0), gap=0.0)
    built = _pyomo_model(program)
    given = dict(options or {})
    results = _solve_once(built.model, given)
    if results.termination_condition == TerminationCondition.infeasibleOrUnbounded:
        results = _solve_once(built.model, {**given, **_PRESOLVE_OFF})
    status = _status(results, integer=not continuous)
    if status is None:
        raise SolverStopped(results.termination_condition.name)
    if status not in ("optimal", "feasible"):
        return _nothing(status)
    exact = exact_gap(results, continuous)
    gap = reported(exact)
    if status == "optimal" and (exact is None or exact > Fraction(PROVEN_GAP)):
        status = "feasible"
    loader = results.solution_loader
    loader.load_vars()
    values = _reported_values(program, built)
    slacks = {
        item.id: clean(_slack(item, built, constant), _size(item.linear, values, float(item.rhs)))
        for item in program.constraints
    }
    duals: dict[str, float] | None = None
    if continuous and status == "optimal":
        # An integer program has none: get_duals() raises NoDualsError for it.
        found = loader.get_duals()
        duals = {
            item.id: clean(float(found[built.constraints[item.id]])) if item.linear else 0.0
            for item in program.constraints
        }
    objective = clean(
        float(pyo.value(built.model.objective)), _size(program.objective.linear, values)
    )
    found = Outcome(status, objective, values, slacks, duals, gap=gap)
    if status == "feasible" or not probe:  # nor are a trade-off's points (#349)
        return found
    return replace(found, alternate=_has_alternate(program, found, given, stop))


def _reported_values(program: LinearProgram, built: _Built) -> dict[str, float]:
    """Each variable's value as reported (#76): an integer or binary one rounded, any other
    cleaned; set back into the Pyomo model, so the slacks and the objective are read at
    the values reported."""
    values: dict[str, float] = {}
    for variable in program.variables:
        var = built.variables[variable.id]
        raw = float(pyo.value(var))
        value = float(round(raw)) if variable.type != "continuous" else clean(raw)
        var.set_value(value, skip_validation=True)
        values[variable.id] = value
    return values


def _slack(constraint: LinearConstraint, built: _Built, constant: Mapping[str, float]) -> float:
    if not constraint.linear:
        return constant[constraint.id]
    data = built.constraints[constraint.id]
    if constraint.op == "<=":
        return float(data.uslack())
    if constraint.op == ">=":
        return float(data.lslack())
    return float(data.slack())


# --- alternate optima (#176; docs/research/m13-alternate-optima.md) --------------------------


def probe_weights(count: int) -> list[float]:
    """The square roots of the first ``count`` square-free integers (2, 3, 5, 6, 7, 10, ...):
    linearly independent over the rationals (Besicovitch, 1940), so no difference between
    two plans of a model with rational data is orthogonal to them."""
    weights: list[float] = []
    number = 1
    while len(weights) < count:
        number += 1
        if all(number % (root * root) for root in range(2, math.isqrt(number) + 1)):
            weights.append(math.sqrt(number))
    return weights


def is_alternate(program: LinearProgram, outcome: Outcome, values: Mapping[str, float]) -> bool:
    """Whether ``values`` are a second plan of ``outcome``'s objective: the objective at
    them within ``TIGHT_TOLERANCE`` of it (relative above 1; a strictly better plan is not
    an alternate), and some variable different, an integer or binary one by its rounded
    value, a continuous one by more than ``TIGHT_TOLERANCE`` (relative above 1)."""
    assert outcome.objective is not None
    linear = program.objective.linear
    reached = math.fsum(float(linear.get(name, 0)) * value for name, value in values.items())
    if abs(reached - outcome.objective) > TIGHT_TOLERANCE * max(1.0, abs(outcome.objective)):
        return False
    for variable in program.variables:
        mine, other = outcome.values[variable.id], values[variable.id]
        if variable.type != "continuous":
            if round(other) != round(mine):
                return True
        elif abs(other - mine) > TIGHT_TOLERANCE * max(1.0, abs(mine)):
            return True
    return False


def _has_alternate(
    program: LinearProgram,
    outcome: Outcome,
    options: Mapping[str, object],
    stop: Callable[[], bool],
) -> bool:
    """Over the plans no worse than ``outcome``'s objective, minimize and then maximize
    the probe ``probe_weights`` times the variables; a second plan of the same objective,
    or an unbounded probe (an unbounded optimal set), is an alternate optimum. A probe
    that ends otherwise is no evidence. At most two more HiGHS solves, each started only
    while ``stop`` is false."""
    assert outcome.objective is not None
    built = _pyomo_model(program)
    model = built.model
    goal = pyo.quicksum(
        float(program.objective.linear.get(name, 0)) * var for name, var in built.variables.items()
    )
    worst = outcome.objective
    model.optimal = pyo.Constraint(
        expr=goal <= worst if program.objective.sense == "minimize" else goal >= worst
    )
    model.objective.deactivate()
    weights = probe_weights(len(built.variables))
    direction = pyo.quicksum(
        w * var for w, var in zip(weights, built.variables.values(), strict=True)
    )
    for sense in (pyo.minimize, pyo.maximize):
        if stop():
            return False
        model.probe = pyo.Objective(expr=direction, sense=sense)
        results = _solve_once(model, options)
        model.del_component("probe")
        if results.termination_condition == TerminationCondition.unbounded:
            return True
        if _status(results) != "optimal":
            continue
        results.solution_loader.load_vars()
        values = {name: float(pyo.value(var)) for name, var in built.variables.items()}
        if is_alternate(program, outcome, values):
            return True
    return False
