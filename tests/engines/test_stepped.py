"""The stepped engines' statistics and tables (spec 5 "Statistic definitions"; #440, #808)."""

from fractions import Fraction

import numpy as np

from ithax.engines.stepped import (
    REPLICATIONS_SCHEMA,
    TIMESERIES_SCHEMA,
    Recorder,
    Series,
    replications_table,
    timeseries_table,
)


def recorded(
    values: list[float], step_s: float = 1.0, every: int = 1, first: int = 0, chunk: int = 100
) -> Recorder:
    recorder = Recorder(1, Fraction(step_s), every, first)
    for start in range(0, len(values), chunk):
        recorder.add(np.array(values[start : start + chunk]).reshape(-1, 1))
    return recorder


def mean(values: list[float], step_s: float = 1.0) -> float:
    return recorded(values, step_s).statistics(0)["mean"]


def test_the_five_statistics() -> None:
    assert recorded([1.0, 5.0, 5.0, 3.0], 10.0).statistics(0) == {
        "final": 3.0,
        "max": 5.0,
        "min": 1.0,
        "time_of_max": 10.0,  # the first time the largest value is reached
        # Trapezoids: (1+5)/2*10 + (5+5)/2*10 + (5+3)/2*10 = 120, over 30 s.
        "mean": 4.0,
    }


def test_statistics_start_at_the_warmup() -> None:
    found = recorded([9.0, 5.0, 1.0, 3.0], 10.0, first=1).statistics(0)
    assert (found["max"], found["min"], found["time_of_max"]) == (5.0, 1.0, 10.0)
    assert found["mean"] == (3.0 * 10 + 2.0 * 10) / 20


def test_one_step_is_its_own_mean() -> None:
    assert mean([2.5]) == 2.5
    assert recorded([1.0, 2.5], first=1).statistics(0)["mean"] == 2.5


def test_a_pulse_between_two_records_counts_in_every_statistic() -> None:
    """#808: a dose for one step reported a maximum and a mean of 0. The records only thin the
    curve, however the steps come in."""
    pulse = [0.0, 0.0, 400.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    for chunk in (1, 2, 3, 100):
        for first in (0, 1, 2):
            thin = recorded(pulse, 0.25, every=4, first=first, chunk=chunk)
            assert thin.curve(0) == [0.0, 0.0, 0.0] and thin.times_s() == [0.0, 1.0, 2.0]
            found = thin.statistics(0)
            assert (found["max"], found["time_of_max"], found["min"]) == (400.0, 0.5, 0.0)
            assert found == recorded(pulse, 0.25, first=first).statistics(0)
    assert mean(pulse, 0.25) == 400.0 * 0.25 / 2.0


def test_the_tables_follow_spec_1s_layout() -> None:
    first, second = recorded([2.0, 4.0]), recorded([1.0, 1.0])
    series = [
        Series("a", 0, "stock.value", "1", first.times_s(), first.curve(0), first.statistics(0)),
        Series("a", 1, "flow.value", "1/d", [0.0, 1.0], [1.0, 1.0], second.statistics(0)),
    ]
    replications = replications_table(series)
    assert replications.schema == REPLICATIONS_SCHEMA
    rows = replications.to_pylist()
    assert [row["metric"] for row in rows[:5]] == [
        "stock.value.final",
        "stock.value.max",
        "stock.value.min",
        "stock.value.time_of_max",
        "stock.value.mean",
    ]
    assert rows[3]["unit"] == "s" and rows[4]["value"] == 3.0
    assert rows[5]["unit"] == "1/d" and rows[5]["replication"] == 1
    timeseries = timeseries_table(series)
    assert timeseries.schema == TIMESERIES_SCHEMA
    assert timeseries.num_rows == 4
    assert timeseries.to_pylist()[1] == {
        "scenario": "a",
        "replication": 0,
        "metric": "stock.value",
        "time_s": 1.0,
        "value": 4.0,
        "unit": "1",
    }


def test_a_finite_mean_stays_finite_and_exact_across_the_floats() -> None:
    """Review of PR #460: the trapezoid integral overflowed (1e200 s at 1e200) or
    underflowed (1e-200 s at 1e-200) where the mean is a plain finite float."""
    assert mean([1e200, 1e200], 1e200) == 1e200
    assert mean([1e-200, 1e-200], 1e-200) == 1e-200
    assert mean([1.7e308, -1.7e308, 1.7e308]) == 0.0


def test_a_mean_whose_half_sums_cancel_is_exact() -> None:
    """Review of PR #460, the second finding: within the old float-safe range, 1e100 and
    -1e100 cancelled the 1.0 between them; the mean is (1e100 + 1 + 1 - 1e100) / 4."""
    assert mean([1e100, 1.0, -1e100]) == 0.5


def test_the_first_step_below_zero_is_found_in_any_chunk() -> None:
    for chunk in (1, 2, 100):
        recorder = recorded([2.0, 1.0, 0.0, -1.0, -2.0, 3.0], 10.0, every=5, chunk=chunk)
        assert recorder.below_zero_at(0) == 30.0
    assert recorded([-1.0, 1.0]).below_zero_at(0) == 0.0
    assert recorded([0.0, -1e-30]).below_zero_at(0) == 1.0  # small, but the largest it has had


def test_a_value_below_zero_by_rounding_alone_is_not_below_zero() -> None:
    assert recorded([100.0, 0.0, -1e-14, 1.0], chunk=1).below_zero_at(0) is None
    assert recorded([0.0, 0.0]).below_zero_at(0) is None
