"""How an outcome depends on factors, by least squares (spec 5 "Statistics, quality and money";
`docs/research/m36-statistics.md`; #948).

statsmodels makes the fit (guide rule 7), on columns each taken from its mean and divided by the
farthest from it: factors as unlike in size as a year and a national product, and one far from 0,
then keep their digits. The coefficients are turned back into the units given.
"""

from __future__ import annotations

import warnings
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ithax.calculators.answers import Answer, Cell, Column, Table, Value, figure
from ithax.calculators.bounded import CALCULATOR_LIMITS
from ithax.calculators.calculator import Calculator, Citation
from ithax.calculators.comparing import CONFIDENCE, MEASUREMENTS, names_differ
from ithax.calculators.fields import (
    Field,
    Group,
    Name,
    Place,
    Problems,
    Rows,
    alike,
    rounding,
)
from ithax.model.issues import quoted

__all__ = ["LINEAR_REGRESSION"]

#: The share of a factor, left by the others, below which least squares loses its effect's digits.
_LEAST_SHARE = 1e-8
#: How many roundings of the numbers given may be all that the others leave of a factor.
_ROUNDINGS = 4
#: The rounding of the fit itself, as a share of each column.
_FIT_ROUNDING = 1e-15
#: The variance inflation above which a factor's own effect cannot be told from the others'.
_INFLATED = 10
_FEW_ROWS_A_FACTOR = 10


@dataclass(frozen=True)
class _Scaled:
    """A column as ``(value - middle) / size``."""

    middle: float
    size: float
    #: How far the numbers given are rounded, as a share of ``size``.
    rounding: float
    values: Any


@dataclass(frozen=True)
class _Fit:
    #: One row for the constant and each factor: coefficient, error, low, high, t, p, inflation.
    rows: tuple[tuple[Cell, ...], ...]
    statistic: float | None
    p: float | None
    r_squared: float
    residual_sd: float
    degrees: int


def _scaled(values: Sequence[float]) -> _Scaled:
    import numpy

    column = numpy.array(values, float)
    first = column[0]
    column -= first  # first, so that a mean far from 0 loses no digits
    middle = column.mean()
    column -= middle
    size = float(numpy.abs(column).max())
    return _Scaled(float(first + middle), size, rounding(values) / size, column / size)


def _fits(values: Mapping[str, Any], problems: Problems) -> bool:
    """Whether the lists are of one length, long enough, and none is constant."""
    outcome, factors = values["outcome"]["values"], values["factors"]
    if not names_differ(factors, "factors", problems):
        return False
    lists: list[tuple[Place, Mapping[str, Any]]] = [
        (("inputs", "outcome", "values"), values["outcome"])
    ]
    lists += [(("inputs", "factors", at, "values"), one) for at, one in enumerate(factors)]
    before = len(problems.issues)
    for place, one in lists:
        name, given = quoted(one["name"]), one["values"]
        if len(given) != len(outcome):
            message = f"{name} has {len(given):,} values and the outcome {len(outcome):,}."
            problems.add(place, message, "Give one value for each row, in the same order.")
        elif alike(given):
            message = f"The values of {name} are all alike, so no effect can be seen in them."
            problems.add(place, message, "Leave it out, or give rows where it varies.")
    if len(problems.issues) == before and len(outcome) < len(factors) + 2:
        message = f"{len(factors):,} factors need at least {len(factors) + 2:,} rows."
        problems.add(lists[0][0], message, "Give more rows, or fewer factors.")
    return len(problems.issues) == before


def _left(column: _Scaled, others: Sequence[_Scaled], constant: bool) -> tuple[float, float]:
    """What least squares on ``others`` leaves of ``column``, as a root mean square, and the most
    that the rounding of the numbers given may leave: its own, and that of each of the others as
    far as its slope carries it into the column."""
    import numpy

    left, carried = column.values, 0.0
    if others or constant:
        first = [numpy.ones(len(left))] if constant else []
        columns = numpy.column_stack([*first, *(one.values for one in others)])
        slopes = numpy.linalg.lstsq(columns, left)[0]
        left = left - columns @ slopes
        left = left - columns @ numpy.linalg.lstsq(columns, left)[0]  # for its own rounding
        carried = sum(
            abs(slope) * (one.rounding + _FIT_ROUNDING)
            for slope, one in zip(slopes[len(first) :].tolist(), others, strict=True)
        )
    return _size(left), column.rounding + _FIT_ROUNDING + carried


def _size(column: Any) -> float:  # noqa: ANN401
    import numpy

    return float(numpy.sqrt(numpy.mean(column**2)))


def _shares(factors: Sequence[_Scaled]) -> tuple[list[float], int | None]:
    """The share of each factor that the others leave, and the factor to leave out: one of which
    they leave next to nothing, or only the rounding of the numbers given, as a time of day leaves
    of the time since the start."""
    shares, lost = [], []
    for at, factor in enumerate(factors):
        left, rounded = _left(factor, [*factors[:at], *factors[at + 1 :]], constant=False)
        shares.append(left / _size(factor.values))
        if shares[at] < _LEAST_SHARE or left <= _ROUNDINGS * rounded:
            lost.append(at)
    if not lost:
        return shares, None
    # Two factors that repeat each other may take any slope in the fit of a third, whose rounding
    # then looks large too: the one meant is among those of which least is left, and the last.
    least = max(_LEAST_SHARE, 100 * min(shares[at] for at in lost))
    return shares, max(at for at in lost if shares[at] <= least)


def _fitted(
    outcome: _Scaled, factors: Sequence[_Scaled], shares: Sequence[float], alpha: float
) -> _Fit:
    import numpy
    import scipy.stats

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # its imports, and a residual of 0 where the fit is exact
        from statsmodels.regression.linear_model import OLS

        columns = numpy.column_stack(
            [numpy.ones(len(outcome.values)), *(one.values for one in factors)]
        )
        fit = OLS(outcome.values, columns).fit(method="pinv")
        # The constant in the units given, and each slope still in scaled ones: ``units`` turns them
        # back at the end, so that no unit makes a square overflow or vanish on the way. The errors
        # are lengths of rows, not sums of variances that cancel where factors are nearly alike.
        back = numpy.identity(len(factors) + 1)
        back[0, 1:] = [-one.middle / one.size for one in factors]
        units = numpy.array([outcome.size, *(outcome.size / one.size for one in factors)])
        effects = back @ fit.params
        effects[0] += outcome.middle / outcome.size
        left, rounded = _left(outcome, factors, constant=True)
        if left <= rounded:
            rows = [(one, 0.0, one, one, None, None) for one in (effects * units).tolist()]
            return _Fit(_with(rows, shares), None, None, 1.0, 0.0, int(fit.df_resid))
        errors = numpy.linalg.norm(back @ fit.model.pinv_wexog, axis=1) * fit.mse_resid**0.5
        reach = scipy.stats.t.ppf(1 - alpha / 2, fit.df_resid) * errors
        ends = ((effects - reach) * units, (effects + reach) * units)
        p = 2 * scipy.stats.t.sf(numpy.abs(effects / errors), fit.df_resid)
        parts = (effects * units, errors * units, *ends, effects / errors, p)
        rows = list(zip(*(part.tolist() for part in parts), strict=True))
        sd = float(fit.mse_resid) ** 0.5 * outcome.size
        shared = max(0.0, float(fit.rsquared))  # below 0 by rounding, where nothing is explained
        overall = (max(0.0, float(fit.fvalue)), min(1.0, float(fit.f_pvalue)), shared)
        return _Fit(_with(rows, shares), *overall, sd, int(fit.df_resid))


def _with(
    rows: Sequence[tuple[Cell, ...]], shares: Sequence[float]
) -> tuple[tuple[Cell, ...], ...]:
    """``rows`` with the variance inflation of each factor: its squares over those left of it."""
    inflation = (None, *(share**-2 for share in shares))
    return tuple((*row, one) for row, one in zip(rows, inflation, strict=True))


def _named(names: Sequence[str]) -> str:
    """At most three of ``names``, and how many more."""
    shown = ", ".join(quoted(name) for name in names[:3])
    return shown if len(names) <= 3 else f"{shown} and {len(names) - 3:,} more"


def _not_shown(factors: Sequence[Mapping[str, Any]], fit: _Fit, alpha: float) -> tuple[str, ...]:
    names, rows = [one["name"] for one in factors], len(factors[0]["values"])
    told = []
    if fit.p is None:
        told.append(
            "The fit goes through every row exactly, so nothing shows how far chance moves it: "
            "check that the outcome was measured and not worked out from the factors."
        )
    tangled = [name for name, row in zip(names, fit.rows[1:], strict=True) if _above(row[6])]
    if tangled:
        told.append(
            f"The effect of {_named(tangled)} is known only roughly, since the other factors "
            "nearly give the same values: leave one out, or give rows where they differ."
        )
    unclear = [
        name
        for name, row in zip(names, fit.rows[1:], strict=True)
        if isinstance(row[5], float) and row[5] >= alpha and name not in tangled
    ]
    if unclear:
        told.append(f"{_named(unclear)} may have an effect that these rows are too few to show.")
    ranges = [
        f"{quoted(one['name'])} below {figure(min(one['values']))} or "
        f"above {figure(max(one['values']))}"
        for one in factors[:3]
    ]
    others = "" if len(factors) <= 3 else ", and so for the other factors"
    told.append(f"It says nothing of {', '.join(ranges)}{others}: no row was there.")
    told.append(
        "It does not show that a factor is the cause: unless the factors were set in an order "
        "decided by chance, something else may move them and the outcome together."
    )
    told.append("It fits straight lines, and does not look for curves or factors acting together.")
    if rows < _FEW_ROWS_A_FACTOR * len(factors):
        plural = "factor" if len(factors) == 1 else "factors"
        told.append(
            f"With {rows:,} rows for {len(factors)} {plural}, fewer than {_FEW_ROWS_A_FACTOR} "
            "each, the fit may follow chance, and R squared looks better than it is."
        )
    return tuple(told)


def _above(inflation: Cell) -> bool:
    return isinstance(inflation, float) and inflation > _INFLATED


def _regress(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    if not _fits(values, problems):
        return None
    factors, alpha = values["factors"], 1 - values["confidence"] / 100
    scaled = [_scaled(one["values"]) for one in factors]
    shares, at = _shares(scaled)
    if at is not None:
        message = f"The other factors give the values of {quoted(factors[at]['name'])}."
        hint = "Leave it out: its effect cannot be told from theirs."
        problems.add(("inputs", "factors", at, "values"), message, hint)
        return None
    fit = _fitted(_scaled(values["outcome"]["values"]), scaled, shares, alpha)
    ends = f"of the {values['confidence']:g}% interval"
    names = ("Constant", *(one["name"] for one in factors))
    return Answer(
        (
            Value("r_squared", "R squared, the share of the variation explained", fit.r_squared),
            Value("residual_sd", "Residual standard deviation", fit.residual_sd),
            Value("degrees", "Residual degrees of freedom", fit.degrees),
            Value("statistic", "F statistic of all factors together", fit.statistic),
            Value("p", "p-value of all factors together", fit.p),
        ),
        (
            Table(
                "coefficients",
                f"What {quoted(values['outcome']['name'])} changes by when a factor rises by 1",
                (
                    Column("name", "Factor", None),
                    Column("coefficient", "Coefficient"),
                    Column("error", "Standard error"),
                    Column("low", f"Low end {ends}"),
                    Column("high", f"High end {ends}"),
                    Column("t", "t"),
                    Column("p", "p-value"),
                    Column("inflation", "Variance inflation"),
                ),
                tuple((name, *row) for name, row in zip(names, fit.rows, strict=True)),
            ),
        ),
        _not_shown(factors, fit, alpha),
    )


_LIST = Group((Field("name", "Name", Name()), Field("values", "Values", MEASUREMENTS)))
_LONGLEY = (
    [
        60323,
        61122,
        60171,
        61187,
        63221,
        63639,
        64989,
        63761,
        66019,
        67857,
        68169,
        66513,
        68655,
        69564,
        69331,
        70551,
    ],
    [
        83,
        88.5,
        88.2,
        89.5,
        96.2,
        98.1,
        99,
        100,
        101.2,
        104.6,
        108.4,
        110.8,
        112.6,
        114.2,
        115.7,
        116.9,
    ],
    [
        234289,
        259426,
        258054,
        284599,
        328975,
        346999,
        365385,
        363112,
        397469,
        419180,
        442769,
        444546,
        482704,
        502601,
        518173,
        554894,
    ],
    [
        2356,
        2325,
        3682,
        3351,
        2099,
        1932,
        1870,
        3578,
        2904,
        2822,
        2936,
        4681,
        3813,
        3931,
        4806,
        4007,
    ],
    [
        1590,
        1456,
        1616,
        1650,
        3099,
        3594,
        3547,
        3350,
        3048,
        2857,
        2798,
        2637,
        2552,
        2514,
        2572,
        2827,
    ],
    [
        107608,
        108632,
        109773,
        110929,
        112075,
        113270,
        115094,
        116219,
        117388,
        118734,
        120445,
        121950,
        123366,
        125368,
        127852,
        130081,
    ],
    [
        1947,
        1948,
        1949,
        1950,
        1951,
        1952,
        1953,
        1954,
        1955,
        1956,
        1957,
        1958,
        1959,
        1960,
        1961,
        1962,
    ],
)

LINEAR_REGRESSION = Calculator(
    kind="linear_regression",
    title="Linear regression",
    summary=(
        "How an outcome changes with one or more factors, by least squares: each coefficient "
        "with its interval, and how much of the variation the factors explain."
    ),
    domain="statistics",
    fields=(
        Field("outcome", "Outcome", _LIST, "What was measured in each row."),
        Field(
            "factors",
            "Factors",
            Rows(_LIST, 20),
            "What may explain it, each with one value for each row, in the same order.",
        ),
        CONFIDENCE,
    ),
    citation=Citation(
        formula=(
            "Least squares: NIST/SEMATECH e-Handbook of Statistical Methods, section 4.4.3.1; "
            "worked out by statsmodels"
        ),
        example=(
            "NIST Statistical Reference Datasets, Longley (1967), United States employment from "
            "1947 to 1962: constant -3482258.63459582, residual standard deviation "
            "304.854073561965, R squared 0.995479004577296"
        ),
        url="https://www.itl.nist.gov/div898/strd/lls/data/Longley.shtml",
    ),
    example={
        "outcome": {"name": "Employed", "values": _LONGLEY[0]},
        "factors": [
            {"name": name, "values": values}
            for name, values in zip(
                (
                    "Price deflator",
                    "GNP",
                    "Unemployed",
                    "Armed forces",
                    "Population",
                    "Year",
                ),
                _LONGLEY[1:],
                strict=True,
            )
        ],
    },
    compute=_regress,
    rows="together",
    limits=CALCULATOR_LIMITS,
)
