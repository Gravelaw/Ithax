"""Control charts (spec 5 "Benchmarks", domain quality; #949): against the worked examples of
NIST's handbook, and the Western Electric rules read off a chart drawn by hand."""

import itertools
import math
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.calculators import CALCULATORS, Answer

SINGLE = CALCULATORS["individuals_chart"]
DEFECTS = CALCULATORS["defects_chart"]
DEFECTIVES = CALCULATORS["defectives_chart"]


def value(answer: Answer, name: str) -> Any:
    (found,) = (item.value for item in answer.values if item.name == name)
    return found


def rows(answer: Answer) -> list[dict[str, Any]]:
    (table,) = answer.tables
    names = [column.name for column in table.columns]
    return [dict(zip(names, row, strict=True)) for row in table.rows]


def limits(answer: Answer) -> tuple[Any, ...]:
    return tuple(value(answer, name) for name in ("lower", "centre", "upper"))


@pytest.mark.benchmark
def test_the_flow_rates_of_nist() -> None:
    answer = SINGLE.calculate(dict(SINGLE.example)).answer
    assert answer is not None
    assert limits(answer) == pytest.approx((45.8159, 50.81, 55.8041), abs=5e-5)
    assert (value(answer, "verdict"), value(answer, "signals")) == ("yes", "none")


@pytest.mark.benchmark
def test_the_defects_of_25_wafers() -> None:
    answer = DEFECTS.calculate(dict(DEFECTS.example)).answer
    assert answer is not None
    assert limits(answer) == pytest.approx((4, 16, 28), abs=1e-12)
    assert (value(answer, "verdict"), value(answer, "signals")) == ("no", "24")
    assert rows(answer)[23]["signal"] == "above the upper limit"


@pytest.mark.benchmark
def test_the_share_defective_of_30_wafers() -> None:
    answer = DEFECTIVES.calculate(dict(DEFECTIVES.example)).answer
    assert answer is not None
    assert limits(answer) == pytest.approx((0.0524, 0.2313, 0.4102), abs=5.1e-5)
    assert value(answer, "signals") == "15, 23"


def test_samples_of_unlike_size_each_have_their_limits() -> None:
    done = DEFECTIVES.calculate({"defective": [5, 10, 40], "inspected": [50, 100, 200]})
    assert done.answer is not None
    centre = 55 / 350
    assert value(done.answer, "centre") == pytest.approx(centre, rel=1e-15)
    assert not [item for item in done.answer.values if item.name in ("lower", "upper")]
    for row, size in zip(rows(done.answer), (50, 100, 200), strict=True):
        reach = 3 * math.sqrt(centre * (1 - centre) / size)
        assert row["upper"] == pytest.approx(centre + reach, rel=1e-14)
        assert row["inspected"] == size
        lower = centre - reach
        assert row["lower"] == (None if lower < 0 else pytest.approx(lower, rel=1e-14))


def test_a_share_or_a_count_has_no_limit_past_what_it_can_be() -> None:
    few = DEFECTS.calculate({"defects": [1, 2, 0, 3]}).answer
    many = DEFECTIVES.calculate({"defective": [19, 18], "inspected": [20, 20]}).answer
    assert few is not None and many is not None
    assert value(few, "lower") is None and value(few, "upper") > 3
    assert value(many, "upper") is None and value(many, "lower") > 0
    below = SINGLE.calculate({"values": [1, -1, 1]}).answer
    assert below is not None and value(below, "lower") < 0


def signals(at_sds: list[float], rules: str = "all") -> list[tuple[int, str]]:
    """What signals on a chart of counts with its centre at 10,000 and a deviation of 100."""
    padding = 10_000 * 40  # keeps the centre where it is, whatever the points add
    counts = [10_000 + round(100 * one) for one in at_sds]
    given = [*counts, *([10_000] * 40), 2 * 10_000 * len(counts) - sum(counts)]
    assert sum(given) == padding + 10_000 * (2 * len(counts))
    given[-1:] = _spread_out(given[-1], len(counts))
    answer = DEFECTS.calculate({"defects": given, "rules": rules}).answer
    assert answer is not None and value(answer, "centre") == 10_000
    return [
        (row["at"], row["signal"])
        for row in rows(answer)[: len(counts)]
        if row["signal"] is not None
    ]


def _spread_out(total: int, over: int) -> list[int]:
    return [total // over + (1 if at < total % over else 0) for at in range(over)]


@pytest.mark.parametrize(
    ("points", "found"),
    [
        ([3.0], []),
        ([3.01], [(1, "above the upper limit")]),
        ([0.0, -3.01], [(2, "below the lower limit")]),
        ([2.1, 0, 2.1], [(3, "2 of 3 more than 2 standard deviations above the centre")]),
        ([2.1, 0, 0, 2.1], []),
        ([2.1, -2.1, 0], []),
        ([-2.1, -2.1, 0], [(2, "2 of 3 more than 2 standard deviations below the centre")]),
        (
            [1.1, 1.1, 0, 1.1, 1.1, 0],
            [(5, "4 of 5 more than 1 standard deviation above the centre")],
        ),
        ([0.1] * 9, [(8, "8 in a row above the centre"), (9, "8 in a row above the centre")]),
        ([-0.1] * 7 + [0], []),
    ],
)
def test_the_western_electric_rules(points: list[float], found: list[tuple[int, str]]) -> None:
    assert signals(points) == found
    assert signals(points, "limits") == [one for one in found if "limit" in one[1]]


def test_what_it_does_not_show_is_drawn_from_the_data() -> None:
    few = SINGLE.calculate(dict(SINGLE.example)).answer
    assert few is not None
    told = " ".join(few.not_shown)
    assert "With 10 points, fewer than 25" in told and "steady, not good" in told
    assert "drift" in told and "92 points" not in told
    enough = DEFECTS.calculate({**DEFECTS.example, "rules": "all"}).answer
    assert enough is not None
    told = " ".join(enough.not_shown)
    assert "changed at 24" in told and "fewer than 25" not in told and "92 points" in told
    assert "rough" not in told
    rough = DEFECTIVES.calculate({"defective": [1, 0, 2], "inspected": [10, 20, 30]}).answer
    assert rough is not None and "expected in the smallest sample" in " ".join(rough.not_shown)
    rare = DEFECTS.calculate({"defects": [0, 1]}).answer
    most = DEFECTIVES.calculate({"defective": [19, 18, 20, 19], "inspected": [20] * 4}).answer
    assert most is not None and "5 good pieces are expected in the smallest" in " ".join(
        most.not_shown
    )
    assert rare is not None and "5 defects are expected in a unit" in " ".join(rare.not_shown)
    # Two of the three samples are large enough, and the smallest is not.
    one = DEFECTIVES.calculate({"defective": [2, 30, 30], "inspected": [6, 90, 90]}).answer
    assert one is not None and "5 defective pieces are expected" in " ".join(one.not_shown)


def test_many_signals_are_counted_and_not_all_named() -> None:
    answer = SINGLE.calculate({"values": [0.0] * 500 + [100.0] * 500}).answer
    assert answer is not None
    assert value(answer, "signals") == "1, 2, 3, 4, 5, 6, 7, 8, 9, 10 and 990 more"


@pytest.mark.parametrize(
    ("kind", "inputs", "paths"),
    [
        ("individuals_chart", {"values": [3, 3, 3]}, ["/inputs/values"]),
        ("individuals_chart", {"values": [0.3, 0.1 + 0.2, 0.3]}, ["/inputs/values"]),
        ("individuals_chart", {"values": [3]}, ["/inputs/values"]),
        ("defects_chart", {"defects": [0, 0]}, ["/inputs/defects"]),
        ("defects_chart", {"defects": [0, 1.5]}, ["/inputs/defects/1"]),
        ("defectives_chart", {"defective": [0, 0], "inspected": [5, 5]}, ["/inputs/defective"]),
        ("defectives_chart", {"defective": [5, 5], "inspected": [5, 5]}, ["/inputs/defective"]),
        ("defectives_chart", {"defective": [1, 2], "inspected": [5]}, ["/inputs/inspected"]),
        ("defectives_chart", {"defective": [1, 2], "inspected": [5] * 3}, ["/inputs/inspected"]),
        ("defectives_chart", {"defective": [6, 2], "inspected": [5, 5]}, ["/inputs/defective/0"]),
    ],
)
def test_inputs_with_no_chart(kind: str, inputs: dict[str, object], paths: list[str]) -> None:
    issues = CALCULATORS[kind].calculate(inputs).issues
    assert [(issue.code, issue.path) for issue in issues] == [("E412", path) for path in paths]


@pytest.mark.parametrize(
    ("kind", "inputs"),
    [
        (
            "defectives_chart",
            {"defective": [8, 22, 27, 16, 20, 20, 20, 25, 22], "inspected": [100] * 9},
        ),
        ("defectives_chart", {"defective": [2, 7, 2, 7], "inspected": [9] * 4, "rules": "all"}),
    ],
)
def test_a_point_on_a_limit_or_on_the_centre_is_not_beyond_it(
    kind: str, inputs: dict[str, Any]
) -> None:
    """Found in review: rounding put the limit, or the mean of tenths, a hair past the point."""
    answer = CALCULATORS[kind].calculate(inputs).answer
    assert answer is not None and value(answer, "signals") == "none"


@pytest.mark.parametrize("size", [1e-162, 1e-163, 1e-300])
def test_the_smallest_numbers_are_charted_as_any_others(size: float) -> None:
    """Found in review: the square of the spread was too small for a float, and the limits met."""
    answer = SINGLE.calculate({"values": [one * size for one in SINGLE.example["values"]]}).answer
    assert answer is not None and value(answer, "signals") == "none"
    assert value(answer, "upper") == pytest.approx(55.8041 * size, rel=1e-5, abs=0)


def test_a_mean_of_tenths_is_the_number_typed() -> None:
    """Found in review: the mean came out a hair below 2.6, and nine points on it above it."""
    given = {"values": [2.6] * 9 + [2.8, 2.6, 2.4, 2.6], "rules": "all"}
    answer = SINGLE.calculate(given).answer
    assert answer is not None and value(answer, "signals") == "10, 12"


def test_equal_counts_have_limits_from_their_mean() -> None:
    answer = DEFECTS.calculate({"defects": [5, 5, 5]}).answer
    assert answer is not None and limits(answer) == pytest.approx((None, 5, 5 + 3 * math.sqrt(5)))


def test_counts_with_nothing_in_them_are_told_as_counts() -> None:
    issue = DEFECTIVES.calculate({"defective": [5, 5], "inspected": [5, 5]}).issues[0]
    assert issue.message.startswith("Every piece is defective") and "finely" not in str(issue.hint)


@pytest.mark.parametrize("size", [1, 6, 14, 27, 100, 399])
def test_a_limit_of_exactly_0_or_1_is_shown_as_it_is(size: int) -> None:
    """Found in review: the centre less its reach came out a hair below 0, or above a point."""
    # The share is 9 / (n + 9), and so are three standard deviations of a sample of n.
    bad = [size] * 9 + [0] * size
    good = [size - one for one in bad]
    for counts, name, limit in ((bad, "lower", 0), (good, "upper", 1)):
        answer = DEFECTIVES.calculate({"defective": counts, "inspected": [size] * len(counts)})
        assert answer.answer is not None and value(answer.answer, name) == limit


@settings(max_examples=60, deadline=None)
@given(st.lists(st.tuples(st.integers(1, 40), st.integers(0, 40)), min_size=4, max_size=14))
def test_a_point_with_no_signal_is_within_the_limits_shown(samples: list[tuple[int, int]]) -> None:
    sizes = [size for size, _ in samples]
    bad = [min(size, count) for size, count in samples]
    for kind, inputs in (
        ("defectives_chart", {"defective": [*bad, 1], "inspected": [*sizes, 2]}),
        ("defects_chart", {"defects": [*bad, 1]}),
        ("individuals_chart", {"values": [one / 10 for one in [*bad, 41]]}),
    ):
        answer = CALCULATORS[kind].calculate(inputs).answer
        assert answer is not None
        for row in rows(answer):
            low, high = row["lower"], row["upper"]
            inside = (low is None or low <= row["value"]) and (high is None or row["value"] <= high)
            assert inside == (row["signal"] is None)


@pytest.mark.parametrize("rules", ["limits", "all"])
def test_too_few_measurements_are_not_said_to_be_in_control(rules: str) -> None:
    for values in ([0, 0, 0, 9], [0, 9], [0, 0, 9, 9]):
        few = SINGLE.calculate({"values": values, "rules": rules}).answer
        assert few is not None and value(few, "verdict") == "not enough data"
        assert "Fewer than 5 measurements" in few.not_shown[0]
        # Found in review, twice: a chart that cannot signal spoke of what makes it signal.
        assert not any("signal" in told or "drift" in told for told in few.not_shown)
    five = SINGLE.calculate({"values": [0, 0, 0, 0, 9], "rules": rules}).answer
    assert five is not None and value(five, "verdict") == "no"


@pytest.mark.parametrize(
    ("defective", "inspected", "verdict"),
    [
        ([0, 1], [1, 1], "not enough data"),
        # Limits of exactly 0 and 1, which no share passes.
        ([2, 7] * 15, [9] * 30, "not enough data"),
        ([6, 6, 0, 0, 0], [6] * 5, "not enough data"),
        # No sample of these sizes can pass its limits, though one lies between 0 and 1.
        ([0, 1], [9, 9], "not enough data"),
        ([0, 1], [9, 10], "yes"),
        ([9, 0], [9, 10], "no"),
    ],
)
def test_samples_too_small_to_signal_are_not_said_to_be_in_control(
    defective: list[int], inspected: list[int], verdict: str
) -> None:
    given = {"defective": defective, "inspected": inspected}
    answer = DEFECTIVES.calculate(given).answer
    assert answer is not None and value(answer, "verdict") == verdict
    small = verdict == "not enough data"
    assert ("inspect more" in answer.not_shown[0]) == small
    # Found in review: a chart that no share can leave was also said to be left by chance.
    assert any("rough" in told for told in answer.not_shown) != small


def test_what_is_said_to_be_too_small_never_signals() -> None:
    """Every pair of samples of at most 9 pieces, and every count in them."""
    for one, two in itertools.product(range(1, 10), repeat=2):
        for a, b in itertools.product(range(one + 1), range(two + 1)):
            answer = DEFECTIVES.calculate({"defective": [a, b], "inspected": [one, two]}).answer
            assert answer is None or value(answer, "signals") == "none"


def test_runs_are_said_to_come_up_by_chance_where_few_are_expected() -> None:
    """Found in review: with one defect in nine units, runs below the centre were called rare."""
    few = DEFECTS.calculate({"defects": [*[0] * 8, 1] * 3, "rules": "all"}).answer
    small = DEFECTIVES.calculate(
        {"defective": [*[0] * 9, 1], "inspected": [1] * 10, "rules": "all"}
    ).answer
    for answer in (few, small):
        assert answer is not None and value(answer, "verdict") == "no"
        assert any("far more often than the once in 92" in told for told in answer.not_shown)
    many = DEFECTS.calculate({**DEFECTS.example, "rules": "all"}).answer
    assert many is not None and any("about once in 92" in told for told in many.not_shown)


def test_a_chart_of_all_rules_never_says_it_looks_for_points_outside_only() -> None:
    for count in (2, 4, 5, 30):
        answer = DEFECTS.calculate({"defects": [9, 8] * count, "rules": "all"}).answer
        short = DEFECTS.calculate({"defects": [9] * (count - 1) + [8], "rules": "all"}).answer
        assert answer is not None and short is not None
        assert "looks only" not in " ".join([*answer.not_shown, *short.not_shown])


@pytest.mark.parametrize(
    ("defective", "inspected", "warned"),
    [
        ([9, 9, 0, 0], [9] * 4, True),
        ([0, 1, 0, 1, 0], [1] * 5, False),
        ([0, 1] * 5, [1] * 10, True),
    ],
)
def test_small_samples_warn_of_runs_by_chance_only_where_a_run_can_signal(
    defective: list[int], inspected: list[int], warned: bool
) -> None:
    """Found in review: four samples signalled unwarned, and five that cannot were warned."""
    given = {"defective": defective, "inspected": inspected, "rules": "all"}
    answer = DEFECTIVES.calculate(given).answer
    assert answer is not None and value(answer, "verdict") != "yes"
    told = " ".join(answer.not_shown)
    assert ("come up by chance" in told) == ("make more signals" in told) == warned
