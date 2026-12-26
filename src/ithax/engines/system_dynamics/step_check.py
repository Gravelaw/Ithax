"""Whether a system dynamics run's step was short enough (spec 5 "Steps that are too long";
#805).

The adapter runs each scenario again at half the step. ``moved`` compares the key numbers of
the two runs, ``step_issue`` is the W212 that gives both, and ``overshoot`` finds the mark a
step too long leaves on values that grew: a stock that went past its balance and back, each
time further.

A pulse between two steps is seen by neither run, so nothing moves. ``unseen`` finds it in the
expressions instead (#1024).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from fractions import Fraction
from itertools import pairwise
from typing import Any

import numpy as np

from ithax.engines.stepped import TAIL, Recorder
from ithax.model.exact import to_float
from ithax.model.issues import Issue, pointer
from ithax.model.sd_expressions import (
    Binary,
    Call,
    Comparison,
    Expr,
    Name,
    Negate,
    Number,
    Param,
    Time,
)
from ithax.model.steps import shorter_step, step_share

__all__ = [
    "COMPARED",
    "TOLERANCE",
    "Moved",
    "as_record",
    "in_steps",
    "instant",
    "moved",
    "overshoot",
    "share_for",
    "step_issue",
    "terms",
    "unseen",
]

#: How far a key number may move when the step is halved, as a share of the largest size its
#: measure reaches (the council's figure, SYS-1).
TOLERANCE = 0.01
#: The key numbers compared. ``time_of_max`` moves with the grid itself, so it is not one.
COMPARED = ("max", "min", "final", "mean")
#: A difference below this share of the largest thing a measure adds up is rounding.
ROUNDING = 1e-12
#: How much shorter than needed the suggested step is, since the error estimate is rough.
MARGIN = 1.25
#: What a measure adds up: components by the number each is multiplied by, and the largest
#: number written there (``terms``).
Terms = tuple[Mapping[str, float], float]
#: The largest share of a step suggested from how far the numbers moved: past it, the run was
#: too far off for its error to say how short the step must be.
MOST = 100
#: The step a rate of change is followed closely at: a tenth of the time it works in.
CLOSE = 0.1
#: Two times closer than this share of the later one are one time written in two ways, such as
#: ``$start + $duration`` beside 0.8.
SAME_TIME = 1e-9
_SHOWN = 3


@dataclass(frozen=True)
class Moved:
    """A key number at the run's step (``value``) and at half of it (``half``), and by how
    much it moved, as a share of the measure's largest size."""

    scenario: str
    metric: str
    value: float
    half: float
    share: float


def terms(expression: Expr, parameter: Callable[[str], float]) -> Terms:
    """What ``expression`` adds and takes away: each component named in a sum, by the number it
    is multiplied by there, and the largest number of the sum. ``a - b`` that should be 0 comes
    out as rounding of ``a``'s size. A product of components is no term, since it cancels
    nothing: a huge constant in the model hides no answer that is not taken from it (review of
    #805). The tree is walked with a stack, since a long sum is a deep tree."""
    named: dict[str, float] = {}
    number = 0.0
    stack: list[tuple[Expr, float]] = [(expression, 1.0)]
    while stack:  # bound: each node is taken once
        node, factor = stack.pop()
        constant = _constant(node, parameter)
        if constant is not None:
            number = max(number, _held(factor * abs(constant)))
        elif isinstance(node, Name):
            named[node.id] = max(named.get(node.id, 0.0), factor)
        elif isinstance(node, Negate):
            stack.append((node.operand, factor))
        elif isinstance(node, Binary) and node.op in ("+", "-"):
            stack += [(node.left, factor), (node.right, factor)]
        elif isinstance(node, Binary) and node.op == "*":
            left, right = _constant(node.left, parameter), _constant(node.right, parameter)
            if left is not None:
                stack.append((node.right, _held(factor * abs(left))))
            elif right is not None:
                stack.append((node.left, _held(factor * abs(right))))
    return named, number


def _constant(node: Expr, parameter: Callable[[str], float]) -> float | None:
    if isinstance(node, Number):
        return node.value
    return parameter(node.id) if isinstance(node, Param) else None


def _held(size: float) -> float:
    return min(size, 1e300)  # a finite number, which the run's input file can hold


@dataclass(frozen=True)
class _Edge:
    """A time at which a comparison with ``time`` changes, and on which side of it the time
    itself falls; ``only`` for ``==`` and ``!=``, which differ at that time alone."""

    time: float
    with_later: bool
    only: bool = False


def unseen(
    expression: Expr, parameter: Callable[[str], float], half: Fraction, length: Fraction
) -> tuple[float, float] | None:
    """The first stretch of the run, from and to, between two times at which ``expression``
    changes, that no step of length ``half`` falls in: neither run then computes the value it
    has there; or the one time of an ``==`` or ``!=``, given twice. ``None`` when each has one."""
    edges = sorted(_edges(expression, parameter), key=lambda edge: edge.time)
    inside = [edge for edge in edges if 0 <= edge.time <= length]
    for edge in inside:
        if edge.only and not _seen(edge.time, True, edge.time, True, half):
            return edge.time, edge.time
    for start, end in pairwise(edge for edge in inside if not edge.only):
        if end.time - start.time > SAME_TIME * end.time and not _seen(
            start.time, start.with_later, end.time, not end.with_later, half
        ):
            return start.time, end.time
    return None


def instant(expression: Expr, parameter: Callable[[str], float], length: Fraction) -> float | None:
    """The first time in the run that ``expression`` compares with ``==`` or ``!=``. What it gives
    there lasts one step, so its worth falls with the step, and none is short enough."""
    times = [edge.time for edge in _edges(expression, parameter) if edge.only]
    return min((time for time in times if 0 <= time <= length), default=None)


def _seen(start: float, at_start: bool, end: float, at_end: bool, half: Fraction) -> bool:
    """Whether a step of the grid falls between ``start`` and ``end``, each itself included or
    not. A step's time is the exact one correctly rounded, as the run computes it."""
    near = math.floor(Fraction(start) / half)
    for step in range(near - 1, near + 3):
        time = _nearest(step * half)
        after = time >= start if at_start else time > start
        if after:
            return time <= end if at_end else time < end
    return False


def _nearest(time: Fraction) -> float:
    return time.numerator / time.denominator


def _edges(expression: Expr, parameter: Callable[[str], float]) -> list[_Edge]:
    found: list[_Edge] = []
    stack: list[Expr | Comparison] = [expression]
    while stack:  # bound: each node is taken once
        node = stack.pop()
        if isinstance(node, Call):
            stack += node.arguments
        elif isinstance(node, Negate):
            stack.append(node.operand)
        elif isinstance(node, Binary):
            stack += [node.left, node.right]
        elif isinstance(node, Comparison):
            stack += [node.left, node.right]
            edge = _edge(node, parameter)
            if edge is not None:
                found.append(edge)
    return found


def _edge(node: Comparison, parameter: Callable[[str], float]) -> _Edge | None:
    """When the comparison changes, if both its sides are straight lines in ``time``."""
    left, right = _line(node.left, parameter), _line(node.right, parameter)
    if left is None or right is None:
        return None
    slope, start = left[0] - right[0], right[1] - left[1]
    if slope == 0:
        return None
    time = to_float(start / slope)
    if time is None:
        return None
    if node.op in ("==", "!="):
        return _Edge(time, with_later=True, only=True)
    # At the time itself ``<=`` and ``>=`` hold; later, what holds follows the slope.
    return _Edge(time, with_later=("=" in node.op) == ((node.op[0] == ">") == (slope > 0)))


def _line(expression: Expr, parameter: Callable[[str], float]) -> tuple[Fraction, Fraction] | None:
    """``expression`` as (slope, value at 0) in ``time``; ``None`` when it is no straight line
    or names a component. Its parts are put in order with a stack and worked out from the last,
    since a long sum is a deep tree."""
    ordered: list[Expr] = []
    stack = [expression]
    while stack:  # bound: each node is taken once
        node = stack.pop()
        ordered.append(node)
        if isinstance(node, Negate):
            stack.append(node.operand)
        elif isinstance(node, Binary):
            stack += [node.left, node.right]
    lines: list[tuple[Fraction, Fraction]] = []
    for node in reversed(ordered):
        if isinstance(node, Binary):
            right, left = lines.pop(), lines.pop()
            line = _joined(node.op, left, right)
        elif isinstance(node, Negate):
            slope, start = lines.pop()
            line = -slope, -start
        elif isinstance(node, Time):
            line = Fraction(1), Fraction(0)
        else:
            constant = _constant(node, parameter)
            line = None if constant is None else (Fraction(0), Fraction(constant))
        if line is None:
            return None
        lines.append(line)
    return lines[0]


def _joined(
    op: str, left: tuple[Fraction, Fraction], right: tuple[Fraction, Fraction]
) -> tuple[Fraction, Fraction] | None:
    if op in ("+", "-"):
        sign = 1 if op == "+" else -1
        return left[0] + sign * right[0], left[1] + sign * right[1]
    if op == "*" and 0 in (left[0], right[0]):
        return left[0] * right[1] + left[1] * right[0], left[1] * right[1]
    if op == "/" and right[0] == 0 and right[1] != 0:
        return left[0] / right[1], left[1] / right[1]
    return None


def moved(
    scenario: str,
    measures: Sequence[str],
    run: Recorder,
    half: Recorder,
    added: Sequence[Terms] = (),
    tolerance: float = TOLERANCE,
) -> list[Moved]:
    """The key numbers that moved by more than ``tolerance``, the
    furthest first. ``added`` gives what each measure adds up (``terms``), by the positions'
    component ids."""
    found: list[Moved] = []
    pairs = [(run.statistics(index), half.statistics(index)) for index in range(len(measures))]
    sizes = {
        measure.partition(".")[0]: max(_size(coarse), _size(fine))
        for measure, (coarse, fine) in zip(measures, pairs, strict=True)
    }
    for index, (measure, (coarse, fine)) in enumerate(zip(measures, pairs, strict=True)):
        named, number = added[index] if added else ({}, 0.0)
        operands = [_held(factor * sizes.get(name, 0.0)) for name, factor in named.items()]
        rounding = ROUNDING * max([number, *operands])
        size = _size(fine) or _size(coarse)
        for statistic in COMPARED:
            # Halved first: two floats of opposite signs can differ by more than a float holds.
            apart = abs(coarse[statistic] / 2 - fine[statistic] / 2)
            if apart > tolerance * (size / 2) and apart > rounding / 2:
                share = min(apart / (size / 2), 1e300)
                metric = f"{measure}.{statistic}"
                found.append(Moved(scenario, metric, coarse[statistic], fine[statistic], share))
    return sorted(found, key=lambda item: -item.share)


def _size(statistics: Mapping[str, float]) -> float:
    return max(abs(statistics["max"]), abs(statistics["min"]))


def overshoot(values: np.ndarray) -> float | None:
    """How many times larger each of a stock's last changes was than the one before, at the
    least, when they grew with alternating sign: Euler's step is then longer than the stock
    can follow. ``None`` when they did not. ``values`` is the stock at the last steps."""
    changes = np.diff(values[-TAIL:])
    if len(changes) < 3 or not np.all(np.isfinite(changes)) or np.any(changes == 0):
        return None
    ratios = changes[1:] / changes[:-1]
    return float(np.min(-ratios)) if np.all(ratios < -1) else None


def share_for(growth: float | None, moved_by: float = 0.0, tolerance: float = TOLERANCE) -> int:
    """How many times shorter a step to suggest. A stock whose changes grow ``growth`` times
    with alternating sign changes at ``1 + growth`` of itself per step, which should be
    ``CLOSE``; otherwise Euler's error falls as the step does, so the largest move says it."""
    needed = (1 + growth) / CLOSE if growth is not None else MARGIN * moved_by / tolerance
    return step_share(min(needed, MOST))


def in_steps(step: Fraction, unit: str, share: int) -> str:
    """The hint's words for a step ``share`` times shorter."""
    return f"Divide the experiment's 'time_step' by {share}, to {shorter_step(step, share, unit)}"


def step_issue(record: Mapping[str, Any], step: Fraction, unit: str, method: str) -> Issue | None:
    """W212 from what the run recorded (``as_record``); ``None`` when no number moved."""
    stopped, items = record["stopped"], [Moved(**item) for item in record["moved"]]
    passed = record["unseen"]
    if not stopped and not items and passed is None:
        return None
    parts = []
    if items:
        shown = "; ".join(
            f"'{item.metric}' in scenario '{item.scenario}' is {item.value:.4g}, and "
            f"{item.half:.4g} at half the step"
            for item in items
        )
        rest = record["count"] - len(items)
        more = f"; so do {rest:,} more" if rest > 0 else ""
        parts.append(
            f"halving the step moves key numbers by more than {record['tolerance']:.0%}: "
            f"{shown}{more}"
        )
    if passed is not None:
        start, end = passed["start"], passed["end"]
        when = _when(start, end)
        parts.append(
            f"the expression of '{passed['component']}' has a value of its own {when} {unit} in "
            f"scenario '{passed['scenario']}', and no step falls there, so it is left out"
        )
    if stopped:
        parts.append(f"at half the step the run stops: {stopped}")
    return Issue(
        code="W212",
        component=None,
        path=pointer("experiments", record["experiment"], "time_step"),
        message=(
            f"The results depend on the step ({method}), so they are not the model's answer: "
            + "; and ".join(parts)
            + ("" if stopped else ".")
        ),
        hint=_hint(record, step, unit),
    )


def _when(start: float, end: float) -> str:
    """The time or the stretch, with the fewest digits that tell its two ends apart."""
    if start == end:
        return f"at {start:.6g}"
    digits = next(count for count in (6, 9, 12, 17) if f"{start:.{count}g}" != f"{end:.{count}g}")
    return f"between {start:.{digits}g} and {end:.{digits}g}"


def _hint(record: Mapping[str, Any], step: Fraction, unit: str) -> str:
    passed, share, single = record["unseen"], record["share"], record["instant"]
    if single is not None:
        # Whether it is a pulse or a guard, as against dividing by zero, the numbers do not say.
        guard = (
            ""
            if share is None or (passed is not None and passed["start"] == passed["end"])
            else f" If it only guards that time, as against dividing by zero, "
            f"{in_steps(step, unit, share).replace('Divide', 'divide', 1)} instead."
        )
        return (
            f"The expression of '{single['component']}' gives a value at one time only, "
            f"{single['time']:.6g} {unit}. That lasts one step, so its worth falls with the step. "
            "If that is a pulse, give it a start and an end, as in "
            f"'if_then_else(time < 1, 0, if_then_else(time < 2, 5, 0))', and run again.{guard}"
        )
    if share is not None:
        # A pulse that no step sees moves nothing when the step is halved, so that is no sign.
        sign = "halving the step no longer moves them" if passed is None else "this warning is gone"
        again = f"and run again; the numbers can be trusted once {sign}."
        return f"{in_steps(step, unit, share)}, {again}"
    return (
        "See whether the expression named has a value at every time; if it does, "
        "the step is too long."
    )


def as_record(
    experiment: int,
    found: Sequence[Moved],
    stopped: str | None,
    growth: float | None,
    passed: Mapping[str, Any] | None = None,
    single: Mapping[str, Any] | None = None,
    tolerance: float = TOLERANCE,
) -> dict[str, Any]:
    """What the run writes for ``step_issue``: the measures that moved furthest, how many
    moved, why a half-step run stopped, the stretch no step saw (``unseen``) with the share of
    the step that would see it (``None`` for a single time), the ``instant`` an
    expression names, and the share of the step to
    suggest."""
    ordered = sorted(found, key=lambda item: -item.share)
    shown: dict[tuple[str, str], Moved] = {}  # each measure's furthest
    for item in ordered:
        shown.setdefault((item.scenario, item.metric.rpartition(".")[0]), item)
    # A half-step run that stopped where nothing had moved or swung gives no size to go by.
    known = bool(ordered) or growth is not None
    share = share_for(growth, ordered[0].share if ordered else 0.0, tolerance) if known else None
    if passed is not None and passed["share"] is not None:
        share = max(share or 0, passed["share"])
    return {
        "experiment": experiment,
        "count": len(ordered),
        "tolerance": tolerance,
        "moved": [asdict(item) for item in list(shown.values())[:_SHOWN]],
        "stopped": stopped,
        "unseen": None if passed is None else dict(passed),
        "instant": None if single is None else dict(single),
        "share": share,
    }
