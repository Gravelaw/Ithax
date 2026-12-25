"""Control charts: is a process in control? (spec 5 "Statistics, quality and money";
`docs/research/m36-statistics.md`; #949.)

Whether a point signals is worked out in fractions, from the numbers as they were typed: one that
lies on a limit, or on the centre, is not beyond it.

Three charts of NIST/SEMATECH's handbook, each a closed form: single measurements, defects
counted on each unit (c), and the share defective of each sample (p). A point signals when it
lies more than three standard deviations from the centre; the other three Western Electric rules
look for runs of points on one side of it.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Literal

from ithax.calculators.answers import Answer, Cell, Column, Table, Value
from ithax.calculators.calculator import Calculator, Citation
from ithax.calculators.fields import Choice, Field, Number, Problems, Rows, alike

__all__ = ["DEFECTIVES_CHART", "DEFECTS_CHART", "INDIVIDUALS_CHART"]

#: The mean range of two values of a normal distribution over its standard deviation (d2), as
#: the handbook prints it.
_D2 = Fraction("1.128")
#: Below this many points the handbook calls the limits of a chart trial limits.
_ENOUGH = 25
#: Below this many defects expected in a sample, three standard deviations are a rough limit.
_FEW_EXPECTED = 5
#: Fewer measurements than this cannot signal by any rule, whatever they are: one of four lies at
#: most 0.75 of all the moves together from the mean, and the limit 0.88 of them.
_CAN_SIGNAL = 5
_MOST = 5000
_MOST_NAMED = 10

#: The Western Electric rules: how many of how many points in a row lie beyond how many standard
#: deviations, on one side.
_RULES = ((1, 1, 3), (2, 3, 2), (4, 5, 1), (8, 8, 0))


def _exact(value: float) -> Fraction:
    """The number as it was typed, not the nearest one a float holds."""
    return Fraction(repr(value))


def _root(value: Fraction) -> Fraction:
    """The square root of ``value``: exact when it is a fraction, else to 128 bits, so that a
    limit near 0 loses no digits as the centre and its reach cancel."""
    whole = value.numerator * value.denominator
    return Fraction(math.isqrt(whole << 256), value.denominator << 128)


@dataclass(frozen=True)
class _Point:
    value: Fraction
    centre: Fraction
    variance: Fraction
    #: Whether a value below 0, and one above 1, is no value at all.
    counted: bool = False
    share: bool = False

    @property
    def reach(self) -> Fraction:
        return 3 * _root(self.variance)

    @property
    def lower(self) -> float | None:
        none = self.counted and self._past(self.centre, 3)
        return None if none else float(self.centre - self.reach)

    @property
    def upper(self) -> float | None:
        none = self.share and self._past(1 - self.centre, 3)
        return None if none else float(self.centre + self.reach)

    def _past(self, room: Fraction, sds: int) -> bool:
        """Whether so many standard deviations are more than ``room``."""
        return sds**2 * self.variance > room**2

    @property
    def zone(self) -> int:
        """How many of the bounds 0, 1, 2 and 3 standard deviations it lies beyond, below 0 on the
        lower side: 4 past the upper limit, 0 on the centre, -1 just below it."""
        off = self.value - self.centre
        beyond = sum(1 for sds in (0, 1, 2, 3) if off**2 > sds**2 * self.variance)
        return beyond if off > 0 else -beyond


def _signal(zones: Sequence[int], at: int, rules: Sequence[tuple[int, int, int]]) -> str | None:
    """The first rule that the point ``at`` breaks: it is beyond, and completes the run."""
    side = 1 if zones[at] > 0 else -1
    where = "above" if side > 0 else "below"
    for many, of, sds in rules:
        run = [zone * side > sds for zone in zones[max(0, at + 1 - of) : at + 1]]
        if run[-1] and sum(run) >= many:
            if many == 1:
                return f"{where} the {'upper' if side > 0 else 'lower'} limit"
            if sds == 0:
                return f"{many} in a row {where} the centre"
            plural = "deviation" if sds == 1 else "deviations"
            return f"{many} of {of} more than {sds} standard {plural} {where} the centre"
    return None


def _named(places: Sequence[int]) -> str:
    shown = ", ".join(str(at) for at in places[:_MOST_NAMED])
    more = len(places) - _MOST_NAMED
    return shown if more <= 0 else f"{shown} and {more:,} more"


@dataclass(frozen=True)
class _Notes:
    """What a chart takes for granted, and what it can and cannot tell of its points."""

    takes: str
    #: What makes signals without a cause, where that does not hold.
    otherwise: str
    #: What too few are expected of for limits three standard deviations away, and where.
    few: str | None = None
    #: Why no point can lie outside the limits.
    unable: str | None = None


def _answer(
    points: Sequence[_Point],
    rules: str,
    titles: tuple[str, str],
    notes: _Notes,
    given: tuple[tuple[Column, ...], Sequence[tuple[Cell, ...]]] = ((), ()),
) -> Answer:
    """The chart of ``points``, whose ``titles`` name one and its value; ``given`` holds more
    columns of the inputs."""
    kept = _RULES if rules == "all" else _RULES[:1]
    zones = [one.zone for one in points]
    signals = [_signal(zones, at, kept) for at in range(len(points))]
    out = [at + 1 for at, signal in enumerate(signals) if signal is not None]
    first = points[0]
    verdict = "no" if out else "yes" if notes.unable is None else "not enough data"
    values = [
        Value("verdict", "Is the process in control?", verdict, None),
        Value("signals", "Points that signal", _named(out) or "none", None),
        Value("centre", "Centre line", float(first.centre)),
    ]
    if all(one.variance == first.variance for one in points):
        values.append(Value("lower", "Lower limit", first.lower))
        values.append(Value("upper", "Upper limit", first.upper))
    columns, cells = given
    rows = tuple(
        (at + 1, *more, float(one.value), one.lower, float(one.centre), one.upper, signal)
        for at, (one, more, signal) in enumerate(
            zip(points, cells or [()] * len(points), signals, strict=True)
        )
    )
    table = Table(
        "points",
        "The chart",
        (
            Column("at", titles[0]),
            *columns,
            Column("value", titles[1]),
            Column("lower", "Lower limit"),
            Column("centre", "Centre line"),
            Column("upper", "Upper limit"),
            Column("signal", "Signal", None),
        ),
        rows,
        chart="control",
    )
    return Answer(tuple(values), (table,), tuple(_not_shown(len(points), out, rules, notes)))


def _not_shown(count: int, out: Sequence[int], rules: str, notes: _Notes) -> list[str]:
    told = [] if notes.unable is None else [notes.unable]
    if out:
        told.append(
            f"It does not say why {'a point signals' if len(out) == 1 else 'points signal'}: look "
            f"for what changed at {_named(out)}. A signal whose cause was found belongs out of "
            "the limits, so leave it out and work them out again."
        )
    elif notes.unable is None:
        told.append(
            "In control means steady, not good: it does not say that what is made meets its "
            "specification."
        )
    if count < _ENOUGH:
        told.append(
            f"With {count:,} points, fewer than {_ENOUGH}, these are trial limits, which will move "
            "as more points come in."
        )
    # Where no point can lie outside, a run may still signal: surely so of more than eight points,
    # eight of which may lie on one side of the centre. Of fewer it is said when one did.
    runs = rules == "all" and (notes.unable is None or bool(out) or count > 8)
    few = None if notes.few is None else f"Fewer than {_FEW_EXPECTED} {notes.few}"
    if few is not None and notes.unable is None:
        told.append(
            f"{few}, so the limits are rough: chance may pass one much more often, or less, than "
            "three times in a thousand."
        )
    if runs and few is not None:
        told.append(
            ("With so few, " if notes.unable is None else f"{few}, so ")
            + "runs of points on one side of the centre come up by chance: with all four rules a "
            "steady process may signal far more often than the once in 92 points of larger counts."
        )
    elif runs:
        told.append("With all four rules a steady process signals about once in 92 points.")
    elif notes.unable is None:
        told.append(
            "It looks only for points outside the limits: the other Western Electric rules find a "
            "slow drift sooner, at the price of more false alarms."
        )
    able = runs or notes.unable is None
    return [*told, f"{notes.takes}: {notes.otherwise}." if able else f"{notes.takes}."]


def _varies(problems: Problems, field: str, varies: bool, message: str, hint: str) -> bool:
    if not varies:
        problems.add(("inputs", field), message, hint)
    return varies


def _individuals(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    given = [_exact(one) for one in values["values"]]
    centre = sum(given, Fraction(0)) / len(given)
    moving = sum((abs(b - a) for a, b in itertools.pairwise(given)), Fraction(0))
    variance = (moving / (len(given) - 1) / _D2) ** 2
    same = "The measurements are all alike, so nothing shows how far chance moves one."
    finer = "Give values measured more finely, or more of them."
    if not _varies(problems, "values", not alike(values["values"]), same, finer):
        return None
    points = [_Point(value, centre, variance) for value in given]
    unable = (
        f"Fewer than {_CAN_SIGNAL} measurements cannot lie outside limits worked out from them, "
        "whatever they are: give more."
    )
    notes = _Notes(
        "It takes the values as normally distributed, and each as independent of the one before",
        "a process that wanders slowly signals without a cause",
        unable=unable if len(given) < _CAN_SIGNAL else None,
    )
    return _answer(points, values["rules"], ("Measurement", "Value"), notes)


def _defects(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    given = values["defects"]
    centre = Fraction(sum(given), len(given))
    none = "No unit has a defect, so nothing shows how many chance gives."
    if not _varies(problems, "defects", centre > 0, none, "Give more units, until some have one."):
        return None
    notes = _Notes(
        "It takes every unit as offering defects the same chance",
        "units of unlike size need a chart of defects for each area",
        few="defects are expected in a unit" if centre < _FEW_EXPECTED else None,
    )
    points = [_Point(Fraction(value), centre, centre, counted=True) for value in given]
    return _answer(points, values["rules"], ("Unit", "Defects"), notes)


def _too_small(points: Sequence[_Point], inspected: Sequence[int]) -> bool:
    """Whether no share can lie outside its limits: none of these limits lies between 0 and 1, or
    none would whatever the counts, since a sample all defective among others with none is within
    its limit unless the others hold more than 9 pieces."""
    if sum(inspected) - min(inspected) <= 9:
        return True
    return all(9 * one.variance >= max(one.centre, 1 - one.centre) ** 2 for one in points)


def _defectives(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    defective, inspected = values["defective"], values["inspected"]
    if len(defective) != len(inspected):
        message = f"There are {len(inspected):,} samples here and {len(defective):,} above."
        problems.add(("inputs", "inspected"), message, "Give the pieces inspected of each sample.")
        return None
    before = len(problems.issues)
    for at, (bad, of) in enumerate(zip(defective, inspected, strict=True)):
        if bad > of:
            message = f"Sample {at + 1} has {bad:,} defective pieces of {of:,} inspected."
            problems.add(("inputs", "defective", at), message, "Check the two numbers.")
    centre = Fraction(sum(defective), sum(inspected))
    if len(problems.issues) > before:
        return None
    every = "Every piece is" if centre > 0 else "No piece is"
    message = f"{every} defective, so nothing shows how far chance moves the share."
    hint = "Give more samples, until some pieces are defective and some are not."
    if not _varies(problems, "defective", 0 < centre < 1, message, hint):
        return None
    points = [
        _Point(Fraction(bad, of), centre, centre * (1 - centre) / of, counted=True, share=True)
        for bad, of in zip(defective, inspected, strict=True)
    ]
    fewest = min(inspected) * min(centre, 1 - centre)
    rarer = "defective" if centre <= Fraction(1, 2) else "good"
    few = f"{rarer} pieces are expected in the smallest sample"
    given = (Column("defective", "Defective"), Column("inspected", "Inspected"))
    cells = list(zip(defective, inspected, strict=True))
    unable = (
        "The samples are so small that no share can lie outside limits worked out from them: "
        "inspect more."
    )
    notes = _Notes(
        "It takes each piece as defective or not whatever its neighbours are",
        "defects that come in batches make more signals",
        few=few if fewest < _FEW_EXPECTED else None,
        unable=unable if _too_small(points, inspected) else None,
    )
    titles = ("Sample", "Share defective")
    return _answer(points, values["rules"], titles, notes, (given, cells))


_RULE_FIELD = Field(
    "rules",
    "What counts as a signal",
    Choice(
        {
            "limits": "A point outside the limits",
            "all": "All four Western Electric rules",
        }
    ),
    "The other three: 2 of 3 points beyond 2 standard deviations, 4 of 5 beyond 1, and 8 in a "
    "row on one side of the centre.",
    required=False,
    default="limits",
)


def _chart(
    kind: str,
    title: str,
    summary: str,
    fields: tuple[Field, ...],
    citation: Citation,
    example: Mapping[str, Any],
    compute: Callable[[Mapping[str, Any], Problems], Answer | None],
) -> Calculator:
    both = (*fields, _RULE_FIELD)
    rows: Literal["apart", "together"] = "together" if len(fields) > 1 else "apart"
    return Calculator(kind, title, summary, "quality", both, citation, example, compute, rows=rows)


_COUNT = Number(0, 1e9, whole=True)
_HANDBOOK = "NIST/SEMATECH e-Handbook of Statistical Methods"
_PAGES = "https://www.itl.nist.gov/div898/handbook/pmc/section3"

INDIVIDUALS_CHART = _chart(
    "individuals_chart",
    "Control chart of single measurements",
    "Whether a process measured once at a time is steady: its limits, from how far each "
    "measurement lies from the one before, and the points outside them.",
    (
        Field(
            "values",
            "Measurements",
            Rows(Number(-1e12, 1e12), _MOST, fewest=2),
            "In the order they were made.",
        ),
    ),
    Citation(
        formula=f"{_HANDBOOK}, section 6.3.2.2: mean ± 3 * mean moving range / 1.128",
        example=(
            "Section 6.3.2.2, the flow rates of ten batches: limits 45.8159 and 55.8041 around "
            "50.81, in control"
        ),
        url=f"{_PAGES}/pmc322.htm",
    ),
    {"values": [49.6, 47.6, 49.9, 51.3, 47.8, 51.2, 52.6, 52.4, 53.6, 52.1]},
    _individuals,
)

DEFECTS_CHART = _chart(
    "defects_chart",
    "Control chart of defects (c chart)",
    "Whether the defects counted on units of one size are steady, and which units have more, or "
    "fewer, than chance gives.",
    (
        Field(
            "defects",
            "Defects on each unit",
            Rows(_COUNT, _MOST, fewest=2),
            "In the order the units were made.",
        ),
    ),
    Citation(
        formula=f"{_HANDBOOK}, section 6.3.3.1: mean ± 3 * the square root of the mean",
        example=(
            "Section 6.3.3.1, the defects of 25 wafers: limits 4 and 28 around 16, and wafer 24 "
            "outside"
        ),
        url=f"{_PAGES}/pmc331.htm",
    ),
    {
        "defects": [
            *(16, 14, 28, 16, 12, 20, 10, 12, 10, 17, 19, 17, 14),
            *(16, 15, 13, 14, 16, 11, 20, 11, 19, 16, 31, 13),
        ]
    },
    _defects,
)

DEFECTIVES_CHART = _chart(
    "defectives_chart",
    "Control chart of the share defective (p chart)",
    "Whether the share of defective pieces is steady from sample to sample, with limits for each "
    "sample's own size.",
    (
        Field(
            "defective",
            "Defective pieces in each sample",
            Rows(_COUNT, _MOST, fewest=2),
            "In the order the samples were taken.",
        ),
        Field(
            "inspected",
            "Pieces inspected in each sample",
            Rows(Number(1, 1e9, whole=True), _MOST, fewest=2),
            "In the same order.",
        ),
    ),
    Citation(
        formula=f"{_HANDBOOK}, section 6.3.3.2: share ± 3 * √(share * (1 - share) / inspected)",
        example=(
            "Section 6.3.3.2, 30 wafers of 50 chips: limits .0524 and .4102 around .2313, and "
            "wafers 15 and 23 outside"
        ),
        url=f"{_PAGES}/pmc332.htm",
    ),
    {
        "defective": [
            *(12, 15, 8, 10, 4, 7, 16, 9, 14, 10, 5, 6, 17, 12, 22),
            *(8, 10, 5, 13, 11, 20, 18, 24, 15, 9, 12, 7, 13, 9, 6),
        ],
        "inspected": [50] * 30,
    },
    _defectives,
)
