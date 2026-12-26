"""The part of a run's table that is asked for (#606; spec 3 ``GET .../tables/{name}``),
compared with the same choice made of the whole table's rows in Python."""

import json
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from ithax.engines.process.writer import TIMESERIES_SCHEMA
from ithax.service import run_table_child, run_table_part
from ithax.service.run_table import WHOLE, Part, UnreadableTable
from ithax.service.run_table_child import table_text

NAME = "timeseries"
SERIES = ("scenario", "replication", "metric")


@pytest.fixture
def path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Two scenarios, three replications, three metrics, the last with fewer rows; the metrics
    side by side at each time, over several batches and row groups."""
    monkeypatch.setattr(run_table_part, "BATCH_ROWS", 7)
    rows = [
        {"scenario": s, "replication": r, "metric": m, "time_s": 60.0 * at, "value": r + at / 8}
        for s in ("default", "é")
        for r in range(3)
        for at in range(11)
        for m in ("queue.length", "till.busy", "late")
        if m != "late" or at > 7
    ]
    table = pa.Table.from_pylist([{**row, "unit": "1"} for row in rows], TIMESERIES_SCHEMA)
    found = tmp_path / "timeseries.parquet"
    pq.write_table(table, found, row_group_size=50)
    return found


def rows_of(path: Path, part: Part = WHOLE) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = json.loads(table_text(path, NAME, "json", part))
    return rows


@pytest.mark.parametrize("offset", [0, 1, 49, 50, 51, 149, 150, 151, 10_000])
@pytest.mark.parametrize("limit", [None, 1, 50, 60])
def test_a_page_is_the_rows_from_its_offset_on(path: Path, offset: int, limit: int | None) -> None:
    whole = rows_of(path)
    assert len(whole) == 150
    end = None if limit is None else offset + limit
    assert rows_of(path, Part(offset=offset, limit=limit)) == whole[offset:end]


def test_a_page_decodes_no_row_group_before_it(path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[Any] = []
    read = pq.ParquetFile.iter_batches

    def iter_batches(self: Any, **options: Any) -> Any:
        asked.append(options["row_groups"])
        return read(self, **options)

    monkeypatch.setattr(pq.ParquetFile, "iter_batches", iter_batches)
    assert len(rows_of(path, Part(offset=120, limit=5))) == 5
    assert asked == [[2]]


@pytest.mark.parametrize(
    "wanted",
    [
        {"metric": "till.busy"},
        {"scenario": "é", "replication": 2},
        {"scenario": "default", "replication": 0, "metric": "late"},
        {"metric": "till"},
        {"replication": 7},
        {"scenario": ""},
    ],
)
def test_only_the_rows_named_are_given(path: Path, wanted: dict[str, Any]) -> None:
    expected = [r for r in rows_of(path) if all(r[k] == v for k, v in wanted.items())]
    assert rows_of(path, Part(**wanted)) == expected
    assert rows_of(path, Part(**wanted, offset=2, limit=3)) == expected[2:5]


@pytest.mark.parametrize("points", [1, 2, 3, 4, 7, 10, 11, 12, 10_000])
def test_each_series_keeps_its_first_and_last_and_rows_evenly_between(
    path: Path, points: int
) -> None:
    whole, thinned = rows_of(path), rows_of(path, Part(points=points))
    assert thinned == [row for row in whole if row in thinned], "in the table's order"
    for one in {tuple(row[key] for key in SERIES) for row in whole}:
        series = [row for row in whole if tuple(row[key] for key in SERIES) == one]
        last = len(series) - 1
        places = (
            range(len(series))
            if len(series) <= points
            else [last]
            if points == 1
            else [i * last // (points - 1) for i in range(points)]
        )
        kept = [row for row in thinned if tuple(row[key] for key in SERIES) == one]
        assert kept == [series[place] for place in places], one


def test_points_are_taken_of_the_rows_named_and_paged_after(path: Path) -> None:
    kept = rows_of(path, Part(metric="till.busy", points=2))
    assert [row["time_s"] for row in kept] == [0.0, 600.0] * 6
    assert rows_of(path, Part(metric="till.busy", points=2, offset=3, limit=2)) == kept[3:5]
    assert rows_of(path, Part(metric="absent", points=2)) == []


def test_a_part_of_a_table_past_the_row_limit_is_read(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The limit is on what is answered, not on the file."""
    monkeypatch.setattr(run_table_child, "MAX_TABLE_ROWS", 20)
    with pytest.raises(UnreadableTable, match="150 rows"):
        rows_of(path)
    assert len(rows_of(path, Part(offset=100, limit=20))) == 20
    assert len(rows_of(path, Part(metric="late"))) == 18
    with pytest.raises(UnreadableTable, match="decode to more"):
        rows_of(path, Part(offset=100, limit=21))


def test_a_missing_name_matches_nothing_and_is_a_series_of_its_own(tmp_path: Path) -> None:
    rows = [("a", 1.0), (None, 2.0), ("a", 3.0), (None, 4.0), (None, 5.0)]
    table = pa.Table.from_pylist(
        [
            {"scenario": "s", "replication": 0, "metric": m, "time_s": t, "value": t, "unit": "1"}
            for m, t in rows
        ],
        TIMESERIES_SCHEMA,
    )
    path = tmp_path / "timeseries.parquet"
    pq.write_table(table, path)
    assert [row["value"] for row in rows_of(path, Part(metric="a"))] == [1.0, 3.0]
    assert [row["value"] for row in rows_of(path, Part(points=1))] == [3.0, 5.0]
