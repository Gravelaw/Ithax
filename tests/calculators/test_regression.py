"""Linear regression (spec 5 "Benchmarks", domain statistics; #948): against the certified values
of NIST's Longley data, where the factors nearly repeat each other."""

import math
from fractions import Fraction
from typing import Any

import numpy
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.calculators import CALCULATORS, Answer
from properties.profiles import examples

REGRESSION = CALCULATORS["linear_regression"]
#: The certified coefficients of NIST StRD Longley and their standard deviations.
CERTIFIED = [
    (-3482258.63459582, 890420.383607373),
    (15.0618722713733, 84.9149257747669),
    (-0.358191792925910e-01, 0.334910077722432e-01),
    (-2.02022980381683, 0.488399681651699),
    (-1.03322686717359, 0.214274163161675),
    (-0.511041056535807e-01, 0.226073200069370),
    (1829.15146461355, 455.478499142212),
]


def asked(outcome: list[float], factors: dict[str, list[float]], **more: object) -> dict[str, Any]:
    return {
        "outcome": {"name": "y", "values": outcome},
        "factors": [{"name": name, "values": values} for name, values in factors.items()],
        **more,
    }


def answered(outcome: list[float], factors: dict[str, list[float]], **more: object) -> Answer:
    done = REGRESSION.calculate_here(asked(outcome, factors, **more))
    assert done.answer is not None, done.issues
    return done.answer


def value(answer: Answer, name: str) -> Any:
    (found,) = (item.value for item in answer.values if item.name == name)
    return found


def coefficients(answer: Answer) -> list[dict[str, Any]]:
    (table,) = answer.tables
    names = [column.name for column in table.columns]
    return [dict(zip(names, row, strict=True)) for row in table.rows]


@pytest.mark.benchmark
def test_the_certified_values_of_longley() -> None:
    done = REGRESSION.calculate(dict(REGRESSION.example))
    assert done.answer is not None, done.issues
    rows = coefficients(done.answer)
    assert len(rows) == len(CERTIFIED)
    for row, (coefficient, error) in zip(rows, CERTIFIED, strict=True):
        assert row["coefficient"] == pytest.approx(coefficient, rel=1e-9)
        assert row["error"] == pytest.approx(error, rel=1e-9)
        assert row["t"] == pytest.approx(coefficient / error, rel=1e-9)
        assert (row["low"] + row["high"]) / 2 == pytest.approx(coefficient, rel=1e-9)
    assert value(done.answer, "residual_sd") == pytest.approx(304.854073561965, rel=1e-9)
    assert value(done.answer, "r_squared") == pytest.approx(0.995479004577296, rel=1e-9)
    assert value(done.answer, "statistic") == pytest.approx(330.285339234588, rel=1e-9)
    # Its factors nearly repeat each other, all but the size of the armed forces.
    (inflated,) = (one for one in done.answer.not_shown if "only roughly" in one)
    assert "'GNP'" in inflated and "'Armed forces'" not in inflated


@settings(max_examples=examples(40))
@given(
    rows=st.lists(
        st.tuples(st.integers(-20, 20), st.integers(-20, 20), st.integers(-20, 20)),
        min_size=6,
        max_size=20,
    ),
    shift=st.sampled_from([0, 10**9]),
    power=st.integers(-6, 6),
)
def test_a_factor_in_any_unit_and_from_any_zero_keeps_its_effect(
    rows: list[tuple[int, int, int]], shift: int, power: int
) -> None:
    y, a, b = ([float(row[at]) for row in rows] for at in range(3))
    if min(len(set(one)) for one in (y, a, b)) == 1:
        return
    design = numpy.column_stack([numpy.ones(len(y)), a, b])
    if numpy.linalg.matrix_rank(design) < 3:
        return
    known = numpy.linalg.lstsq(design, numpy.array(y))[0]
    answer = answered(y, {"a": [(one + shift) for one in a], "b": [one * 10.0**power for one in b]})
    found = coefficients(answer)
    assert found[1]["coefficient"] == pytest.approx(known[1], rel=1e-7, abs=1e-9)
    assert found[2]["coefficient"] * 10.0**power == pytest.approx(known[2], rel=1e-7, abs=1e-9)
    assert found[0]["coefficient"] == pytest.approx(known[0] - shift * known[1], rel=1e-7, abs=1e-8)


def test_a_line_through_every_point_has_no_p_value() -> None:
    answer = answered([3.0, 5.0, 7.0, 9.0], {"x": [1, 2, 3, 4]})
    constant, slope = coefficients(answer)
    assert (constant["coefficient"], slope["coefficient"]) == pytest.approx((1, 2), rel=1e-12)
    assert [slope[name] for name in ("t", "p")] == [None, None]
    assert (value(answer, "statistic"), value(answer, "p")) == (None, None)
    assert value(answer, "r_squared") == 1 and value(answer, "residual_sd") == 0
    assert any("every row exactly" in one for one in answer.not_shown)


def test_what_it_does_not_show_is_drawn_from_the_data() -> None:
    x = [float(at) for at in range(12)]
    y = [2 * one + (-1) ** at for at, one in enumerate(x)]
    other = [1.0, 4, 2, 8, 5, 7, 3, 3, 6, 2, 8, 1]
    told = " ".join(answered(y, {"heat": x, "day": other}).not_shown)
    assert "'heat' below 0 or above 11" in told and "'day' below 1 or above 8" in told
    assert "'day' may have an effect" in told and "'heat' may have" not in told
    assert "12 rows for 2 factors" in told and "cause" in told and "only roughly" not in told
    many = [float(at) for at in range(30)]
    noisy = [one + math.sin(one) for one in many]
    assert "rows for" not in " ".join(answered(noisy, {"x": many}).not_shown)


@pytest.mark.parametrize(
    ("outcome", "factors", "paths"),
    [
        ([1, 2, 3], {"a": [1, 2, 4], "b": [5, 1, 2]}, ["/inputs/outcome/values"]),
        ([1, 2, 4, 5], {"a": [1, 2, 3]}, ["/inputs/factors/0/values"]),
        ([1, 2, 4, 5], {"a": [7, 7, 7, 7]}, ["/inputs/factors/0/values"]),
        ([3, 3, 3, 3], {"a": [1, 2, 4, 5]}, ["/inputs/outcome/values"]),
        (
            [1, 2, 4, 5, 9],
            {"a": [1, 2, 4, 5, 7], "b": [3, 1, 2, 9, 9], "c": [7, 4, 8, 23, 25]},
            ["/inputs/factors/2/values"],
        ),
        ([1, 2, 4, 5], {}, ["/inputs/factors"]),
    ],
)
def test_rows_it_cannot_fit(
    outcome: list[float], factors: dict[str, list[float]], paths: list[str]
) -> None:
    """In the last, c is a and twice b."""
    issues = REGRESSION.calculate_here(asked(outcome, factors)).issues
    assert [(issue.code, issue.path) for issue in issues] == [("E412", path) for path in paths]


def test_two_factors_of_one_name_are_refused() -> None:
    inputs = asked([1, 2, 4, 5], {"a": [1, 2, 4, 3]})
    inputs["factors"] *= 2
    (issue,) = REGRESSION.calculate_here(inputs).issues
    assert (issue.code, issue.path) == ("E412", "/inputs/factors/1/name")


def exactly(outcome: list[float], factors: list[list[float]]) -> tuple[list[float], list[float]]:
    """The coefficients and their standard errors in fractions, by Gauss and Jordan."""
    rows = [[Fraction(1), *map(Fraction, row)] for row in zip(*factors, strict=True)]
    y, size = [Fraction(one) for one in outcome], len(factors) + 1
    square = [
        [sum((row[i] * row[j] for row in rows), Fraction(0)) for j in range(size)]
        + [Fraction(int(i == j)) for j in range(size)]
        for i in range(size)
    ]
    for at in range(size):
        lead = square[at][at]
        square[at] = [one / lead for one in square[at]]
        for other in range(size):
            if other != at:
                times = square[other][at]
                square[other] = [
                    a - times * b for a, b in zip(square[other], square[at], strict=True)
                ]
    inverse = [row[size:] for row in square]
    across = [
        sum((row[i] * one for row, one in zip(rows, y, strict=True)), Fraction(0))
        for i in range(size)
    ]
    found = [sum(a * b for a, b in zip(row, across, strict=True)) for row in inverse]
    left = sum(
        (one - sum(a * b for a, b in zip(row, found, strict=True))) ** 2
        for row, one in zip(rows, y, strict=True)
    )
    variance = left / (len(rows) - size)
    return [float(one) for one in found], [
        math.sqrt(variance * inverse[at][at]) for at in range(size)
    ]


@pytest.mark.parametrize("apart", [1e-3, 1e-5, 1e-6, 1e-7])
def test_factors_that_nearly_repeat_each_other_keep_their_errors(apart: float) -> None:
    """Found in review: one method of the fit squared how near they are, and lost every digit."""
    a = [float((7 * at) % 20) for at in range(20)]
    b = [one + apart * math.sin(at) for at, one in enumerate(a)]
    y = [one + math.cos(3 * at) for at, one in enumerate(a)]
    known, errors = exactly(y, [a, b])
    rows = coefficients(answered(y, {"a": a, "b": b}))
    assert [row["coefficient"] for row in rows] == pytest.approx(known, rel=1e-5)
    assert [row["error"] for row in rows] == pytest.approx(errors, rel=1e-6)


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ([9, 4, 5, 6, 7, 8], [8.999999999, 4.000000002, 5, 5.999999999, 7, 7.999999999]),
        ([one / 10 for one in range(0, 60, 7)], [1.7e9 + one / 10 for one in range(0, 60, 7)]),
    ],
)
def test_a_factor_that_only_rounding_tells_from_another_is_refused(
    a: list[float], b: list[float]
) -> None:
    """Found in review: a time of day beside the time since the start raised, or was answered."""
    y = [5, 7, 3, 6, 8, 1, 2, 9, 4][: len(a)]
    (issue,) = REGRESSION.calculate_here(asked(list(map(float, y)), {"a": a, "b": b})).issues
    assert (issue.code, issue.path) == ("E412", "/inputs/factors/1/values")


@pytest.mark.parametrize("unit", [1e-170, 1e-300, 1e8])
def test_the_smallest_and_the_largest_units_change_no_p_value(unit: float) -> None:
    x, y = [1.0, 2, 3, 4, 5, 6], [2.0, 1, 4, 3, 7, 5]
    plain = coefficients(answered(y, {"x": x}))
    for factor, outcome in ((x, [one * unit for one in y]), ([one * unit for one in x], y)):
        found = coefficients(answered(outcome, {"x": factor}))
        assert [row["p"] for row in found] == pytest.approx([row["p"] for row in plain], rel=1e-9)


def test_factors_that_explain_nothing_explain_no_less() -> None:
    """Found in review: rounding gave a share and an F below 0."""
    x = [4.0, -4, 3, 4, 0, 4, 2, -1, -3]
    answer = answered([0.1, -0.3, 0.1, 0, -0.1, -0.4, -0.1, -0.4, 0.4], {"x": x})
    assert 0 <= value(answer, "r_squared") < 1e-9 and 0 <= value(answer, "statistic") < 1e-9


def test_a_range_is_said_with_every_figure() -> None:
    serial = [1234567.0 + at for at in range(12)]
    told = " ".join(answered([float(at % 5) for at in range(12)], {"serial": serial}).not_shown)
    assert "'serial' below 1,234,567 or above 1,234,578" in told


NOISE = [5.0, -7, 3, 8, -6, -4, 9, -2, -8, 2]


@pytest.mark.parametrize("slope", [1.0, 1e6, 1e11])
def test_scatter_small_beside_the_slope_is_still_scatter(slope: float) -> None:
    """The scatter is a ten-thousand-millionth of the outcome in the last."""
    line = [slope * at + one for at, one in enumerate(NOISE)]
    answer = answered(line, {"x": [float(at) for at in range(10)]})
    assert value(answer, "residual_sd") == pytest.approx(6.549177573, rel=1e-3)
    assert not any("exactly" in one for one in answer.not_shown)


@pytest.mark.parametrize("step", [1, 1000])
def test_scatter_beside_a_factor_far_from_0_is_still_scatter(step: int) -> None:
    """A clock in nanoseconds, or a counter in microseconds, against the seconds since 1970, whole
    or in thousandths."""
    seconds = [1766620800 + at / step for at in range(10)]
    if step == 1:
        clock = [1000000020.0 * at + 100 * one for at, one in enumerate(NOISE)]
    else:
        clock = [1000.0 * at + one for at, one in enumerate(NOISE)]
    answer = answered(clock, {"stamp": seconds})
    expected = 654.9177573 if step == 1 else 6.549177573
    assert value(answer, "residual_sd") == pytest.approx(expected, rel=2e-2)


def test_a_factor_rounded_coarsely_does_not_refuse_the_others() -> None:
    a = [18.2, 24.1, 20.5, 29.3, 22.7, 27.8, 19.6, 25.4, 21.9, 28.5, 23.3, 26.6]
    b = [18.5, 23.9, 20.6, 29.0, 22.9, 28.1, 19.5, 25.1, 22.1, 28.6, 23.1, 26.5]
    y = [37.1, 47.5, 42.2, 58.0, 45.9, 55.1, 38.8, 51.6, 43.1, 57.7, 46.0, 53.9]
    stamp = [1766620800 + at * 1e-6 for at in range(12)]
    rows = coefficients(answered(y, {"a": a, "b": b, "stamp": stamp}))
    assert rows[2]["inflation"] == pytest.approx(279, rel=0.05)


def test_of_factors_that_repeat_each_other_one_is_named_and_not_a_sound_one() -> None:
    seconds = [round(30000 + 0.1 * at, 1) for at in range(12)]
    factors = {
        "seconds": seconds,
        "stamp": [1766620800 + one for one in seconds],
        "temp": [18.2, 24.1, 20.5, 29.3, 22.7, 27.8, 19.6, 25.4, 21.9, 28.5, 23.3, 26.6],
    }
    y = [37.1, 47.5, 42.2, 58.0, 45.9, 55.1, 38.8, 51.6, 43.1, 57.7, 46.0, 53.9]
    (issue,) = REGRESSION.calculate_here(asked(y, factors)).issues
    assert issue.path in {f"/inputs/factors/{at}/values" for at in (0, 1)}


def exact_cases() -> list[tuple[list[float], dict[str, list[float]]]]:
    at = [float(one) for one in range(2000)]
    wave = [math.sin(one) for one in at]
    near = [a + 1e-4 * b for a, b in zip(at, wave, strict=True)]
    return [
        ([1.7e9 + 0.1 * one for one in range(10)], {"x": [float(one) for one in range(10)]}),
        ([0.1 * one + 0.7 for one in at], {"x": at}),
        ([0.3 * a - 1e5 * b + 7 for a, b in zip(at, wave, strict=True)], {"a": at, "b": wave}),
        ([3.0 * one for one in near], {"near": near, "a": at}),
        ([0.1 + 1e3 * one for one in near], {"near": near, "a": at}),
    ]


@pytest.mark.parametrize("case", range(5))
def test_what_only_rounding_leaves_has_no_p_value(case: int) -> None:
    outcome, factors = exact_cases()[case]
    answer = answered(outcome, factors)
    assert (value(answer, "residual_sd"), value(answer, "p")) == (0, None)


ROUNDED = [0.3, 0.1 + 0.2, 0.3, 0.1 + 0.2, 0.3, 0.3]


@pytest.mark.parametrize(
    ("outcome", "factors", "path"),
    [
        ([3, 1, 4, 1, 5, 9], {"a": ROUNDED, "b": [1, 5, 2, 8, 3, 4]}, "/inputs/factors/0/values"),
        ([3, 1, 4, 1, 5, 9], {"a": ROUNDED}, "/inputs/factors/0/values"),
        (ROUNDED, {"b": [1, 5, 2, 8, 3, 4]}, "/inputs/outcome/values"),
    ],
)
def test_a_list_that_only_rounding_moves_is_constant(
    outcome: list[float], factors: dict[str, list[float]], path: str
) -> None:
    (issue,) = REGRESSION.calculate_here(asked(outcome, factors)).issues
    assert (issue.code, issue.path) == ("E412", path) and "all alike" in issue.message
