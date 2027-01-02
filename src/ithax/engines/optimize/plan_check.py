"""Whether a plan, at the values reported, meets the model's own limits (#787; spec 2
"Mathematical optimization in the model file", "Plan check"), for both optimization
adapters: plain arithmetic, apart from the solvers.

A solver accepts a yes/no variable within its tolerance of a whole number. Reported rounded,
2.9e-7 becomes 0, and under ``ship <= 1e8 open`` that takes 29 units of room away. So every
row and every bound is read again at the values reported. A row is broken when it is missed
by more than ``NOISE_ULPS`` units in the last place of its largest number and the larger of:

- ``PLAN_TOLERANCE``, in the row multiplied by ``row_scale``: one whose largest coefficient is
  below ``SMALL_ROW`` is brought to about 1, so a row in tiny numbers is judged in them. A very
  large coefficient buys no room;
- ``PLAN_TOLERANCE`` times its largest term with a continuous variable, whose value a solver
  gives to a relative precision; a term of whole numbers is exact."""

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

__all__ = [
    "PLAN_TOLERANCE",
    "SMALL_ROW",
    "PlanBroken",
    "Term",
    "bounds_hold",
    "plan_holds",
    "rounding",
    "row_holds",
    "row_scale",
]

#: How far a plan may miss a limit, relative to the numbers the module's docstring names: the
#: larger of HiGHS's default tolerances, 1e-7 (a row) and 1e-6 (a whole number), and SCIP's.
PLAN_TOLERANCE = 1e-6
#: A row whose largest coefficient is below this is judged multiplied up, and given to a solver
#: so where it needs it: the solvers' tolerances are absolute, and HiGHS takes a coefficient of
#: 1e-9 or less as 0 (``small_matrix_value``).
SMALL_ROW = 1e-3
#: Both solvers take a right-hand side of this size as infinite.
_INFINITE = 1e20


class PlanBroken(RunIssue):
    """The solver has no plan that meets the model's own limits, or, ``endless``, one whose goal
    is what it says (#853): the run fails with E524."""

    def __init__(self, solver: str, endless: bool = False) -> None:
        self.solver, self.endless = solver, endless
        super().__init__(
            Issue(
                code="E524",
                component=None,
                path="/objective",
                message=f"{solver} found no best plan: the goal has no value, or no end, near "
                "some plan within the limits, as a logarithm of 0 or a division by 0 has.",
                hint="Keep the formula away from there, for example with a lower bound above 0 on "
                "what stands under the logarithm or the division.",
            )
            if endless
            else Issue(
                code="E524",
                component=None,
                path="/constraints",
                message=f"{solver} found no plan that meets the model's own limits, whose "
                "numbers are too large or too far apart for it, so no plan is reported.",
                hint="A very large number in a limit, such as 1e8 beside a yes/no decision, is "
                "the usual cause: use the smallest number that still leaves room for any plan.",
            )
        )

    def __reduce__(self) -> tuple[type[PlanBroken], tuple[str, bool]]:
        return PlanBroken, (self.solver, self.endless)


@dataclass(frozen=True)
class Term:
    """One term of a row: ``coefficient`` times ``value``; ``exact`` for a whole variable."""

    coefficient: float
    value: float
    exact: bool


def row_scale(coefficients: Iterable[float], rhs: float, below: float = SMALL_ROW) -> float:
    """The power of two that brings a row whose coefficients are all under ``below`` (at most
    1) to a largest one between 1 and 2; 1 for any other row, and where the scaled right-hand
    side would be infinite to a solver."""
    largest = max(map(abs, coefficients), default=0.0)
    if not 0.0 < largest < below:
        return 1.0
    scale = math.ldexp(1.0, min(1 - math.frexp(largest)[1], 1023))
    return scale if abs(rhs * scale) < _INFINITE else 1.0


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
    scale = row_scale((term.coefficient for term in terms), rhs)
    drawn = [n for n, term in zip(numbers, terms, strict=True) if not term.exact]
    size = max(*numbers, abs(Fraction(rhs)), Fraction(0))
    noise = size * NOISE_ULPS * Fraction(sys.float_info.epsilon)
    return missed - noise <= Fraction(PLAN_TOLERANCE) * max((1 / Fraction(scale), *drawn))


def rounding(values: Mapping[str, float]) -> float:
    """``NOISE_ULPS`` units in the last place of a plan's largest value: a solver finds a small
    value as the difference of the large ones."""
    return max(map(abs, values.values()), default=0.0) * NOISE_ULPS * sys.float_info.epsilon


def bounds_hold(variables: Iterable[Variable], values: Mapping[str, float]) -> bool:
    """Whether each variable is within its bounds, to ``PLAN_TOLERANCE`` of the bound
    (relative above 1) and the plan's ``rounding``."""
    noise = rounding(values)
    for variable in variables:
        value = values[variable.id]
        for bound, sign in ((variable.lower, -1.0), (variable.upper, 1.0)):
            if bound is None:
                continue
            limit = float(bound)
            if sign * (value - limit) > PLAN_TOLERANCE * max(1.0, abs(limit)) + noise:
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
