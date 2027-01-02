"""How a finding's text shows numbers (spec 4 "Finding rules": "Evidence values are in SI
units as in `summary.json`; the text uses display units"; research note
``docs/research/spec-4-findings-wording.md``, decision 6; AKS-117, owner to confirm).

- A time is shown in the largest Phase 1 unit it reaches (``s``, ``min``, ``h``, ``d``),
  and a half-width in the unit of its mean, so "15.7 min plus or minus 2.09 min".
- A rate (``1/s``) is shown per hour, per day in a run longer than one (``rate_unit``), or per
  second when that figure is beyond a
  float (review of PR #165).
- A fraction metric (``utilization``, ``availability``, ``scheduled_fraction`` and the shares
  of time, ``state.*``) is a percentage; any other plain number is shown as it is.
- Numbers have three significant figures, never an exponent, with a comma between thousands.
- A mathematical optimization's numbers are to check against a ledger or a published optimum,
  so they have three decimals, or six figures where that is more; one that is noise beside
  the plan's other numbers is 0 (``plan_number``, ``ithax.model.zero``; #693).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Context, Decimal
from fractions import Fraction
from typing import Any

from ithax.model.units import UNIT_SIZES, in_unit
from ithax.strict_json import is_number

__all__ = [
    "STATISTICS",
    "figures",
    "metric_phrase",
    "percent",
    "plan_number",
    "quantity",
    "value_text",
]

# Phase 1 time units above the second, largest first (their sizes: ``UNIT_SIZES``).
_LARGER_TIME_UNITS = ("d", "h", "min")

# Metrics measured as a share of something, shown as percentages (spec 2 "Statistic
# definitions").
_FRACTIONS = (
    ".utilization",
    ".utilization.working",
    ".availability",
    ".scheduled_fraction",
    ".within_target",
    ".state.working",
    ".state.setup",
    ".state.blocked",
    ".state.waiting",
    ".state.down",
    ".state.off_shift",
    ".state.idle",
)


def figures(value: float, digits: int = 3) -> str:
    """``value`` to ``digits`` significant figures, without an exponent: 15.6914 is "15.7",
    2200 is "2,200" and 13.999999999999998 to four figures is "14"."""
    if value == 0:
        return "0"
    if not math.isfinite(value):  # no metric mean is; shown in words, never raised
        return "not a number" if math.isnan(value) else "beyond any number"
    places = digits - 1 - math.floor(math.log10(abs(value)))
    try:
        rounded = round(value, places)
    except OverflowError:  # rounding up from near 1.8e308 leaves the range of a float
        rounded = value
    # Rounding can carry into the next power of ten (9.996 is 10.0); recount the places.
    places = max(digits - 1 - math.floor(math.log10(abs(rounded))), 0)
    text = f"{rounded:,.{places}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def plan_number(value: float, noise: float = 0.0) -> str:
    """A number of a mathematical optimization, as the interface's ``planNumber`` shows it:
    1040444.375 is "1,040,444.375" and 0.0123456789 is "0.0123457". One no larger than
    ``noise`` (``ithax.model.zero``) is "0". No more than 15 figures, which is all a float is
    sure of."""
    if not math.isfinite(value):
        return figures(value)
    if abs(value) <= noise:
        return "0"
    exact = Decimal(value)
    digits = min(max(6, exact.adjusted() + 4), 15)
    text = f"{Context(prec=digits, rounding=ROUND_HALF_UP).plus(exact):,f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def scaled(value: float, factor: int, digits: int = 3) -> str:
    """``value`` x ``factor`` as ``figures`` shows it, the product taken exactly, so a value
    near the largest float keeps its magnitude rather than becoming "beyond any number"
    (review of PR #375: a gap of 1e307 as a percentage). Every scaling of an engine's
    number in the findings goes through here or ``percent``; ``tests/test_conventions.py``
    finds a product or quotient by 100 anywhere else in ``ithax.findings``."""
    if not math.isfinite(value):
        return figures(value, digits)
    product = Fraction(value) * factor
    try:
        return figures(float(product), digits)
    except OverflowError:
        rounded = Context(prec=digits).divide(product.numerator, product.denominator)
        return f"{rounded:,f}"


def percent(fraction: float) -> str:
    """A fraction as a whole percentage, a half rounding up: 0.900985 is "90%". A product
    beyond a float is taken exactly instead (review of PR #375)."""
    if not math.isfinite(fraction):
        return f"{figures(fraction)}%"
    product = fraction * 100
    if math.isfinite(product):
        return f"{math.floor(product + 0.5)}%"
    return f"{math.floor(Fraction(fraction) * 100 + Fraction(1, 2))}%"


def _time_unit(seconds: float) -> str:
    for symbol in _LARGER_TIME_UNITS:
        if abs(seconds) >= UNIT_SIZES[symbol]:
            return symbol
    return "s"


def rate_unit(summary: Mapping[str, Any]) -> str:
    """The unit of a run's rates, as the interface's ``rateUnitOf`` chooses it: per hour up to a
    day, per day in a longer run (#593), and per day from one observed day where the load comes
    and goes (``load_period``), whose average hour is no hour of it (#1141)."""
    length, day = summary.get("length"), UNIT_SIZES["d"]
    if not is_number(length):
        return "1/h"
    warmup = summary.get("warmup", 0)
    observed = length - (warmup if is_number(warmup) else 0)
    is_by_day = length > day or ("load_period" in summary and observed >= day)
    return "1/d" if is_by_day else "1/h"


def quantity(value: float, unit: str, *, like: float | None = None, rate: str = "1/h") -> str:
    """A value in SI units as the text shows it: a time (``s``) in the largest unit that
    ``like`` (default: the value itself) reaches, a rate (``1/s``) in ``rate`` (``rate_unit``),
    anything else as a plain number."""
    if unit == "s":
        symbol = _time_unit(value if like is None else like)
        shown = in_unit(value, symbol)
        if shown is None:  # not a finite number: shown as it is, in seconds
            return f"{figures(value)} s"
        return f"{figures(shown)} {symbol}"
    if unit == "1/s":
        shown = in_unit(value, rate)
        if shown is None:
            return f"{figures(value)} per second"
        return f"{figures(shown)} per {'day' if rate == '1/d' else 'hour'}"
    return figures(value)


def value_text(
    metric: str, value: float, unit: str, *, like: float | None = None, rate: str = "1/h"
) -> str:
    """A metric's value as the text shows it: a fraction metric as a percentage to three
    figures ("90.1%"), otherwise as ``quantity`` shows it."""
    if unit == "1" and metric.endswith(_FRACTIONS):
        return f"{scaled(value, 100)}%"
    return quantity(value, unit, like=like, rate=rate)


#: A statistic in words, as the interface's Results name it (``ui/src/results/display.ts``
#: ``STATISTICS``; ``tests/findings/test_display.py`` keeps the two equal; #91, #419).
STATISTICS: dict[str, str] = {
    "wait.mean": "average wait",
    "utilization": "busy share",
    "utilization.working": "share of available time working",
    "throughput": "throughput",
    "wait.p50": "median wait",
    "wait.p90": "wait that 90% are within",
    "wait.p95": "wait that 95% are within",
    "wait.max": "longest wait",
    "wait.within_target": "share of waits within the target",
    "cycle_time.mean": "average time in the system",
    "cycle_time.p50": "median time in the system",
    "cycle_time.p90": "time in the system that 90% are within",
    "cycle_time.p95": "time in the system that 95% are within",
    "cycle_time.max": "longest time in the system",
    "cycle_time.within_target": "share of times in the system within the target",
    "time.mean": "average time between the two places",
    "time.p50": "median time between the two places",
    "time.p90": "time between the two places that 90% are within",
    "time.p95": "time between the two places that 95% are within",
    "time.max": "longest time between the two places",
    "time.within_target": "share of times between the two places within the target",
    "value.mean": "average value",
    "value.min": "smallest value",
    "value.max": "largest value",
    "value.total": "total of the values",
    "value.final": "last value",
    "value.time_of_max": "time of the largest value",
    "passed": "items that passed",
    "rate": "rate of items passing",
    "availability": "availability",
    "scheduled_fraction": "scheduled share",
    "state.working": "share of time working",
    "state.setup": "share of time in set-up",
    "state.blocked": "share of time blocked",
    "state.waiting": "share of time waiting for the pool",
    "state.down": "share of time down",
    "state.off_shift": "share of time off shift",
    "state.idle": "share of time idle",
    "queue_length.mean": "average queue length",
    "queue_length.max": "longest queue",
    "stock.mean": "average stock",
    "stockouts": "stockouts",
    "orders": "orders placed",
    "reneged": "left the queue",
    "interrupted": "interruptions",
    "created": "items created",
    "count": "items finished",
    "items": "items finished, inside batches too",
    "discarded": "items discarded",
    "wip.mean": "average items in the system",
    "wip.start": "items in the system at the start",
    "wip.end": "items in the system at the end",
    "queue_length": "queue length",
    "stock": "stock",
    "wip": "items in the system",
}


def _statistic_words(statistic: str) -> str:
    """A statistic in words; one of an item type's has the type after it, as in "average wait
    (bread)" (#1164)."""
    kind, _, measure = statistic.partition(".")
    if statistic not in STATISTICS and measure in STATISTICS:
        return f"{STATISTICS[measure]} ({kind})"
    return STATISTICS.get(statistic, statistic.replace(".", " ").replace("_", " "))


def metric_phrase(metric: str, name: str | None = None) -> str:
    """A metric in a sentence, as the interface's ``metricPhrase`` writes it: its statistic,
    then "at" its component ("the average wait at till"); a whole-model metric has no place
    ("the average items in the system"); a name with no statistic as it is (#419). ``name`` is said
    for the component's id."""
    component, dot, statistic = metric.partition(".")
    if not dot:
        return metric
    words = _statistic_words(statistic)
    return f"the {words}" if component == "model" else f"the {words} at {name or component}"
