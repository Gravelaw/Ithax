"""The step check of a system dynamics run, on its own (spec 5; #805)."""

from fractions import Fraction

import numpy as np
import pytest

from ithax.engines.stepped import Recorder
from ithax.engines.system_dynamics.step_check import (
    as_record,
    moved,
    overshoot,
    share_for,
    step_issue,
    terms,
    unseen,
)
from ithax.model.sd_expressions import SyntaxProblem, parse


def recorded(*measures: list[float]) -> Recorder:
    found = Recorder(len(measures), Fraction(1), 1)
    found.add(np.array(measures).T)
    return found


def test_a_move_is_judged_against_the_measure_s_size() -> None:
    """A stock that empties from 100 ends near 0 at either step: a move of 1e-9 against 1e-10
    is no wrong answer, and one of 2 is."""
    assert moved("s", ["a"], recorded([100.0, 1e-9]), recorded([100.0, 1e-10])) == []
    [low, final] = moved("s", ["a"], recorded([100.0, 2.0]), recorded([100.0, 0.0]))
    assert (low.metric, final.metric) == ("a.min", "a.final")  # the mean moved by 1%, no more
    assert (final.value, final.half, final.share) == (2.0, 0.0, 0.02)


def test_the_furthest_comes_first_and_values_near_the_largest_float_compare() -> None:
    found = moved(
        "s",
        ["a", "b"],
        recorded([1.0, 1.1], [1e308, 1.7e308]),
        recorded([1.0, 1.0], [0.0, -1.7e308]),
    )
    assert found[0].metric.startswith("b.") and found[0].share == pytest.approx(2.0)


def test_a_measure_that_is_zero_at_half_the_step_still_counts() -> None:
    assert [item.share for item in moved("s", ["a"], recorded([0.0, 5.0]), recorded([0.0, 0.0]))]


@pytest.mark.parametrize(
    ("values", "growth"),
    [
        ([1.0, -2.0, 4.0, -8.0, 16.0, -32.0], 2.0),
        ([5.0, 1.0, -2.0, 4.0, -8.0, 16.0, -32.0], 2.0),  # only the last steps are read
        ([1.0, -1.0, 1.0, -1.0, 1.0, -1.0], None),  # it swings, and does not grow
        ([1.0, 2.0, 4.0, 8.0, 16.0], None),
        ([16.0, -8.0, 4.0, -2.0, 1.0], None),
        ([1.0, 1.0, 1.0, 1.0], None),
        ([1.0, -2.0, 4.0], None),  # too few to tell
    ],
)
def test_overshoot(values: list[float], growth: float | None) -> None:
    assert overshoot(np.array(values)) == growth


def test_the_share_suggested() -> None:
    assert share_for(1.5) == 40  # (1 + 1.5) / 0.1 = 25
    assert share_for(1e200) == 100
    assert share_for(None, 0.03) == 4  # 3 times, and a quarter more
    assert share_for(None, 1e300) == 100


def test_no_issue_when_nothing_moved() -> None:
    assert step_issue(as_record(0, [], None, None), Fraction(1), "d", "Euler, step 1 d") is None


def test_the_message_counts_what_it_does_not_show() -> None:
    names = ["a", "b"]
    found = moved("s", names, recorded([0.0, 5.0], [0.0, 5.0]), recorded([0.0, 4.0], [0.0, 4.0]))
    issue = step_issue(as_record(2, found, None, None), Fraction(1, 3), "d", "Euler, step 1/3 d")
    assert len(found) == 6 and issue is not None
    assert issue.path == "/experiments/2/time_step" and "so do 4 more." in issue.message
    assert "by 40, to about 0.00833333 d" in issue.hint


@pytest.mark.parametrize(
    ("text", "named", "number"),
    [
        ("a - b", {"a": 1.0, "b": 1.0}, 0.0),
        ("$k * (a - 20) / b", {}, 0.0),  # a quotient is no sum
        ("$k * (a - 20)", {"a": 3.0}, 60.0),
        ("(a - 20) * 2 - (-a)", {"a": 2.0}, 40.0),
        ("a * 6e23", {"a": 6e23}, 0.0),
        ("a * b + 1e300 * (1e300 * c)", {"c": 1e300}, 0.0),
        ("max(a, 5) + time", {}, 0.0),
        ("0.1 + 0.2 - 0.3", {}, 0.3),
    ],
)
def test_the_terms_of_an_expression(text: str, named: dict[str, float], number: float) -> None:
    tree = parse(text)
    assert not isinstance(tree, SyntaxProblem)
    assert terms(tree, lambda _: 3.0) == (named, number)


def pulse(start: str, end: str, first: str = "<", last: str = "<") -> str:
    """A rate of 1 from ``start`` to ``end``, and 0 outside."""
    return f"if_then_else(time {first} {start}, 0, if_then_else(time {last} {end}, 1, 0))"


@pytest.mark.parametrize(
    ("text", "found"),
    [
        (pulse("1.3", "1.35"), (1.3, 1.35)),
        (pulse("1.3", "1.6"), None),  # 1.5 falls in it, at half the step
        (pulse("1.5", "1.6"), None),  # it starts on a step, and holds there
        (pulse("1.5", "1.6", "<="), (1.5, 1.6)),  # it starts just after one
        (pulse("1.4", "1.5"), (1.4, 1.5)),  # it ends just before one
        (pulse("1.4", "1.5", "<", "<="), None),
        ("if_then_else(0 - time > -1.4, 0, if_then_else(-time >= -1.5, 1, 0))", None),
        ("if_then_else(0 - time > -1.4, 0, if_then_else(-time > -1.5, 1, 0))", (1.4, 1.5)),
        (pulse("$on", "$on + $wide / 60", "<="), (3.0, 3.05)),  # both parameters are 3
        ("if_then_else(2 * time - 1 < 1.6, 0, 1) * if_then_else(time < 1.35, 1, 0)", (1.3, 1.35)),
        ("if_then_else(time == 1.25, 1, 0)", (1.25, 1.25)),
        ("if_then_else(time == 1.5, 1, 0)", None),
        (pulse("11.3", "11.35"), None),  # after the run's end
        ("if_then_else(time < 1.3, 1, 0)", None),  # one change, with steps on both sides
        ("if_then_else(level < 1.3, if_then_else(level < 1.35, 1, 0), 0)", None),  # no time
        ("if_then_else(time * time < 1.7, 0, if_then_else(time < 1.35, 1, 0))", None),  # curved
        ("if_then_else(time / 0 < 1.3, 0, if_then_else(time < 1.35, 1, 0))", None),
    ],
)
def test_a_stretch_of_time_no_step_falls_in(text: str, found: tuple[float, float] | None) -> None:
    """#1024, for steps of 0.5 (half of 1) in a run of 10."""
    tree = parse(text)
    assert not isinstance(tree, SyntaxProblem)
    result = unseen(tree, lambda _: 3.0, Fraction(1, 2), Fraction(10))
    assert result == (None if found is None else pytest.approx(found))


def test_a_step_s_time_is_compared_as_the_run_computes_it() -> None:
    """Three steps of 0.1 are at 0.3, not at 0.30000000000000004."""
    tree = parse(pulse("0.3", "0.35"))
    assert not isinstance(tree, SyntaxProblem)
    assert unseen(tree, lambda _: 0.0, Fraction(1, 10), Fraction(1)) is None
