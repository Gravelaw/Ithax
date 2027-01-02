"""Writing a plan's planning words out into plain limits (#1158; spec 2 "Mathematical
optimization in the model file", "Planning words"), which both solvers take.

``plain`` gives a program of variables and constraints alone. What it adds has a name that
starts with ``#``, as no identifier and no expanded name does, and keeps the id and the ``rhs``
of every limit, so that what an engine says of a limit is said of the one the file declares:

- a **soft** limit gets a decision for what it is missed by, which costs its penalty;
- a limit with ``when`` gets one for the room it has while it is not in force, and a row that
  takes the room away when it is. The most room it can need, the "large number", is worked out
  from the bounds of its decisions;
- a decision that is **0 or within its bounds** gets a yes/no one, 0 where it is 0;
- a number that a term reads **outside** its set stands on a decision that is always 1.

``NeedsBound`` when a decision has no bound that a large number needs. Nothing here solves
anything."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from fractions import Fraction
from types import MappingProxyType

from ithax.model.exact import reported
from ithax.model.model import LinearConstraint, LinearProgram, Variable

__all__ = ["MADE", "NeedsBound", "RoomTooLarge", "missed_names", "only_plain", "plain", "relief"]

#: What the name of a decision or a limit that ``plain`` adds starts with.
MADE = "#"
#: The decision that is always 1.
_ONE = f"{MADE}one"


class NeedsBound(Exception):
    """The large number of ``constraint``, or of the decision itself when it is 0 or within its
    bounds (``constraint`` ``None``), needs the bound ``side`` of ``variable``."""

    def __init__(self, constraint: str | None, variable: str, side: str) -> None:
        super().__init__(f"{variable} has no {side} bound")
        self.constraint = constraint
        self.variable = variable
        self.side = side


def _is_plain(program: LinearProgram) -> bool:
    """Whether ``program`` has no planning word, so that an engine can take it as it is."""
    return not (
        program.objective.added
        or any(item.or_zero for item in program.variables)
        or any(
            item.added or item.penalty is not None or item.when is not None
            for item in program.constraints
        )
    )


def only_plain(program: LinearProgram) -> None:
    """``ValueError`` where a planning word would reach an engine, which would leave it out."""
    if not _is_plain(program):
        raise ValueError("the plan has planning words, which no engine reads")


def missed_names(constraint: str) -> tuple[str, str]:
    """The decisions for what the soft ``constraint`` is missed by, above and below."""
    return f"{MADE}over {constraint}", f"{MADE}under {constraint}"


@dataclass
class _Plain:
    """The program as it is written out."""

    variables: list[Variable] = field(default_factory=list)
    constraints: list[LinearConstraint] = field(default_factory=list)
    goal: dict[str, int | float] = field(default_factory=dict)
    uses_one: bool = False

    def row(self, name: str, linear: Mapping[str, int | float], op: str, rhs: int | float) -> None:
        self.constraints.append(
            LinearConstraint(MADE + name, MappingProxyType(dict(linear)), op, rhs)  # type: ignore[arg-type]
        )


def _reach(variable: Variable) -> tuple[int | float | None, int | float | None]:
    """The least and the most ``variable`` can be."""
    low, high = variable.lower, variable.upper
    if variable.type == "binary":
        low, high = max(0, low or 0), 1 if high is None else min(1, high)
    if variable.or_zero:
        low, high = low and min(0, low), high and max(0, high)
    return low, high


def _most(row: LinearConstraint, variables: Mapping[str, Variable], way: int) -> Fraction:
    """The most that ``way``, 1 or -1, times the left side of ``row`` can be."""
    total = way * Fraction(row.added)
    for name, coefficient in row.linear.items():
        if name not in variables or not coefficient:  # E175 tells of a name that is none
            continue
        up = coefficient * way > 0
        end = _reach(variables[name])[up]
        if end is None:
            raise NeedsBound(row.id, name, "upper" if up else "lower")
        total += way * Fraction(coefficient) * Fraction(end)
    return total


class RoomTooLarge(Exception):
    """The large number of a constraint is beyond the largest float."""


def _up(number: Fraction) -> int | float:
    """``number``, a float at least as large where no float is exactly it. ``RoomTooLarge``
    where there is none."""
    if number.denominator == 1 and number <= 2**53:
        return int(number)
    near = reported(number)
    if near is not None and Fraction(near) < number:
        near = math.nextafter(near, math.inf)
    if near is None or math.isinf(near):
        raise RoomTooLarge
    return near


def relief(row: LinearConstraint, variables: Mapping[str, Variable]) -> dict[int, int | float]:
    """The large numbers of a ``row`` with ``when``: the most it can be missed by, above (1) and
    below (-1), for each side it has; 0 where no plan can miss it. Below it is one more than
    that, so that it still gives way with its ``rhs`` one higher, which the worth of a limit
    asks (#1157). ``NeedsBound``, or ``RoomTooLarge``, where there is no such number."""
    ways = {"<=": (1,), ">=": (-1,), "==": (1, -1)}[row.op]
    return {
        way: _up(max(Fraction(0), _most(row, variables, way) - way * Fraction(row.rhs) + (way < 0)))
        for way in ways
    }


def _or_zero(made: _Plain, variable: Variable) -> None:
    """``variable`` as 0 or within its bounds, by a yes/no decision."""
    low, high = _reach(replace(variable, or_zero=False))
    made.variables.append(replace(variable, or_zero=False))
    if (low is None or low <= 0) and (high is None or high >= 0):
        return  # 0 is within its bounds
    if low is None or high is None:
        raise NeedsBound(None, variable.id, "lower" if low is None else "upper")
    made.variables[-1] = replace(variable, or_zero=False, lower=min(0, low), upper=max(0, high))
    used = f"{MADE}used {variable.id}"
    made.variables.append(Variable(used, "binary", None, None))
    made.row(f"most {variable.id}", {variable.id: 1, used: -high}, "<=", 0)
    made.row(f"least {variable.id}", {variable.id: 1, used: -low}, ">=", 0)


def _constraint(
    made: _Plain, row: LinearConstraint, variables: Mapping[str, Variable], sign: int
) -> None:
    linear = dict(row.linear)
    if row.added:
        linear[_ONE] = row.added
        made.uses_one = True
    if row.penalty is not None:
        for name, way in zip(missed_names(row.id), (1, -1), strict=True):
            if row.op != (">=" if way > 0 else "<="):
                linear[name] = -way
                made.variables.append(Variable(name, "continuous", 0, None))
                made.goal[name] = sign * row.penalty
    if row.when is not None:
        switch, value = row.when
        for way, most in relief(row, variables).items():
            if not most:
                continue
            side = "above" if way > 0 else "below"
            name = f"{MADE}room {side} {row.id}"
            linear[name] = -way
            made.variables.append(Variable(name, "continuous", 0, most))
            # No room where the yes/no decision is ``value``.
            made.row(
                f"{side} {row.id}",
                {name: 1, switch: most if value else -most},
                "<=",
                most if value else 0,
            )
    made.constraints.append(
        replace(row, linear=MappingProxyType(linear), added=0, penalty=None, when=None)
    )


def plain(program: LinearProgram) -> LinearProgram:
    """``program`` with its planning words written out (module docstring); itself when it has
    none. ``NeedsBound`` when it cannot be."""
    if _is_plain(program):
        return program
    made = _Plain(goal=dict(program.objective.linear))
    for variable in program.variables:
        if variable.or_zero:
            _or_zero(made, variable)
        else:
            made.variables.append(variable)
    variables = {item.id: item for item in program.variables}
    sign = 1 if program.objective.sense == "minimize" else -1
    for row in program.constraints:
        _constraint(made, row, variables, sign)
    if program.objective.added:
        made.goal[_ONE] = program.objective.added
        made.uses_one = True
    if made.uses_one:
        made.variables.append(Variable(_ONE, "continuous", 1, 1))
    return replace(
        program,
        variables=tuple(made.variables),
        objective=replace(program.objective, linear=MappingProxyType(made.goal), added=0),
        constraints=tuple(made.constraints),
    )
