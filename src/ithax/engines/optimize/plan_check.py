"""Whether a plan, at the values reported, meets the model's own limits (#787; spec 2
"Mathematical optimization in the model file", "Plan check"), for both optimization
adapters: plain arithmetic, apart from the solvers.

A solver accepts a yes/no variable within its tolerance of a whole number. Reported rounded,
2.9e-7 becomes 0, and under ``ship <= 1e8 open`` that takes 29 units of room away. So every
row and every bound is read again at the values reported. A row is broken when it is missed
by more than the largest of:

- ``PLAN_TOLERANCE`` times its largest coefficient, or times 1 when that is smaller: a row in
  tiny numbers is judged in them, and a very large coefficient buys no room;
- ``PLAN_TOLERANCE`` times its largest term with a continuous variable, whose value a solver
  gives to a relative precision; a term of whole numbers is exact;
- ``NOISE_ULPS`` units in the last place of its largest number."""

from __future__ import annotations

import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

from ithax.engines.adapter import RunIssue
from ithax.engines.optimize.values import NOISE_ULPS
from ithax.model.issues import Issue
from ithax.model.model import LinearProgram, Variable

__all__ = ["PLAN_TOLERANCE", "PlanBroken", "Term", "bounds_hold", "plan_holds", "row_holds"]

#: How far a plan may miss a limit, relative to the numbers the module's docstring names: the
#: larger of HiGHS's default tolerances, 1e-7 (a row) and 1e-6 (a whole number), and SCIP's.
PLAN_TOLERANCE = 1e-6


class PlanBroken(RunIssue):
    """No plan the solver gave meets the model's own limits: the run fails with E524."""

    def __init__(self, solver: str) -> None:
        self.solver = solver
        super().__init__(
            Issue(
                code="E524",
                component=None,
                path="/constraints",
                message=f"{solver} found only plans that break one of the model's own limits, "
                "so no plan is reported.",
                hint="A very large number in a limit, such as 1e8 beside a yes/no decision, is "
                "the usual cause: use the smallest number that never binds when it should not.",
            )
        )

    def __reduce__(self) -> tuple[type[PlanBroken], tuple[str]]:
        return PlanBroken, (self.solver,)


@dataclass(frozen=True)
class Term:
    """One term of a row: ``coefficient`` times ``value``; ``exact`` for a whole variable."""

    coefficient: float
    value: float
    exact: bool


def _exact(term: Term) -> Fraction:
    return Fraction(term.coefficient) * Fraction(term.value)


def row_holds(terms: Sequence[Term], op: str, rhs: float) -> bool:
    """Whether the sum of ``terms`` ``op`` ``rhs`` holds within the module's tolerance."""
    products = [term.coefficient * term.value for term in terms]
    # Fast where no sum can leave the floats; otherwise the same test in exact numbers.
    limit = sys.float_info.max / (len(terms) + 1)
    if all(abs(number) < limit for number in (*products, rhs)):
        over = Fraction(math.fsum((*products, -rhs)))
    else:
        over = sum(map(_exact, terms), -Fraction(rhs))
    missed = {"<=": over, ">=": -over, "==": abs(over)}[op]
    if missed <= 0:
        return True
    numbers = [abs(_exact(term)) for term in terms]
    largest = max((abs(term.coefficient) for term in terms), default=0.0)
    drawn = [n for n, term in zip(numbers, terms, strict=True) if not term.exact]
    size = max(*numbers, abs(Fraction(rhs)), Fraction(0))
    return missed <= max(
        Fraction(PLAN_TOLERANCE) * Fraction(min(1.0, largest)),
        Fraction(PLAN_TOLERANCE) * max(drawn, default=Fraction(0)),
        size * NOISE_ULPS * Fraction(sys.float_info.epsilon),
    )


def bounds_hold(variables: Iterable[Variable], values: Mapping[str, float]) -> bool:
    """Whether each variable is within its bounds, to ``PLAN_TOLERANCE`` of the bound
    (relative above 1)."""
    for variable in variables:
        value = values[variable.id]
        for bound, sign in ((variable.lower, -1.0), (variable.upper, 1.0)):
            if bound is None:
                continue
            limit = float(bound)
            if sign * (value - limit) > PLAN_TOLERANCE * max(1.0, abs(limit)):
                return False
    return True


def plan_holds(program: LinearProgram, values: Mapping[str, float]) -> bool:
    """Whether ``values`` meet every bound and every linear row of ``program``."""
    if not bounds_hold(program.variables, values):
        return False
    whole = {variable.id: variable.type != "continuous" for variable in program.variables}
    return all(
        row_holds(
            [Term(float(c), values[name], whole[name]) for name, c in row.linear.items()],
            row.op,
            float(row.rhs),
        )
        for row in program.constraints
        if row.linear
    )
