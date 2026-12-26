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

Values are cleaned of solver noise (``values.py``; #76; ``docs/research/m13-solver-values.md``): an
``integer`` or ``binary`` variable is reported rounded to its whole number (HiGHS keeps it
within its integrality tolerance of one), and every other number, a continuous value, the
objective, a slack or a dual, within ``NOISE_ULPS`` units in the last place of a whole
number is reported as that number, the units measured at the size of the numbers it is
computed from (a slack's ``rhs`` and terms, the objective's terms); no number is -0.0. The
slacks and the objective are read at the values reported, so they agree with them.

A plan is reported only when it meets the model's own limits at the values reported
(``plan_check``, #787): rounding a yes/no variable HiGHS holds at 2.9e-7 to 0 breaks a limit
such as ``ship <= 1e8 open``. ``_checked`` solves such a program again with small tolerances
(``_STRICT``), with each row of coefficients below 1 scaled up by a power of two and then as
written, and last with the whole variables fixed at their values. ``_first`` says when rows
below ``SMALL_ROW`` are scaled. When none of these plans holds, the solve ends with
``PlanBroken`` (E524), never with a status.

Two cases never reach HiGHS, because Pyomo cannot express them: a constraint with no
terms, whose left-hand side is the constant 0, is judged here (a violated one makes the
program ``infeasible``), and a program with no variables is ``optimal`` with objective 0
when every constraint holds. Every variable enters the objective, with coefficient 0 when
the objective does not name it, so that HiGHS gives a value to a variable that nothing
else uses (Pyomo would leave it unset).
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Any, Literal, TypeAlias

import pyomo.environ as pyo
from pyomo.contrib.solver.common.factory import SolverFactory
from pyomo.contrib.solver.common.results import Results, TerminationCondition

from ithax.engines.optimize.plan_check import SMALL_ROW, PlanBroken, plan_holds, rounding, row_scale
from ithax.engines.optimize.values import NOISE_ULPS, TIGHT_TOLERANCE, clean, is_tight
from ithax.model.exact import reported
from ithax.model.model import LinearConstraint, LinearProgram, SolverSettings

__all__ = [
    "DEADLINE",
    "LARGEST_COEFFICIENT",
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
    "size",
    "solve",
    "solver_version",
]

#: The ``summary.json`` statuses of spec 2 (``feasible`` from #347).
Status = Literal["optimal", "feasible", "infeasible", "unbounded"]

#: HiGHS's default ``mip_rel_gap``: the gap within which HiGHS, and spec 2, call an integer
#: program's answer optimal (HiGHS 1.16.0's option default; spec 2 "Benchmark results").
PROVEN_GAP = 1e-4

#: HiGHS refuses a program with a coefficient of a row this large (``large_matrix_value``).
LARGEST_COEFFICIENT = 1e15

#: Beside HiGHS's options: the ``time.monotonic()`` after which no solve goes on (#814).
DEADLINE = "deadline"
#: A probe for other plans may take as long as the solve it follows did, and at least this.
PROBE_S = 10.0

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
#: The second solve of a program whose first plan breaks a limit (#787): HiGHS takes no
#: tolerance below 1e-10, and at 1e-9 a yes/no variable no longer opens a limit of 1e8.
_STRICT: dict[str, object] = {
    "mip_feasibility_tolerance": 1e-9,
    "primal_feasibility_tolerance": 1e-9,
}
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

    @property
    def at_a_limit(self) -> bool:
        """Whether the solve stopped at a limit, with no plan."""
        return self.condition in {limit.name for limit in _LIMITS}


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


def size(coefficients: Mapping[str, Any], values: Mapping[str, float], *more: float) -> float:
    """The largest magnitude among ``more`` and the terms coefficient x value."""
    terms = [abs(float(c) * values[name]) for name, c in coefficients.items()]
    return max([0.0, *(abs(x) for x in more), *terms])


def solver_version() -> str:
    """HiGHS's version, as ``1.16.0``."""
    return ".".join(str(part) for part in SolverFactory(_SOLVER).version())


@dataclass(frozen=True)
class _Built:
    """A Pyomo model of a program, with its variables and its constraints that have terms,
    by id. ``scales`` holds the factor of each constraint that is not 1, and ``cost`` that of the
    objective."""

    model: _PyomoModel
    variables: dict[str, Any]
    constraints: dict[str, Any]
    scales: dict[str, float]
    cost: float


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


def _pyomo_model(program: LinearProgram, small: float = 0.0) -> _Built:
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
    cost = _cost_scale(program)
    model.objective = pyo.Objective(
        expr=pyo.quicksum(
            float(coefficients.get(name, 0)) * cost * var for name, var in variables.items()
        ),
        sense=_SENSES[program.objective.sense],
    )
    constraints: dict[str, Any] = {}
    scales: dict[str, float] = {}
    for constraint in program.constraints:
        if not constraint.linear:
            continue
        scale = row_scale(map(float, constraint.linear.values()), float(constraint.rhs), small)
        if scale != 1.0:
            scales[constraint.id] = scale
        body = pyo.quicksum(
            float(coefficient) * scale * variables[name]
            for name, coefficient in constraint.linear.items()
        )
        rhs = float(constraint.rhs) * scale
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
    return _Built(model, variables, constraints, scales, cost)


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
    given = dict(options)
    deadline = given.pop(DEADLINE, None)
    if isinstance(deadline, float):
        given = capped(given, max(0.0, deadline - time.monotonic()))
    return opt.solve(
        model,
        load_solutions=False,
        raise_exception_on_nonoptimal_result=False,
        tee=False,
        solver_options=given,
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
    two floats (0 for a linear program); ``None`` without a finite bound or a finite
    incumbent (#395), or for an incumbent of 0 with a bound that is not. Exact, so the
    comparison with ``PROVEN_GAP`` cannot be turned by rounding (review of PR #375)."""
    if continuous:
        return Fraction(0)
    return _relative_gap(results.incumbent_objective, results.objective_bound)


def _relative_gap(incumbent: float | None, bound: float | None) -> Fraction | None:
    """``exact_gap`` of a plan's objective and a bound."""
    if (
        incumbent is None
        or bound is None
        or not (math.isfinite(bound) and math.isfinite(incumbent))
    ):
        return None
    if incumbent == 0:
        return Fraction(0) if bound == 0 else None
    return abs(Fraction(incumbent) - Fraction(bound)) / abs(Fraction(incumbent))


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


def capped(options: Mapping[str, object], seconds: float) -> dict[str, object]:
    """``options`` with a ``time_limit`` of at most ``seconds``."""
    limit = options.get("time_limit")
    kept = min(limit, seconds) if isinstance(limit, float) else seconds
    return {**options, "time_limit": kept}


def _nothing(status: Status) -> Outcome:
    return Outcome(status, None, {}, {}, None)


def solve(
    program: LinearProgram,
    *,
    options: Mapping[str, object] | None = None,
    stop: Callable[[], bool] = lambda: False,
    probe: bool = True,
    on_plan: Callable[[Outcome], None] = lambda outcome: None,
) -> Outcome:
    """Solves ``program`` with HiGHS; ``options`` are HiGHS options for every solve, and
    ``DEADLINE``. ``on_plan`` is given the outcome before a probe starts (#814), and a probe
    takes no longer than the solve did, or ``PROBE_S``. ``stop`` is asked before each alternate-
    optimum probe, and a probe is not started once it is true (review of PR #178: a run's
    cancel); the outcome then says no alternate. ``SolverStopped`` when HiGHS gives no answer of
    the three."""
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
    if any(
        abs(float(coefficient)) >= LARGEST_COEFFICIENT
        for row in program.constraints
        for coefficient in row.linear.values()
    ):
        raise PlanBroken("HiGHS")
    given = dict(options or {})
    started = time.monotonic()
    answer = _checked(program, continuous, given, stop)
    took = max(PROBE_S, time.monotonic() - started)
    if answer.outcome.status != "optimal" or not probe:  # nor are a trade-off's points (#349)
        return answer.outcome
    on_plan(answer.outcome)
    probed = replace(answer, options=capped(answer.options, took))
    return replace(answer.outcome, alternate=_has_alternate(program, probed, stop))


@dataclass(frozen=True)
class _Answer:
    """One solve's outcome, how the program was given to HiGHS, and HiGHS's bound on the
    objective (``None`` when it gave none); ``small`` is ``row_scale``'s ``below``."""

    outcome: Outcome
    options: Mapping[str, object]
    small: float = SMALL_ROW
    bound: float | None = None

    @property
    def planned(self) -> bool:
        """Whether the answer has a plan."""
        return self.outcome.status in ("optimal", "feasible")


def _checked(
    program: LinearProgram,
    continuous: bool,
    given: Mapping[str, object],
    stop: Callable[[], bool],
) -> _Answer:
    """The answer whose plan meets the program's own limits (#787): ``_first``'s, else the
    first sound plan of a solve with ``_STRICT``, else of one with the whole variables fixed at
    the values found, a plan whose gap is taken to the bound of the solve before. Each of these
    is asked with every row below 1 scaled, then as written, since either alone can lose a
    model (``_first``). ``PlanBroken`` when no plan holds; ``SolverStopped`` when ``stop`` is
    true before a further solve, and when the time ends one that might have found a sound plan
    (#814)."""
    answer = _first(program, continuous, given, stop)
    if not answer.planned or _sound(program, answer):
        return answer
    strict = {**given, **_STRICT}
    ways = (1.0, 0.0) if _is_scaled(program, 1.0) else (0.0,)
    ended: _Answer | SolverStopped | None = None
    for small in ways:
        if stop():
            raise SolverStopped("cancelled")
        again = _asked(program, continuous, strict, small)
        if isinstance(again, _Answer) and again.planned:
            answer = again
            if _sound(program, answer):
                return answer
        ended = again if _out_of_time(again) else ended
    for small in () if continuous else ways:
        if stop():
            raise SolverStopped("cancelled")
        fixed = _fixed(program, answer, strict, small)
        if isinstance(fixed, _Answer):
            return fixed
        ended = fixed if _out_of_time(fixed) else ended
    if isinstance(ended, SolverStopped):
        raise ended
    raise PlanBroken("HiGHS")


def _first(
    program: LinearProgram,
    continuous: bool,
    given: Mapping[str, object],
    stop: Callable[[], bool],
) -> _Answer:
    """HiGHS's answer to the program with its rows as written, and to the program with its rows in
    small numbers scaled (``small`` of ``_pyomo_model``), when it has such a row. The better sound
    plan is taken, the one as written when they are as good. As written, a small row is lost in a
    tolerance; scaled, a large right-hand side can pass what a tolerance leaves for rounding
    (reviews of PR #866), so neither is believed alone: once one has found a plan, that the other
    finds none proves nothing. But the scaled program's ``unbounded`` is believed beside a plan. A
    broken plan is returned when there is no sound one."""
    first = _asked(program, continuous, given, 0.0)
    if not _is_scaled(program, SMALL_ROW) or _at_a_limit(first):
        return _told(first)
    second: _Answer | SolverStopped = SolverStopped("cancelled")
    if not stop():
        second = _asked(program, continuous, given, SMALL_ROW)
    if isinstance(second, _Answer) and second.outcome.status == "unbounded":
        return second  # a gain within the tolerance, as written
    plans = [found for found in (first, second) if isinstance(found, _Answer) and found.planned]
    sound = [answer for answer in plans if _sound(program, answer)]
    if len(sound) == 2:
        return sound[1] if _better(program, sound[1], sound[0]) else sound[0]
    if sound or plans:
        found = (sound or plans)[0]
        return _unproven(found) if isinstance(second, SolverStopped) else found
    # Neither has a plan: the scaled program is the closer reading, and the only one of a
    # program some of whose coefficients HiGHS took as 0.
    if isinstance(second, SolverStopped) and not _drops(program):
        return _told(second if second.condition == "cancelled" else first)
    return _told(second)


def _asked(
    program: LinearProgram, continuous: bool, given: Mapping[str, object], small: float
) -> _Answer | SolverStopped:
    """``_attempt``'s answer, or why it stopped. A plan of a program as written, some of whose
    coefficients HiGHS took as 0, may not be the best: it is only ``feasible``, and its bound
    is of another program."""
    try:
        found = _attempt(program, continuous, given, small=small)
        if not found.planned or small != 0.0 or not _drops(program):
            return found
        return _unproven(found)
    except SolverStopped as stopped:
        return stopped


def _unproven(found: _Answer) -> _Answer:
    outcome = replace(found.outcome, status="feasible", gap=None, duals=None, alternate=False)
    return replace(found, outcome=outcome, bound=None)


def _told(found: _Answer | SolverStopped) -> _Answer:
    if isinstance(found, SolverStopped):
        raise found
    return found


def _out_of_time(found: _Answer | SolverStopped | None) -> bool:
    return isinstance(found, SolverStopped) and found.condition == "maxTimeLimit"


def _at_a_limit(found: _Answer | SolverStopped) -> bool:
    return isinstance(found, SolverStopped) and found.at_a_limit


def _better(program: LinearProgram, one: _Answer, other: _Answer) -> bool:
    """Whether the plan of ``one`` is better than ``other``'s by more than ``TIGHT_TOLERANCE``
    of it, which is above what the tolerances leave between two answers for one plan; or as
    good, and proven where ``other``'s is not."""
    mine, theirs = one.outcome.objective, other.outcome.objective
    assert mine is not None and theirs is not None
    gained = theirs - mine if program.objective.sense == "minimize" else mine - theirs
    margin = TIGHT_TOLERANCE * abs(theirs)
    proven = (one.outcome.status, other.outcome.status) == ("optimal", "feasible")
    return gained > margin or (proven and gained >= -margin)


def _drops(program: LinearProgram) -> bool:
    """Whether a row that scaling changes has a coefficient of 1e-9 or less, which HiGHS takes
    as 0."""
    return any(
        0 < abs(value) <= 1e-9
        for row in program.constraints
        if _row_scale(row, SMALL_ROW) != 1.0
        for value in row.linear.values()
    )


def _is_scaled(program: LinearProgram, small: float) -> bool:
    """Whether scaling the rows below ``small`` changes one."""
    return any(_row_scale(row, small) != 1.0 for row in program.constraints)


def _cost_scale(program: LinearProgram) -> float:
    """The factor of the objective HiGHS is given, in every solve: a saving on costs in tiny
    numbers is within its absolute tolerances. No rounding of a right-hand side grows with it."""
    return row_scale(map(float, program.objective.linear.values()), 0.0)


def _row_scale(row: LinearConstraint, small: float) -> float:
    return row_scale(map(float, row.linear.values()), float(row.rhs), small)


def _sound(program: LinearProgram, answer: _Answer) -> bool:
    """Whether an answer's plan meets the program's limits."""
    return plan_holds(program, answer.outcome.values)


def _fixed(
    program: LinearProgram, answer: _Answer, options: Mapping[str, object], small: float
) -> _Answer | SolverStopped | None:
    """The best plan with each whole variable at its value in ``answer``; why the solve stopped,
    or ``None``, when there is none. It is ``optimal`` only when ``answer``'s bound, which holds
    for every plan, proves it."""
    values = answer.outcome.values
    held = tuple(
        item
        if item.type == "continuous"
        else replace(item, type="continuous", lower=values[item.id], upper=values[item.id])
        for item in program.variables
    )
    try:
        found = _attempt(replace(program, variables=held), True, options, small=small)
    except SolverStopped as stopped:
        return stopped
    if found.outcome.status != "optimal" or not _sound(program, found):
        return None
    exact = _relative_gap(found.outcome.objective, answer.bound)
    proven = exact is not None and exact <= Fraction(PROVEN_GAP)
    outcome = replace(
        found.outcome,
        status="optimal" if proven else "feasible",
        gap=reported(exact),
        duals=None,
    )
    return _Answer(outcome, options, small, answer.bound)


def _attempt(
    program: LinearProgram,
    continuous: bool,
    options: Mapping[str, object],
    *,
    small: float,
) -> _Answer:
    """One solve of ``program`` as HiGHS answers it, its plan not yet checked; one more
    without presolve when HiGHS leaves infeasible or unbounded open."""
    built = _pyomo_model(program, small)
    results = _solve_once(built.model, options)
    if results.termination_condition == TerminationCondition.infeasibleOrUnbounded:
        results = _solve_once(built.model, {**options, **_PRESOLVE_OFF})
    status = _status(results, integer=not continuous)
    if status is None:
        raise SolverStopped(results.termination_condition.name)
    if status not in ("optimal", "feasible"):
        return _Answer(_nothing(status), options, small)
    exact = exact_gap(results, continuous)
    if status == "optimal" and (exact is None or exact > Fraction(PROVEN_GAP)):
        status = "feasible"
    loader = results.solution_loader
    loader.load_vars()
    values = _reported_values(program, built)
    constant = {item.id: _constant_slack(item) for item in program.constraints if not item.linear}
    slacks = {
        item.id: clean(_slack(item, built, constant), size(item.linear, values, float(item.rhs)))
        for item in program.constraints
    }
    duals: dict[str, float] | None = None
    if continuous and status == "optimal":
        # An integer program has none: get_duals() raises NoDualsError for it.
        found = loader.get_duals()
        raw = {
            item.id: float(found[built.constraints[item.id]])
            * built.scales.get(item.id, 1.0)
            / built.cost
            if item.linear
            else 0.0
            for item in program.constraints
        }
        if not all(map(math.isfinite, raw.values())):  # a row's own numbers near 1e-308
            raise PlanBroken("HiGHS")
        duals = {name: clean(value) for name, value in raw.items()}
    objective = clean(
        float(pyo.value(built.model.objective)) / built.cost, size(program.objective.linear, values)
    )
    outcome = Outcome(status, objective, values, slacks, duals, gap=reported(exact))
    bound = results.objective_bound
    return _Answer(outcome, options, small, None if bound is None else bound / built.cost)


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
    scale = built.scales.get(constraint.id, 1.0)
    if constraint.op == "<=":
        return float(data.uslack()) / scale
    if constraint.op == ">=":
        return float(data.lslack()) / scale
    return float(data.slack()) / scale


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
    value, a continuous one by more than ``TIGHT_TOLERANCE`` (relative above 1) and the
    rounding of the plan's largest value (``rounding``)."""
    assert outcome.objective is not None
    linear = program.objective.linear
    reached = math.fsum(float(linear.get(name, 0)) * value for name, value in values.items())
    if abs(reached - outcome.objective) > TIGHT_TOLERANCE * max(1.0, abs(outcome.objective)):
        return False
    noise = rounding(values)
    for variable in program.variables:
        mine, other = outcome.values[variable.id], values[variable.id]
        if variable.type != "continuous":
            if round(other) != round(mine):
                return True
        elif abs(other - mine) > TIGHT_TOLERANCE * max(1.0, abs(mine)) + noise:
            return True
    return False


def _has_alternate(program: LinearProgram, answer: _Answer, stop: Callable[[], bool]) -> bool:
    """Over the plans no worse than ``outcome``'s objective, minimize and then maximize
    the probe ``probe_weights`` times the variables; a second plan of the same objective,
    or an unbounded probe (an unbounded optimal set), is an alternate optimum. A probe
    that ends otherwise, or whose plan breaks one of the program's limits (#787), is no
    evidence. The probes solve as ``answer`` was solved. At most two more HiGHS solves, each
    started only while ``stop`` is false."""
    outcome = answer.outcome
    assert outcome.objective is not None
    built = _pyomo_model(program, answer.small)
    model = built.model
    goal = pyo.quicksum(
        float(program.objective.linear.get(name, 0)) * built.cost * var
        for name, var in built.variables.items()
    )
    worst = outcome.objective * built.cost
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
        results = _solve_once(model, answer.options)
        model.del_component("probe")
        if results.termination_condition == TerminationCondition.unbounded:
            return True
        if _status(results) != "optimal":
            continue
        results.solution_loader.load_vars()
        values = {name: float(pyo.value(var)) for name, var in built.variables.items()}
        if is_alternate(program, outcome, values) and plan_holds(program, _whole(program, values)):
            return True
    return False


def _whole(program: LinearProgram, values: Mapping[str, float]) -> dict[str, float]:
    """``values`` with each integer or binary variable rounded, as a plan is reported."""
    return {
        item.id: values[item.id] if item.type == "continuous" else float(round(values[item.id]))
        for item in program.variables
    }
