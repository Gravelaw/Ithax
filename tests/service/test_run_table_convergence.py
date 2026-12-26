"""The ``convergence`` table (#269; ``docs/decisions/2026-12-17-a-convergence-table-from-the-
service.md``): each metric's estimate over the first 2 to N replications, from the stored
``replications``. The route's own tests are in ``test_runs.py``."""

import json
import math
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from ithax.engines.process.writer import REPLICATIONS_SCHEMA
from ithax.runs.statistics import Estimate, estimate
from ithax.service.run_table import CONVERGENCE, CONVERGENCE_COLUMNS, Part, UnreadableTable
from ithax.service.run_table_child import table_text

#: The two-sided 95% Student t quantiles for 1 to 3 degrees of freedom, as printed in the
#: NIST/SEMATECH e-Handbook of Statistical Methods, section 1.3.6.7.2.
T95 = {2: 12.706, 3: 4.303, 4: 3.182}


def table(folder: Path, rows: list[tuple[Any, ...]]) -> Path:
    path = folder / "replications.parquet"
    columns = dict(zip(REPLICATIONS_SCHEMA.names, map(list, zip(*rows, strict=True)), strict=True))
    pq.write_table(pa.table(columns, REPLICATIONS_SCHEMA), path)
    return path


def rows_of(path: Path, confidence: float | None = 0.95, **part: Any) -> list[dict[str, Any]]:
    text = table_text(path, CONVERGENCE, "json", Part(**part, confidence=confidence))
    rows: list[dict[str, Any]] = json.loads(text)
    return rows


def runs(*values: float | None, metric: str = "till.wait.mean", first: int = 0) -> list[Any]:
    return [("default", first + at, metric, value, "s") for at, value in enumerate(values)]


def test_each_row_is_the_estimate_of_the_first_replications(tmp_path: Path) -> None:
    """The means and sample deviations of 2, 4, 6, 8 by hand, with the printed quantiles."""
    rows = rows_of(table(tmp_path, runs(2, 4, 6, 8)))
    assert [list(row) for row in rows] == [list(CONVERGENCE_COLUMNS)] * 3
    assert [(row["replications"], row["n"], row["mean"]) for row in rows] == [
        (2, 2, 3),
        (3, 3, 4),
        (4, 4, 5),
    ]
    deviations = {2: math.sqrt(2), 3: 2, 4: math.sqrt(20 / 3)}
    for row in rows:
        n = row["n"]
        assert row["half_width"] == pytest.approx(T95[n] * deviations[n] / math.sqrt(n), rel=2e-4)


def test_another_confidence_is_used(tmp_path: Path) -> None:
    """At 50% and 1 degree of freedom t is 1, so the half-width of 2 and 4 is 1."""
    [row] = rows_of(table(tmp_path, runs(2, 4)), 0.5)
    assert row["half_width"] == pytest.approx(1)


def test_the_first_replications_are_those_of_the_lowest_numbers(tmp_path: Path) -> None:
    """A search's confirmation does not number its replications from 0, and the rows of a table
    may come in any order."""
    rows = runs(2, 4, 6, first=30)
    path = table(tmp_path, [rows[2], rows[0], rows[1]])
    assert [(row["replications"], row["mean"]) for row in rows_of(path)] == [(2, 3), (3, 4)]


def test_an_undefined_value_is_left_out_of_the_average(tmp_path: Path) -> None:
    rows = rows_of(table(tmp_path, runs(math.nan, 4, math.nan, 8)))
    assert [(row["replications"], row["n"], row["mean"]) for row in rows] == [
        (2, 1, 4),
        (3, 1, 4),
        (4, 2, 6),
    ]
    assert [row["half_width"] is None for row in rows] == [True, True, False]
    [none] = rows_of(table(tmp_path, runs(math.nan, None)))
    assert (none["n"], none["mean"], none["half_width"]) == (0, None, None)


def test_scenarios_and_metrics_keep_the_order_of_the_table(tmp_path: Path) -> None:
    rows = [
        (scenario, replication, metric, 1.0, unit)
        for scenario in ("two", "one")
        for replication in range(2)
        for metric, unit in (("till.wait.mean", "s"), ("model.throughput", "1/s"))
    ]
    path = table(tmp_path, rows)
    found = [(row["scenario"], row["metric"], row["unit"]) for row in rows_of(path)]
    assert found == [
        ("two", "till.wait.mean", "s"),
        ("two", "model.throughput", "1/s"),
        ("one", "till.wait.mean", "s"),
        ("one", "model.throughput", "1/s"),
    ]
    assert [row["scenario"] for row in rows_of(path, metric="till.wait.mean")] == ["two", "one"]
    assert len(rows_of(path, scenario="one", metric="till.wait.mean")) == 1
    assert rows_of(path, metric="none") == []


@pytest.mark.parametrize(
    ("part", "counts"),
    [
        ({"points": 1}, [12]),
        ({"points": 2}, [2, 12]),
        ({"points": 3}, [2, 7, 12]),
        ({"points": 11}, list(range(2, 13))),
        ({"points": 10_000}, list(range(2, 13))),
        ({"offset": 3, "limit": 2}, [5, 6]),
        ({"offset": 9}, [11, 12]),
        ({"offset": 99}, []),
        ({"points": 3, "offset": 1, "limit": 1}, [7]),
    ],
)
def test_a_part_of_it(tmp_path: Path, part: dict[str, int], counts: list[int]) -> None:
    path = table(tmp_path, runs(*range(12)))
    assert [row["replications"] for row in rows_of(path, **part)] == counts


def test_one_replication_has_no_rows(tmp_path: Path) -> None:
    """A deterministic run has one, and its estimates no range."""
    assert rows_of(table(tmp_path, runs(1))) == []


def test_as_csv(tmp_path: Path) -> None:
    path = table(tmp_path, runs(4, math.nan))
    text = table_text(path, CONVERGENCE, "csv", Part(confidence=0.95)).decode()
    assert text.splitlines() == [",".join(CONVERGENCE_COLUMNS), "default,till.wait.mean,2,1,4.0,,s"]


@pytest.mark.parametrize(
    "rows",
    [
        [("default", None, "till.wait.mean", 1.0, "s"), *runs(1, 2)],
        runs(1.7e308, 1.7e308, -1.7e308),
        [(None, 0, None, 1.0, None), (None, 1, None, 2.0, None)],
        [*runs(1, 2), *runs(3, 4)],
        runs(math.inf, 1),
    ],
)
def test_odd_values_are_answered_or_refused(tmp_path: Path, rows: list[Any]) -> None:
    try:
        assert len(rows_of(table(tmp_path, rows))) <= len(rows)
    except UnreadableTable as refused:
        assert str(refused)


def test_a_page_works_out_only_its_own_estimates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first rows of a long run do not wait for the rest of it (review)."""
    path = table(tmp_path, runs(*map(float, range(400))))
    every = rows_of(path)
    asked: list[int] = []

    def counted(values: list[float], confidence: float) -> Estimate:
        asked.append(len(values))
        return estimate(values, confidence)

    monkeypatch.setattr("ithax.service.run_table_convergence.estimate", counted)
    assert rows_of(path, offset=3, limit=2) == every[3:5]
    assert asked == [5, 6]
