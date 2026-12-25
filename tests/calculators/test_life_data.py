"""Life-data fits (spec 5 "Benchmarks", domain reliability; #780): against NIST's worked example,
the exponential's closed form, and for the Weibull the equation its shape solves."""

import math
from typing import Any

import numpy
import pytest
import scipy.optimize
from hypothesis import example, given, settings
from hypothesis import strategies as st

from ithax.calculators import CALCULATORS
from properties.profiles import examples

LIFE = CALCULATORS["life_data"]


def fits(failed: list[float], removed: list[float], unit: str = "h") -> dict[str, dict[str, Any]]:
    done = LIFE.calculate_here({"unit": unit, "failed": failed, "removed": removed})
    assert done.answer is not None, done.issues
    (table,) = done.answer.tables
    names = [column.name for column in table.columns]
    rows = [dict(zip(names, row, strict=True)) for row in table.rows]
    return {str(row["family"]): row for row in rows}


@pytest.mark.benchmark
def test_the_weibull_example_of_nist() -> None:
    done = LIFE.calculate(dict(LIFE.example))
    assert done.answer is not None
    (table,) = done.answer.tables
    best = dict(zip([column.name for column in table.columns], table.rows[0], strict=True))
    assert done.answer.values[0].value == best["family"] == "weibull"
    assert best["scale"] == pytest.approx(606.5280, rel=1e-4)
    assert best["shape"] == pytest.approx(1.7208, rel=1e-4)
    assert best["log_likelihood"] == pytest.approx(-75.135, abs=1e-3)
    assert best["aic"] == pytest.approx(154.27, abs=5e-3)
    assert [column.unit for column in table.columns] == [None, "h", "h", "1", "h", "1", "1"]


def test_the_exponential_is_the_total_time_over_the_failures() -> None:
    fitted = fits([100.0, 200.0, 300.0], [400.0, 400.0])["exponential"]
    mean = 1400 / 3
    assert fitted["mean"] == pytest.approx(mean, rel=1e-14)
    assert fitted["log_likelihood"] == pytest.approx(-3 * math.log(mean) - 3, rel=1e-12)


def shape_of(failed: list[float], removed: list[float]) -> float:
    """The root of the Weibull likelihood equation (NIST 8.4.1.3; Lawless 2003, 5.2)."""
    times = numpy.array(failed + removed) / max(failed + removed)
    logs = numpy.log(times[: len(failed)]).mean()

    def equation(shape: float) -> float:
        powers = times**shape
        return float((powers * numpy.log(times)).sum() / powers.sum() - 1 / shape - logs)

    return float(scipy.optimize.brentq(equation, 1e-3, 1e4, xtol=1e-13))


@settings(max_examples=examples(60))
@example(failed=[172, 182], removed=[], power=6)
@example(failed=[999, 1000], removed=[], power=6)
@given(
    failed=st.lists(st.integers(1, 1000), min_size=2, max_size=20, unique=True),
    removed=st.lists(st.integers(1, 2000), max_size=20),
    power=st.integers(-6, 6),
)
def test_the_weibull_solves_its_likelihood_equation_in_any_unit(
    failed: list[int], removed: list[int], power: int
) -> None:
    ends, stays = ([value * 10.0**power for value in values] for values in (failed, removed))
    fitted = fits(ends, stays)["weibull"]
    shape = shape_of(ends, stays)
    most = max(ends + stays)  # a large time to a large shape is past a float
    scale = most * (sum((one / most) ** shape for one in ends + stays) / len(ends)) ** (1 / shape)
    assert fitted["shape"] == pytest.approx(shape, rel=1e-5)
    assert fitted["scale"] == pytest.approx(scale, rel=1e-5)


def test_the_normal_and_lognormal_of_failures_alone_are_their_moments() -> None:
    failed = [3.0, 5.0, 8.0, 13.0]
    both = fits(failed, [])
    assert both["normal"]["mean"] == pytest.approx(numpy.mean(failed), rel=1e-7)
    assert both["normal"]["sd"] == pytest.approx(numpy.std(failed), rel=1e-7)
    mu, sigma = numpy.log(failed).mean(), numpy.log(failed).std()
    assert both["lognormal"]["mean"] == pytest.approx(math.exp(mu + sigma**2 / 2), rel=1e-7)


@pytest.mark.parametrize(
    ("failed", "removed"), [([5.0], []), ([5.0, 5.0], []), ([5.0], [5.0, 4.0]), ([5.0], None)]
)
def test_times_that_do_not_differ_are_refused(
    failed: list[float], removed: list[float] | None
) -> None:
    inputs = {"unit": "h", "failed": failed, **({} if removed is None else {"removed": removed})}
    done = LIFE.calculate_here(inputs)
    assert [(issue.code, issue.path) for issue in done.issues] == [("E412", "/inputs/failed")]


def test_a_family_whose_fit_fails_has_no_numbers(monkeypatch: pytest.MonkeyPatch) -> None:
    def fails(*_: object, **__: object) -> None:
        raise scipy.stats.FitError("no")

    monkeypatch.setattr(type(scipy.stats.lognorm), "fit", fails)
    found = fits([3.0, 5.0], [8.0])
    assert found["lognormal"]["mean"] is None and found["lognormal"]["aic"] is None
    assert list(found)[-1] == "lognormal" and found["weibull"]["aic"] is not None


def test_a_lognormal_too_wide_for_a_number_has_none() -> None:
    """Found in review: its likelihood is a number, so it is compared, here as the best."""
    assert fits([1e-9, 1e-9, 1e-9, 2e-9], [1e12] * 40)["lognormal"]["mean"] is None
    found = fits([1, 3], [1e5] * 500)
    assert next(iter(found)) == "lognormal" and found["lognormal"]["sd"] is None
    assert found["lognormal"]["mean"] == pytest.approx(2.87e275, rel=0.1)
    assert found["lognormal"]["aic"] == pytest.approx(45.680, abs=1e-3)
    assert found["weibull"]["aic"] == pytest.approx(45.867, abs=1e-3)
