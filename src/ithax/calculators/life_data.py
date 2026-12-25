"""Distributions fitted to life data, some units removed before they failed (spec 5 "Reliability
and maintenance"; `docs/research/spec-5-reliability.md`; #238, #780).

The fit is scipy's maximum likelihood on ``CensoredData`` (guide rule 7: no estimator is written
here), for the families of ``ithax.model.fit`` that a time to failure may have; the exponential
has a closed form, the total time over the failures (NIST/SEMATECH 8.4.1.2). As there, the times
are divided by the largest before the fit, so that scipy's optimiser stays in range, and the
parameters multiplied back. The families are compared by Akaike's information criterion.
"""

from __future__ import annotations

import contextlib
import functools
import math
import warnings
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ithax.calculators.answers import Answer, Cell, Column, Table, Value
from ithax.calculators.bounded import CALCULATOR_LIMITS
from ithax.calculators.calculator import Calculator, Citation
from ithax.calculators.fields import Choice, Field, Number, Problems, Rows

__all__ = ["LIFE_DATA"]

_MOST_TIMES = 5000
_FIELDS = ("mean", "sd", "shape", "scale")


@dataclass(frozen=True)
class _Fitted:
    """A family's spec 1 fields in the unit given, those too large for a number left out, and how
    well it fits; with nothing when the optimiser found no fit."""

    family: str
    fields: Mapping[str, float]
    log_likelihood: float | None = None
    aic: float | None = None

    def row(self) -> tuple[Cell, ...]:
        own = tuple(self.fields.get(name) for name in _FIELDS)
        return (self.family, *own, self.log_likelihood, self.aic)


def _lognormal(sigma: float, _: float, scale: float) -> dict[str, float]:
    # scipy: s = sigma and scale = exp(mu); the variable's own mean and sd, as model.fit gives.
    fields = {}
    with contextlib.suppress(OverflowError):  # the fit stands, and is compared with the others
        fields["mean"] = scale * math.exp(sigma * sigma / 2)
        fields["sd"] = fields["mean"] * math.sqrt(math.expm1(sigma * sigma))
    return fields


def _weibull(shape: float, _: float, scale: float) -> dict[str, float]:
    return {"shape": shape, "scale": scale}


def _normal(mean: float, sd: float) -> dict[str, float]:
    return {"mean": mean, "sd": sd}


#: Spec 1's name of each family fitted by the optimiser: scipy's, what is held, and its fields.
_FAMILIES: dict[str, tuple[str, dict[str, float], Callable[..., dict[str, float]]]] = {
    "weibull": ("weibull_min", {"floc": 0}, _weibull),
    "lognormal": ("lognorm", {"floc": 0}, _lognormal),
    "normal": ("norm", {}, _normal),
}


def _fitted(family: str, failed: Sequence[float], removed: Sequence[float]) -> _Fitted:
    """The fit of ``family`` by maximum likelihood."""
    import numpy
    import scipy.optimize
    import scipy.stats

    largest = max([*failed, *removed])
    ends, stays = numpy.array(failed) / largest, numpy.array(removed) / largest
    given: tuple[float, ...]
    if family == "exponential":
        law, given = scipy.stats.expon, (0.0, float(ends.sum() + stays.sum()) / len(failed))
        fields = {"mean": given[1]}
    else:
        name, held, named = _FAMILIES[family]
        law = getattr(scipy.stats, name)
        closer = functools.partial(scipy.optimize.fmin, xtol=1e-10, ftol=1e-10, maxiter=5000)
        data = scipy.stats.CensoredData(uncensored=ends, right=stays)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # the optimiser tries poor values on its way
            try:
                given = tuple(float(value) for value in law.fit(data, optimizer=closer, **held))
                fields = named(*given)
            except (scipy.stats.FitError, ArithmeticError, ValueError):
                return _Fitted(family, {})
    likely = float(law.logpdf(ends, *given).sum() + law.logsf(stays, *given).sum())
    likely -= len(failed) * math.log(largest)
    fields = {key: value if key == "shape" else value * largest for key, value in fields.items()}
    if not math.isfinite(likely):
        return _Fitted(family, {})
    fields = {key: value for key, value in fields.items() if math.isfinite(value)}
    return _Fitted(family, fields, likely, 2 * (1 if family == "exponential" else 2) - 2 * likely)


def _life_data(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    failed, removed, unit = values["failed"], values["removed"] or [], values["unit"]
    if max([*failed, *removed]) <= min(failed):
        problems.add(
            ("inputs", "failed"),
            "These times do not differ enough to fit a distribution: nothing ran longer than the "
            "first failure.",
            "Give two failures at different times, or the times of units that ran longer.",
        )
        return None
    fits = [_fitted(name, failed, removed) for name in ("exponential", *_FAMILIES)]
    fits.sort(key=lambda fit: math.inf if fit.aic is None else fit.aic)
    columns = (
        Column("family", "Distribution", None),
        Column("mean", "Mean", unit),
        Column("sd", "Standard deviation", unit),
        Column("shape", "Shape"),
        Column("scale", "Scale", unit),
        Column("log_likelihood", "Log-likelihood"),
        Column("aic", "AIC"),
    )
    return Answer(
        (
            Value("best", "Best fit, by the lowest AIC", fits[0].family, None),
            Value("failed", "Units that failed", len(failed)),
            Value("removed", "Units removed before they failed", len(removed)),
            Value("total_time", "Time on test in all", math.fsum((*failed, *removed)), unit),
        ),
        (Table("fits", "Fitted distributions", columns, tuple(fit.row() for fit in fits)),),
    )


_TIMES = Rows(Number(1e-9, 1e12), _MOST_TIMES)

LIFE_DATA = Calculator(
    kind="life_data",
    title="Life-data fit",
    summary=(
        "The exponential, Weibull, lognormal and normal distributions that fit times to failure "
        "best, with units taken off the test or still running counted for the time they lasted."
    ),
    domain="reliability",
    fields=(
        Field(
            "unit",
            "Unit of the times",
            Choice({"s": "Seconds", "min": "Minutes", "h": "Hours", "d": "Days"}),
        ),
        Field("failed", "Times to failure", _TIMES),
        Field(
            "removed",
            "Times of units that did not fail",
            Rows(Number(1e-9, 1e12), _MOST_TIMES, fewest=0),
            "How long each ran before it was removed, or has run so far.",
            required=False,
        ),
    ),
    citation=Citation(
        formula=(
            "Maximum likelihood with right-censored times: NIST/SEMATECH e-Handbook of "
            "Statistical Methods, section 8.4.1; fitted by scipy"
        ),
        example=(
            "Section 8.4.1.3, ten failures and ten units removed at 500 hours: Weibull scale "
            "606.5280, shape 1.7208, log-likelihood -75.135"
        ),
        url="https://www.itl.nist.gov/div898/handbook/apr/section4/apr413.htm",
    ),
    example={
        "unit": "h",
        "failed": [54, 187, 216, 240, 244, 335, 361, 373, 375, 386],
        "removed": [500] * 10,
    },
    compute=_life_data,
    limits=CALCULATOR_LIMITS,
)
