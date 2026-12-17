"""The derived ``convergence`` table (#269, judge decision on #548): the estimate a run would
have reported after its first k replications, for k from 2 to N.

The worked example is the Student t interval of NIST/SEMATECH e-Handbook of Statistical
Methods, section 7.2.2.1, on the values 1, 2, 3, 4, with t from its table 1.3.6.7.2 (two-sided
95%: 12.706 for 1 degree of freedom, 4.303 for 2, 3.182 for 3):

- k = 2: mean 1.5, s = 0.7071, half-width 12.706 x 0.7071 / √2 = 6.353;
- k = 3: mean 2, s = 1, half-width 4.303 x 1 / √3 = 2.484;
- k = 4: mean 2.5, s = 1.2910, half-width 3.182 x 1.2910 / 2 = 2.054.
"""

import math

import pyarrow as pa
import pytest

from ithax.runs.statistics import CONVERGENCE_SCHEMA, across_replications, convergence


def replications(rows: list[tuple[str, int, str, float, str]]) -> pa.Table:
    names = ("scenario", "replication", "metric", "value", "unit")
    return pa.table({name: [row[at] for row in rows] for at, name in enumerate(names)})


def worked(
    values: list[float], first: int = 0, metric: str = "m"
) -> list[tuple[str, int, str, float, str]]:
    return [("base", first + at, metric, value, "s") for at, value in enumerate(values)]


def test_the_worked_example_gives_each_prefix_s_interval() -> None:
    table = convergence(replications(worked([1, 2, 3, 4])), 0.95)
    assert table.schema == CONVERGENCE_SCHEMA
    rows = table.to_pylist()
    assert [(row["replications"], row["n"]) for row in rows] == [(2, 2), (3, 3), (4, 4)]
    assert [row["mean"] for row in rows] == [1.5, 2.0, 2.5]
    assert [round(row["half_width"], 3) for row in rows] == [6.353, 2.484, 2.054]
    assert {(row["scenario"], row["metric"], row["unit"]) for row in rows} == {("base", "m", "s")}


def test_the_row_at_n_is_the_summary_s_estimate_exactly() -> None:
    # Values whose floating-point sums depend on the order they are added in.
    values = [0.1 * (index % 7) + 1e6 * (index % 3) + 1 / (index + 3) for index in range(40)]
    rows_in = worked(values) + worked([v * 2 for v in values], metric="w")
    table = replications(rows_in[::-1])  # the summary does not depend on the row order
    summary = across_replications(table, ["base"], 0.95)["base"]
    found = {
        row["metric"]: row
        for row in convergence(table, 0.95).to_pylist()
        if row["replications"] == 40
    }
    for metric, item in summary.items():
        assert found[metric]["mean"] == item.estimate.mean
        assert found[metric]["half_width"] == item.estimate.half_width
        assert found[metric]["n"] == item.estimate.n
        assert found[metric]["unit"] == item.unit


def test_nan_values_are_left_out_and_counted_in_n() -> None:
    rows = convergence(replications(worked([1, math.nan, 3, math.nan, 5])), 0.95).to_pylist()
    assert [(row["replications"], row["n"]) for row in rows] == [(2, 1), (3, 2), (4, 2), (5, 3)]
    assert rows[0]["mean"] == 1 and rows[0]["half_width"] is None
    assert rows[1]["mean"] == 2 and rows[1]["half_width"] == pytest.approx(
        12.706 * math.sqrt(2) / math.sqrt(2), abs=1e-3
    )
    nothing = convergence(replications(worked([math.nan, math.nan])), 0.95).to_pylist()
    assert nothing == [
        {
            "scenario": "base",
            "metric": "m",
            "replications": 2,
            "n": 0,
            "mean": None,
            "half_width": None,
            "unit": "s",
        }
    ]


def test_the_run_s_own_confidence_is_used() -> None:
    at_90 = convergence(replications(worked([1, 2, 3])), 0.90).to_pylist()
    # t for 2 degrees of freedom at 90% two-sided is 2.920 (NIST table 1.3.6.7.2).
    assert at_90[-1]["half_width"] == pytest.approx(2.920 / math.sqrt(3), abs=1e-3)


def test_replications_are_taken_in_number_order_from_wherever_they_start() -> None:
    # A search's confirmation numbers its replications from search.replications (spec 1).
    rows = worked([4, 3, 2, 1], first=10)
    table = convergence(replications([rows[2], rows[0], rows[3], rows[1]]), 0.95).to_pylist()
    assert [row["replications"] for row in table] == [2, 3, 4]
    # The first two by number are 4 and 3.
    assert table[0]["mean"] == 3.5


def test_scenarios_and_metrics_keep_the_table_s_order() -> None:
    rows = [
        ("two", 0, "b", 1.0, "1"),
        ("two", 1, "b", 2.0, "1"),
        ("one", 0, "a", 1.0, "1"),
        ("one", 1, "a", 3.0, "1"),
    ]
    table = convergence(replications(rows), 0.95).to_pylist()
    assert [(row["scenario"], row["metric"]) for row in table] == [("two", "b"), ("one", "a")]
    # A metric with one replication has no row.
    assert convergence(replications(worked([1.0])), 0.95).num_rows == 0
