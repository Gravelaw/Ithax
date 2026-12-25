"""Whether a system dynamics run's step was short enough (spec 5 "Steps that are too long";
#805).

The adapter runs each scenario again at half the step. ``moved`` compares the key numbers of
the two runs, ``step_issue`` is the W212 that gives both, and ``overshoot`` finds the mark a
step too long leaves on values that grew: a stock that went past its balance and back, each
time further.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from fractions import Fraction
from typing import Any

import numpy as np

from ithax.engines.stepped import TAIL, Recorder
from ithax.model.issues import Issue, pointer
from ithax.model.sd_expressions import Binary, Expr, Name, Negate, Number, Param
from ithax.model.steps import shorter_step, step_share

__all__ = [
    "COMPARED",
    "TOLERANCE",
    "Moved",
    "as_record",
    "in_steps",
    "moved",
    "overshoot",
    "share_for",
    "step_issue",
    "terms",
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


def moved(
    scenario: str,
    measures: Sequence[str],
    run: Recorder,
    half: Recorder,
    added: Sequence[Terms] = (),
) -> list[Moved]:
    """The key numbers that moved by more than ``TOLERANCE``, the furthest first. ``added``
    gives what each measure adds up (``terms``), by the positions' component ids."""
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
            if apart > TOLERANCE * (size / 2) and apart > rounding / 2:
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


def share_for(growth: float | None, moved_by: float = 0.0) -> int:
    """How many times shorter a step to suggest. A stock whose changes grow ``growth`` times
    with alternating sign changes at ``1 + growth`` of itself per step, which should be
    ``CLOSE``; otherwise Euler's error falls as the step does, so the largest move says it."""
    needed = (1 + growth) / CLOSE if growth is not None else MARGIN * moved_by / TOLERANCE
    return step_share(min(needed, MOST))


def in_steps(step: Fraction, unit: str, share: int) -> str:
    """The hint's words for a step ``share`` times shorter."""
    return f"Divide the experiment's 'time_step' by {share}, to {shorter_step(step, share, unit)}"


def step_issue(record: Mapping[str, Any], step: Fraction, unit: str, method: str) -> Issue | None:
    """W212 from what the run recorded (``as_record``); ``None`` when no number moved."""
    stopped, items = record["stopped"], [Moved(**item) for item in record["moved"]]
    if not stopped and not items:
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
        parts.append(f"halving the step moves key numbers by more than 1%: {shown}{more}")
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
        hint=(
            "See whether the expression named has a value at every time; if it does, "
            "the step is too long."
            if record["share"] is None
            else in_steps(step, unit, record["share"]) + ", and run again; the numbers can be "
            "trusted once halving the step no longer moves them."
        ),
    )


def as_record(
    experiment: int, found: Sequence[Moved], stopped: str | None, growth: float | None
) -> dict[str, Any]:
    """What the run writes for ``step_issue``: the measures that moved furthest, how many
    moved, why a half-step run stopped, and the share of the step to suggest."""
    ordered = sorted(found, key=lambda item: -item.share)
    shown: dict[tuple[str, str], Moved] = {}  # each measure's furthest
    for item in ordered:
        shown.setdefault((item.scenario, item.metric.rpartition(".")[0]), item)
    # A half-step run that stopped where nothing had moved or swung gives no size to go by.
    known = bool(ordered) or growth is not None
    share = share_for(growth, ordered[0].share if ordered else 0.0) if known else None
    return {
        "experiment": experiment,
        "count": len(ordered),
        "moved": [asdict(item) for item in list(shown.values())[:_SHOWN]],
        "stopped": stopped,
        "share": share,
    }
