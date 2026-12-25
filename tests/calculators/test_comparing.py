"""Comparing groups (spec 5 "Benchmarks", domain statistics; #948): against NIST's worked
examples and its certified analysis of variance, a published Games-Howell table, and Welch's
test written out from his paper."""

import itertools
import math
import statistics
from typing import Any

import pytest
import scipy.stats
from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.calculators import CALCULATORS, Answer
from properties.profiles import examples

COMPARE = CALCULATORS["compare_groups"]

#: NIST/SEMATECH 7.4.3.3, and the fourth group of 7.4.7.1.
LEVELS = [[6.9, 5.4, 5.8, 4.6, 4.0], [8.3, 6.8, 7.8, 9.2, 6.5], [8.0, 10.5, 8.1, 6.9, 9.3]]
FOURTH = [5.8, 3.8, 6.1, 5.6, 6.2]


def asked(groups: list[list[float]], **more: object) -> dict[str, object]:
    return {
        "groups": [{"name": f"g{at + 1}", "values": one} for at, one in enumerate(groups)],
        **more,
    }


def answered(groups: list[list[float]], **more: object) -> Answer:
    done = COMPARE.calculate_here(asked(groups, **more))
    assert done.answer is not None, done.issues
    return done.answer


def value(answer: Answer, name: str) -> Any:
    (found,) = (item.value for item in answer.values if item.name == name)
    return found


def pairs(answer: Answer) -> dict[tuple[str, str], tuple[Any, ...]]:
    """Each pair's second mean less its first, with its interval and p-value."""
    table = answer.tables[1]
    assert table.name == "pairs"
    return {(str(row[0]), str(row[1])): row[2:] for row in table.rows}


@pytest.mark.benchmark
def test_the_two_processes_of_nist() -> None:
    """7.3.1: is the new process faster than the old one?"""
    done = COMPARE.calculate(dict(COMPARE.example))
    assert done.answer is not None
    groups = done.answer.tables[0].rows
    assert [row[1] for row in groups] == [11, 9]
    assert [row[2] for row in groups] == pytest.approx([36.0909, 32.2222], abs=5e-5)
    assert [row[3] for row in groups] == pytest.approx([4.9082, 2.5386], abs=5e-5)
    assert math.sqrt(value(done.answer, "statistic")) == pytest.approx(2.2694, abs=5e-5)
    assert value(done.answer, "error_degrees") == pytest.approx(15.5, abs=0.05)
    assert value(done.answer, "verdict") == "yes"


@pytest.mark.benchmark
def test_the_analysis_of_variance_of_nist() -> None:
    """7.4.3.3, one factor at three levels."""
    answer = answered(LEVELS, spread="same")
    assert value(answer, "statistic") == pytest.approx(9.59, abs=5e-3)
    assert value(answer, "p") == pytest.approx(0.00325, abs=5e-6)
    assert (value(answer, "degrees"), value(answer, "error_degrees")) == (2, 12)


@pytest.mark.benchmark
def test_the_intervals_of_tukey() -> None:
    """7.4.7.1; the handbook takes the second mean from the first in the last pairs."""
    found = pairs(answered([*LEVELS, FOURTH], spread="same"))
    known = {
        ("g1", "g2"): (0.29, 4.47),
        ("g1", "g3"): (1.13, 5.31),
        ("g1", "g4"): (-1.93, 2.25),
        ("g2", "g3"): (-1.25, 2.93),
        ("g2", "g4"): (-4.31, -0.13),
        ("g3", "g4"): (-5.15, -0.97),
    }
    assert set(found) == set(known)
    for pair, ends in known.items():
        assert found[pair][1:3] == pytest.approx(ends, abs=0.0101), pair


@pytest.mark.benchmark
def test_the_intervals_of_games_and_howell() -> None:
    """Newsom's table, on five values a group with its means and variances."""
    data: list[list[float]] = [[8, 8, 6, 4, 4], [10, 10, 9, 8, 8], [7, 6, 6, 6, 5]]
    found = pairs(answered(data))
    known = {
        ("g1", "g2"): (-0.0861, 6.0861, 0.056),
        ("g1", "g3"): (-3.0903, 3.0903, 1.0),
        ("g2", "g3"): (-4.6022, -1.3978, 0.002),
    }
    for pair, (low, high, p) in known.items():
        assert found[pair][1:3] == pytest.approx((low, high), abs=1e-4), pair
        assert found[pair][3] == pytest.approx(p, abs=5e-4), pair


@pytest.mark.benchmark
def test_the_certified_analysis_of_variance() -> None:
    """NIST StRD SiRstv: resistivity of silicon by five instruments, near 196 ohm cm."""
    data = [
        [196.3052, 196.1240, 196.1890, 196.2569, 196.3403],
        [196.3042, 196.3825, 196.1669, 196.3257, 196.0422],
        [196.1303, 196.2005, 196.2889, 196.0343, 196.1811],
        [196.2795, 196.1748, 196.1494, 196.1485, 195.9885],
        [196.2119, 196.1051, 196.1850, 196.0052, 196.2090],
    ]
    answer = answered(data, spread="same")
    assert value(answer, "statistic") == pytest.approx(1.18046237440255, rel=1e-9)


def welch(groups: list[list[float]]) -> tuple[float, float]:
    """Welch (1951): the statistic, and the degrees of freedom of its error."""
    weights = [len(one) / statistics.variance(one) for one in groups]
    total, count = math.fsum(weights), len(groups)
    middle = math.fsum(w * statistics.mean(one) for w, one in zip(weights, groups, strict=True))
    middle /= total
    above = math.fsum(
        w * (statistics.mean(one) - middle) ** 2 for w, one in zip(weights, groups, strict=True)
    ) / (count - 1)
    lack = math.fsum(
        (1 - w / total) ** 2 / (len(one) - 1) for w, one in zip(weights, groups, strict=True)
    )
    below = 1 + 2 * (count - 2) / (count**2 - 1) * lack
    return above / below, (count**2 - 1) / (3 * lack)


@settings(max_examples=examples(30))
@given(
    groups=st.lists(
        st.lists(st.integers(-50, 50), min_size=3, max_size=9, unique=True), min_size=2, max_size=4
    ),
    power=st.integers(-6, 6),
    offset=st.sampled_from([0, 1000]),
)
def test_welch_from_his_paper_in_any_unit(groups: list[list[int]], power: int, offset: int) -> None:
    data = [[(one + offset) * 10.0**power for one in group] for group in groups]
    answer = answered(data)
    statistic, freedom = welch([[float(one) for one in group] for group in groups])
    assert value(answer, "statistic") == pytest.approx(statistic, rel=1e-6, abs=1e-9)
    assert value(answer, "error_degrees") == pytest.approx(freedom, rel=1e-6)
    p = scipy.stats.f.sf(statistic, len(groups) - 1, freedom)
    assert value(answer, "p") == pytest.approx(p, rel=1e-5, abs=1e-9)


def test_two_groups_agree_with_their_one_interval() -> None:
    """The test and the interval of two groups are the same test, so they cannot disagree."""
    for spread in ("own", "same"):
        answer = answered(LEVELS[:2], spread=spread)
        ((_, _, low, _, p),) = [(0, *row) for row in pairs(answer).values()]
        assert p == pytest.approx(value(answer, "p"), rel=1e-6) and p < 0.05 and low > 0


NEAR = [[10.0, 10.2, 9.8, 10.1, 9.9], [10.0, 10.1, 9.9, 10.2, 9.8]]


@pytest.mark.parametrize(
    ("groups", "difference", "said"),
    [
        (LEVELS, None, "yes"),
        (LEVELS, 1, "yes"),
        (LEVELS, 20, "yes, but by less than matters"),
        (NEAR, None, "not enough data"),
        (NEAR, 0.01, "not enough data"),
        (NEAR, 1, "no"),
    ],
)
def test_the_verdict(groups: list[list[float]], difference: float | None, said: str) -> None:
    more = {} if difference is None else {"difference": difference}
    assert value(answered(groups, **more), "verdict") == said


def test_what_it_does_not_show_is_drawn_from_the_data() -> None:
    answer = answered(NEAR)
    (_, low, high, _) = pairs(answer)[("g1", "g2")]
    first = answer.not_shown[0]
    assert "not that the means are the same" in first and f"{max(-low, high):.4g}" in first
    assert any("5 values" in one for one in answer.not_shown)
    many = [[float(one % 7) for one in range(40)], [float(one % 7) + 9 for one in range(40)]]
    told = " ".join(answered(many).not_shown)
    assert "normal" not in told and "at random" in told and "single" in told


def test_groups_told_apart_with_no_pair_told_apart_say_so() -> None:
    low, high = [0.0, 1.0, 2.0, 3.0], [2.4, 3.4, 4.4, 5.4]
    answer = answered([low, low, high, high], spread="same")
    apart = [row for row in pairs(answer).values() if row[1] > 0 or row[2] < 0]
    assert value(answer, "verdict") == "yes" and apart == []
    assert any("no pair" in one for one in answer.not_shown)


def test_unequal_spreads_called_the_same_are_named() -> None:
    wide = [[1.0, 2.0, 3.0], [10.0, 50.0, 90.0]]
    told = [one for one in answered(wide, spread="same").not_shown if "The spread" in one]
    assert len(told) == 1 and "'g2'" in told[0] and "'g1'" in told[0]
    assert not [one for one in answered(wide).not_shown if "spread" in one]


@pytest.mark.parametrize(
    ("groups", "spread", "paths"),
    [
        ([[1, 2], [3, 3]], "own", ["/inputs/groups/1/values"]),
        ([[1, 1], [3, 3]], "own", ["/inputs/groups/0/values", "/inputs/groups/1/values"]),
        ([[1, 1], [3, 3]], "same", ["/inputs/groups"]),
        ([[1, 2]] * 11, "own", ["/inputs/groups"]),
        ([[1, 2]] * 21, "same", ["/inputs/groups"]),
        ([[1, 2], [3]], "same", ["/inputs/groups/1/values"]),
    ],
)
def test_groups_it_cannot_compare(groups: list[list[float]], spread: str, paths: list[str]) -> None:
    issues = COMPARE.calculate_here(asked(groups, spread=spread)).issues
    assert [(issue.code, issue.path) for issue in issues] == [("E412", path) for path in paths]


def test_a_constant_group_beside_one_that_varies_is_compared_under_the_same_spread() -> None:
    assert value(answered([[1.0, 2.0], [3.0, 3.0]], spread="same"), "p") > 0


def test_a_group_that_only_rounding_moves_is_constant() -> None:
    groups = [[1.0, 2, 3], [0.3, 0.1 + 0.2, 0.3]]
    (issue,) = COMPARE.calculate_here(asked(groups)).issues
    assert (issue.code, issue.path) == ("E412", "/inputs/groups/1/values")


def test_two_groups_of_one_name_are_refused() -> None:
    groups = [{"name": "a", "values": [1, 2]}, {"name": "a", "values": [3, 4]}]
    (issue,) = COMPARE.calculate_here({"groups": groups}).issues
    assert (issue.code, issue.path) == ("E412", "/inputs/groups/1/name")


def test_the_most_groups_are_answered_in_time() -> None:
    """Ten groups of their own spread have 45 pairs, each with its own degrees of freedom."""
    groups = [[float(at), at + 1.0 + at / 7] for at in range(10)]
    done = COMPARE.calculate(asked(groups, confidence=99.9))
    assert done.answer is not None, done.issues
    assert len(done.answer.tables[1].rows) == math.comb(10, 2)
    names = [row[0] for row in done.answer.tables[0].rows]
    assert [row[:2] for row in done.answer.tables[1].rows] == list(itertools.combinations(names, 2))


@pytest.mark.parametrize(
    ("groups", "spread"),
    [
        ([[8, 9, 5, 8, 3, 7], [9, 1, 0, 1], [1, 3, 4]], "own"),
        ([[6, 8, 8, 9], [4, 0, 7], [6, 4, 5, 6, 6]], "same"),
    ],
)
def test_a_pair_told_apart_is_a_difference_whatever_the_test_of_all_says(
    groups: list[list[float]], spread: str
) -> None:
    """Found in review: the answer was that none was found, or no, beside such an interval."""
    for more, said in (({}, "yes"), ({"difference": 12}, "yes, but by less than matters")):
        answer = answered(groups, spread=spread, **more)
        assert value(answer, "p") >= 0.05
        assert value(answer, "verdict") == said
        assert "in the intervals of 1 of the 3 pairs, such as" in answer.not_shown[0]


def test_every_pair_told_apart_is_counted_where_the_test_of_all_finds_none() -> None:
    """Found in review: the first such pair was called the only one."""
    apart = [[2.55, 3.55, 4.55], [5.45, 6.45, 7.45], [5.45, 6.45, 7.45]]
    answer = answered([*apart, *([[4.0, 5.0, 6.0]] * 6)], spread="same")
    assert value(answer, "p") >= 0.05 and value(answer, "verdict") == "yes"
    assert "2 of the 36 pairs, such as 'g1' and 'g2'," in answer.not_shown[0]


FAR = [1e12, 1e12 - 5, 1e12 - 9]
SMALL = [[0, 1e-4, 2e-4, 1e-4], [3e-4, 4e-4, 5e-4, 4e-4]]


def test_the_order_of_the_groups_does_not_change_the_answer() -> None:
    """Found in review: small values lost their digits beside a first group far from them."""
    first = pairs(answered([FAR, *SMALL]))[("g2", "g3")]
    last = pairs(answered([*SMALL, FAR]))[("g1", "g2")]
    assert first == pytest.approx(last, rel=1e-9) and first[3] == pytest.approx(0.0049, abs=5e-5)
    assert value(answered([[1000, 1001], [1e-14, 2e-14]]), "p") == pytest.approx(0.000318, abs=1e-6)


def test_the_smallest_numbers_are_told_apart_as_any_others() -> None:
    tiny = [[one * 1e-170 for one in group] for group in ([1, 2, 3, 2], [11, 12, 13, 12])]
    answer = answered(tiny)
    assert value(answer, "verdict") == "yes"
    assert not [one for one in answer.not_shown if "no pair" in one]


def test_each_group_its_own_spread_is_advised_only_where_it_is_answered() -> None:
    many = [[1.0, 2.0]] * 10 + [[0.0, 90.0]]
    for groups in ([[1.0, 2.0], [3.0, 3.0]], many):
        (told,) = (one for one in answered(groups, spread="same").not_shown if "The spread" in one)
        assert "with care" in told
