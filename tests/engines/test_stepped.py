"""The stepped engines' statistics and tables (spec 5 "Statistic definitions"; #440)."""

import pytest

from ithax.engines.stepped import (
    REPLICATIONS_SCHEMA,
    TIMESERIES_SCHEMA,
    Series,
    replications_table,
    statistics,
    timeseries_table,
)


def test_the_five_statistics() -> None:
    found = statistics([0.0, 10.0, 20.0, 30.0], [1.0, 5.0, 5.0, 3.0], 0.0)
    assert found == {
        "final": 3.0,
        "max": 5.0,
        "min": 1.0,
        "time_of_max": 10.0,  # the first time the largest value is reached
        # Trapezoids: (1+5)/2*10 + (5+5)/2*10 + (5+3)/2*10 = 120, over 30 s.
        "mean": 4.0,
    }


def test_statistics_start_at_the_warmup() -> None:
    found = statistics([0.0, 10.0, 20.0, 30.0], [9.0, 5.0, 1.0, 3.0], 10.0)
    assert (found["max"], found["min"], found["time_of_max"]) == (5.0, 1.0, 10.0)
    assert found["mean"] == pytest.approx((3.0 * 10 + 2.0 * 10) / 20)


def test_one_sample_is_its_own_mean() -> None:
    assert statistics([5.0], [2.5], 0.0)["mean"] == 2.5


def test_the_tables_follow_spec_1s_layout() -> None:
    series = [
        Series("a", 0, "stock.value", "1", [0.0, 1.0], [2.0, 4.0]),
        Series("a", 1, "flow.value", "1/d", [0.0, 1.0], [1.0, 1.0]),
    ]
    replications = replications_table(series, {"a": 0.0})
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
    assert statistics([0.0, 1e200], [1e200, 1e200], 0.0)["mean"] == 1e200
    assert statistics([0.0, 1e-200], [1e-200, 1e-200], 0.0)["mean"] == 1e-200
    assert statistics([0.0, 1.0, 2.0], [1.7e308, -1.7e308, 1.7e308], 0.0)["mean"] == 0.0


def test_a_mean_whose_half_sums_cancel_is_exact() -> None:
    """Review of PR #460, the second finding: within the old float-safe range, 1e100 and
    -1e100 cancelled the 1.0 between them; the mean is (1e100 + 1 + 1 - 1e100) / 4."""
    assert statistics([0.0, 1.0, 2.0], [1e100, 1.0, -1e100], 0.0)["mean"] == 0.5
