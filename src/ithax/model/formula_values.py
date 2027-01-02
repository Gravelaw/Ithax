"""What the numbers of a written-out ``expression`` come to where no variable stands, and why a part
has no value whatever is decided (spec 1 "Nonlinear expressions"; #853)."""

from __future__ import annotations

import math

from ithax.model.model import Expression

__all__ = ["no_value"]


class _NoValueError(Exception):
    """A part with no value; the message says why, to follow the name of what holds it."""


def no_value(node: Expression) -> str:
    """Why a part of ``node`` has no value, such as "divides by 0"; empty when each has one or
    depends on a variable."""
    try:
        _number(node)
    except _NoValueError as problem:
        return str(problem)
    return ""


def _number(node: Expression) -> float | None:
    """The value of ``node``, or ``None`` where it depends on a variable."""
    if node.kind == "number":
        return float(node.number or 0)
    if node.kind == "variable":
        return None
    values = [_number(item) for item in node.args]
    if node.kind == "divide" and values[1] == 0:
        raise _NoValueError("divides by 0")
    known = [value for value in values if value is not None]
    if len(known) < len(values):
        return None
    try:
        value = _worked_out(node.kind, known)
    except OverflowError:
        value = math.inf
    if not math.isfinite(value):
        raise _NoValueError("has a part whose number is too large")
    return value


def _worked_out(kind: str, values: list[float]) -> float:
    first = values[0]
    if kind == "sum":
        return sum(values)
    if kind == "product":
        return math.prod(values)
    if kind == "divide":
        return first / values[1]
    if kind == "power":
        if first == 0 and values[1] < 0:
            raise _NoValueError("raises 0 to a power below 0")
        if first < 0 and not values[1].is_integer():
            raise _NoValueError(f"raises {first:g}, which is below 0, to the power {values[1]:g}")
        return math.pow(first, values[1])
    if kind == "log" and first <= 0:
        raise _NoValueError(f"takes the logarithm of {first:g}, which is not above 0")
    if kind == "sqrt" and first < 0:
        raise _NoValueError(f"takes the square root of {first:g}, which is below 0")
    if kind == "abs":
        return abs(first)
    return float(getattr(math, kind)(first))
