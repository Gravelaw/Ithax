"""Do groups of measurements have different means? (spec 5 "Statistics, quality and money";
`docs/research/m36-statistics.md`; #948.)

statsmodels gives the test and the interval of every pair (guide rule 7): Welch's test with
Games and Howell's intervals when each group has its own spread, and the analysis of variance
with Tukey's when all have the same. The measurements are taken from the one nearest 0 and
divided by the farthest from it: no unit makes a square overflow or vanish, values far from 0 keep
their digits, and so do small ones beside a group far from them, in whatever order they come.
"""

from __future__ import annotations

import itertools
import statistics
import warnings
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ithax.calculators.answers import Answer, Column, Table, Value
from ithax.calculators.bounded import CALCULATOR_LIMITS
from ithax.calculators.calculator import Calculator, Citation
from ithax.calculators.fields import (
    Choice,
    Field,
    Group,
    Name,
    Number,
    Problems,
    Rows,
    alike,
)
from ithax.model.issues import quoted

__all__ = ["COMPARE_GROUPS", "CONFIDENCE", "MEASUREMENTS", "names_differ"]

#: A list of measurements, as every calculator of statistics takes them.
MEASUREMENTS = Rows(Number(-1e12, 1e12), 5000, fewest=2)
CONFIDENCE = Field(
    "confidence",
    "Confidence in percent",
    Number(50, 99.9),
    "How often such intervals hold the truth.",
    required=False,
    default=95,
)
#: Each pair has its own degrees of freedom, whose interval takes up to 0.17 s here and longer on a
#: slow machine: the 45 pairs of ten groups once passed the limit of 20 s there. Eight have 28.
_MOST_OF_OWN_SPREAD = 8
#: Below this many values the answer leans on the normal distribution (Minitab's rule of 15).
_FEW = 15


@dataclass(frozen=True)
class _Pair:
    first: str
    second: str
    difference: float
    low: float
    high: float
    p: float

    @property
    def farthest(self) -> float:
        return max(-self.low, self.high)

    @property
    def apart(self) -> bool:
        return self.low > 0 or self.high < 0


@dataclass(frozen=True)
class _Test:
    statistic: float
    degrees: float
    error_degrees: float
    p: float
    pairs: tuple[_Pair, ...]


def names_differ(rows: Sequence[Mapping[str, Any]], field: str, problems: Problems) -> bool:
    """Whether every row of ``field`` has a name of its own; an issue for each that has not."""
    seen: set[str] = set()
    for at, row in enumerate(rows):
        if row["name"] in seen:
            message = f"The name {quoted(row['name'])} is given twice."
            problems.add(("inputs", field, at, "name"), message, "Give each its own name.")
        seen.add(row["name"])
    return len(seen) == len(rows)


def _comparable(groups: Sequence[Mapping[str, Any]], own: bool, problems: Problems) -> bool:
    """Whether the groups vary enough, and are few enough, for the test of their spread."""
    if own and len(groups) > _MOST_OF_OWN_SPREAD:
        message = f"At most {_MOST_OF_OWN_SPREAD} groups are compared each with its own spread."
        hint = "Give fewer groups, or choose the same spread if they vary alike."
        problems.add(("inputs", "groups"), message, hint)
        return False
    constant = [at for at, group in enumerate(groups) if alike(group["values"])]
    if not own and len(constant) == len(groups):
        message = "No group's values vary, so nothing shows how far chance moves a mean."
        problems.add(("inputs", "groups"), message, "Give values measured more finely.")
        return False
    for at in constant if own else ():
        problems.add(
            ("inputs", "groups", at, "values"),
            f"The values of {quoted(groups[at]['name'])} are all alike, so nothing shows how far "
            "chance moves their mean.",
            "Give values measured more finely, or choose the same spread for every group.",
        )
    return not (own and constant)


def _tested(groups: Sequence[Mapping[str, Any]], own: bool, alpha: float) -> _Test:
    import numpy

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # its imports, and logarithms of 0 on the way to a p
        from statsmodels.stats.multicomp import pairwise_tukeyhsd
        from statsmodels.stats.oneway import anova_oneway

        data = numpy.concatenate([numpy.array(group["values"], float) for group in groups])
        data -= min(data.tolist(), key=lambda one: (abs(one), one))
        farthest = float(numpy.abs(data).max())
        data /= farthest
        places = numpy.repeat(range(len(groups)), [len(group["values"]) for group in groups])
        spread = "unequal" if own else "equal"
        overall = anova_oneway(data, places, use_var=spread)
        found = pairwise_tukeyhsd(data, places, alpha=alpha, use_var=spread)
    names = itertools.combinations([group["name"] for group in groups], 2)
    pairs = tuple(
        _Pair(*pair, middle * farthest, low * farthest, high * farthest, min(1.0, max(0.0, p)))
        for pair, middle, (low, high), p in zip(
            names,
            found.meandiffs.tolist(),
            found.confint.tolist(),
            found.pvalues.tolist(),
            strict=True,
        )
    )
    degrees, error_degrees = (float(one) for one in overall.df)
    return _Test(float(overall.statistic), degrees, error_degrees, float(overall.pvalue), pairs)


def _verdict(test: _Test, alpha: float, matters: float | None) -> str:
    within = matters is not None and all(pair.farthest <= matters for pair in test.pairs)
    if test.p < alpha or any(pair.apart for pair in test.pairs):
        return "yes, but by less than matters" if within else "yes"
    return "no" if within else "not enough data"


def _not_shown(
    groups: Sequence[Mapping[str, Any]], own: bool, test: _Test, alpha: float, verdict: str
) -> tuple[str, ...]:
    told = []
    if verdict == "not enough data":
        widest = max(test.pairs, key=lambda pair: pair.farthest)
        told.append(
            "No difference was found, which is not that the means are the same: these data leave "
            f"room for one of up to {widest.farthest:.4g} between {quoted(widest.first)} and "
            f"{quoted(widest.second)}."
        )
    apart = [pair for pair in test.pairs if pair.apart]
    if apart and test.p >= alpha:
        told.append(
            f"A difference shows in the intervals of {len(apart):,} of the {len(test.pairs):,} "
            f"pairs, such as {quoted(apart[0].first)} and {quoted(apart[0].second)}, and not in "
            f"the test of all groups together (p = {test.p:.2g}): take it as weak until more "
            "values confirm it."
        )
    if verdict.startswith("yes") and not apart:
        told.append(
            "The means are not all the same, but no pair is told apart: more values would show "
            "which differ."
        )
    told.append(
        "It does not show why means differ: unless chance decided which unit went into which group "
        "(at random), something else that differs between the groups may be the cause."
    )
    told.append("It compares means, and does not say what a single value will be.")
    fewest = min(groups, key=lambda group: len(group["values"]))
    if (count := len(fewest["values"])) < _FEW:
        told.append(
            f"With {count:,} values in {quoted(fewest['name'])}, the answer holds only if the "
            "values follow a normal distribution closely: one unusual value can change it."
        )
    if not own:
        told.extend(_uneven(groups))
    return tuple(told)


def _uneven(groups: Sequence[Mapping[str, Any]]) -> list[str]:
    ranked = sorted((statistics.stdev(group["values"]), group["name"]) for group in groups)
    (least, narrow), (most, wide) = ranked[0], ranked[-1]
    if most <= 2 * least:
        return []
    checked = least > 0 and len(groups) <= _MOST_OF_OWN_SPREAD
    advice = ": choose each group's own spread to check." if checked else ", so take it with care."
    return [
        f"The spread of {quoted(wide)} is more than twice that of {quoted(narrow)}, and this test "
        f"takes them as the same{advice}"
    ]


def _compare(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    groups, own = values["groups"], values["spread"] == "own"
    if not names_differ(groups, "groups", problems) or not _comparable(groups, own, problems):
        return None
    alpha = 1 - values["confidence"] / 100
    test = _tested(groups, own, alpha)
    verdict = _verdict(test, alpha, values["difference"])
    ends = f"of the {values['confidence']:g}% interval"
    return Answer(
        (
            Value("verdict", "Do the means differ?", verdict, None),
            Value("p", "p-value", test.p),
            Value("statistic", "F statistic", test.statistic),
            Value("degrees", "Degrees of freedom between groups", test.degrees),
            Value("error_degrees", "Degrees of freedom within groups", test.error_degrees),
        ),
        (
            Table(
                "groups",
                "Groups",
                (
                    Column("name", "Group", None),
                    Column("count", "Values"),
                    Column("mean", "Mean"),
                    Column("sd", "Standard deviation"),
                ),
                tuple(
                    (
                        group["name"],
                        len(group["values"]),
                        statistics.fmean(group["values"]),
                        statistics.stdev(group["values"]),
                    )
                    for group in groups
                ),
            ),
            Table(
                "pairs",
                "How far apart each pair is",
                (
                    Column("first", "Group", None),
                    Column("second", "Compared with", None),
                    Column("difference", "Second mean less the first"),
                    Column("low", f"Low end {ends}"),
                    Column("high", f"High end {ends}"),
                    Column("p", "p-value"),
                ),
                tuple(
                    (pair.first, pair.second, pair.difference, pair.low, pair.high, pair.p)
                    for pair in test.pairs
                ),
            ),
        ),
        _not_shown(groups, own, test, alpha, verdict),
    )


COMPARE_GROUPS = Calculator(
    kind="compare_groups",
    title="Compare groups",
    summary=(
        "Whether two or more groups of measurements have different means, by how much each pair "
        "may differ, and whether there are enough data to say."
    ),
    domain="statistics",
    fields=(
        Field(
            "groups",
            "Groups",
            Rows(
                Group((Field("name", "Name", Name()), Field("values", "Values", MEASUREMENTS))),
                20,
                2,
            ),
        ),
        Field(
            "spread",
            "Spread of the values",
            Choice(
                {
                    "own": "Each group has its own (Welch, Games-Howell)",
                    "same": "The same in every group (analysis of variance, Tukey)",
                }
            ),
            f"At most {_MOST_OF_OWN_SPREAD} groups when each has its own.",
            required=False,
            default="own",
        ),
        CONFIDENCE,
        Field(
            "difference",
            "Smallest difference that matters",
            Number(0, 1e12, above_minimum=True),
            "With it the answer may be no; without it, only yes or not enough data.",
            required=False,
        ),
    ),
    citation=Citation(
        formula=(
            "Welch's test and the analysis of variance: NIST/SEMATECH e-Handbook of Statistical "
            "Methods, sections 7.3.1 and 7.4.3; the pairs by Games and Howell (1976) or Tukey "
            "(section 7.4.7.1); worked out by statsmodels"
        ),
        example=(
            "Section 7.3.1, the assembly times of an old and a new process: means 36.0909 and "
            "32.2222, t = 2.2694 (here F, its square) with 15.5 degrees of freedom"
        ),
        url="https://www.itl.nist.gov/div898/handbook/prc/section3/prc31.htm",
    ),
    example={
        "groups": [
            {"name": "Old process", "values": [32, 37, 35, 28, 41, 44, 35, 31, 34, 38, 42]},
            {"name": "New process", "values": [36, 31, 30, 31, 34, 36, 29, 32, 31]},
        ]
    },
    compute=_compare,
    limits=CALCULATOR_LIMITS,
)
