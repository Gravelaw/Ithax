"""The revised NIOSH lifting equation (spec 5 "Benchmarks", NIOSH lifting equation, example 1;
#779). The printed limits come from tables rounded to two decimals, so each is matched within 2%,
and the formula's own values, worked out by hand in ``docs/research/spec-5-people-methods.md``,
to two decimals."""

from typing import Any

import pytest

from ithax.calculators import CALCULATORS

NIOSH = CALCULATORS["niosh_lifting"]
#: Section 3.2.1's job, and the same job redesigned: closer, with a bin that cannot be gripped.
JOB: dict[str, Any] = dict(NIOSH.example)
REDESIGNED = {
    **JOB,
    "origin": {"horizontal": 10, "vertical": 15},
    "destination": {"horizontal": 12, "vertical": 63},
    "coupling": "poor",
}


def limits(inputs: dict[str, Any]) -> list[dict[str, Any]]:
    done = NIOSH.calculate(inputs)
    assert done.answer is not None and done.issues == (), done.issues
    (table,) = done.answer.tables
    names = [column.name for column in table.columns]
    return [dict(zip(names, row, strict=True)) for row in table.rows]


@pytest.mark.benchmark
@pytest.mark.parametrize(
    ("job", "printed", "formula", "index"),
    [
        (JOB, (16.3, 14.5), (16.03, 14.31), (2.7, 3.0)),
        (REDESIGNED, (35.1, 24.6), (34.93, 24.68), (1.3, 1.8)),
    ],
)
def test_example_1_of_the_manual(
    job: dict[str, Any],
    printed: tuple[float, float],
    formula: tuple[float, float],
    index: tuple[float, float],
) -> None:
    rows = limits(job)
    assert [row["place"] for row in rows] == ["Origin", "Destination"]
    for row, shown, exact, lifting in zip(rows, printed, formula, index, strict=True):
        assert row["recommended_weight_limit"] == pytest.approx(shown, rel=0.02)
        assert round(row["recommended_weight_limit"], 2) == exact
        assert row["lifting_index"] == pytest.approx(lifting, abs=0.1)


def task(**changed: Any) -> dict[str, Any]:
    """A lift at which every multiplier is 1, in inches and pounds."""
    ideal = {
        "units": "us",
        "load": 51,
        "origin": {"horizontal": 10, "vertical": 30},
        "destination": {"vertical": 40},
        "frequency": 0,
        "duration": "short",
        "coupling": "good",
    }
    return ideal | changed


def test_the_ideal_lift_has_the_load_constant_as_its_limit() -> None:
    (us,) = limits(task())
    assert us["recommended_weight_limit"] == 51 and us["lifting_index"] == 1
    metric = {"origin": {"horizontal": 25, "vertical": 75}, "destination": {"vertical": 100}}
    (row,) = limits(task(units="metric", load=23, **metric))
    assert row["recommended_weight_limit"] == 23 and row["lifting_index"] == 1


@pytest.mark.parametrize(
    ("name", "changed", "expected"),
    [
        # Tables 1 to 4, at the end of each range and just past it.
        ("horizontal", {"origin": {"horizontal": 25, "vertical": 30}}, 0.4),
        ("horizontal", {"origin": {"horizontal": 25.1, "vertical": 30}}, 0),
        ("horizontal", {"origin": {"horizontal": 3, "vertical": 30}}, 1),
        ("vertical", {"origin": {"horizontal": 10, "vertical": 0}}, 0.775),
        ("vertical", {"origin": {"horizontal": 10, "vertical": 70}}, 0.7),
        ("vertical", {"origin": {"horizontal": 10, "vertical": 70.1}}, 0),
        # A lift that ends out of reach has no limit above 0; a destination with a limit of its
        # own says it there, and the origin keeps its own.
        ("vertical", {"destination": {"vertical": 70}}, 1),
        ("vertical", {"destination": {"vertical": 70.1}}, 0),
        ("vertical", {"destination": {"vertical": 70.1, "horizontal": 10}}, 1),
        ("distance", {"destination": {"vertical": 100}}, 0.82 + 1.8 / 70),
        ("distance", {"destination": {"vertical": 100.1}}, 0),
        ("distance", {"destination": {"vertical": 25}}, 1),
        ("asymmetric", {"origin": {"horizontal": 10, "vertical": 30, "asymmetry": 135}}, 0.568),
        ("asymmetric", {"origin": {"horizontal": 10, "vertical": 30, "asymmetry": 135.1}}, 0),
        # Table 5, by the origin's height.
        ("frequency", {"frequency": 0.2}, 1),
        ("frequency", {"frequency": 5.5}, 0.775),
        ("frequency", {"frequency": 15}, 0.28),
        ("frequency", {"frequency": 15.1}, 0),
        ("frequency", {"frequency": 12, "origin": {"horizontal": 10, "vertical": 29}}, 0.37),
        # Past the last frequency allowed the limit is 0, not a value between it and 0.
        ("frequency", {"frequency": 12.5, "origin": {"horizontal": 10, "vertical": 29}}, 0),
        ("frequency", {"frequency": 12, "duration": "moderate"}, 0.21),
        ("frequency", {"frequency": 10, "duration": "long"}, 0.13),
        ("frequency", {"frequency": 0.1, "duration": "long"}, 0.85),
        # Table 7.
        ("coupling", {"coupling": "fair"}, 1),
        ("coupling", {"coupling": "fair", "origin": {"horizontal": 10, "vertical": 29}}, 0.95),
        ("coupling", {"coupling": "poor"}, 0.9),
    ],
)
def test_each_multiplier_follows_its_table(
    name: str, changed: dict[str, Any], expected: float
) -> None:
    row = limits(task(**changed))[0]
    assert row[name] == pytest.approx(expected, abs=1e-12)
    if expected == 0:
        assert row["recommended_weight_limit"] == 0 and row["lifting_index"] is None


def test_an_angle_at_the_destination_needs_its_horizontal_distance() -> None:
    done = NIOSH.calculate(task(destination={"vertical": 40, "asymmetry": 90}))
    (issue,) = done.issues
    assert (issue.code, issue.path) == ("E412", "/inputs/destination/horizontal")
    _, there = limits(task(destination={"vertical": 40, "asymmetry": 90, "horizontal": 10}))
    assert there["asymmetric"] == pytest.approx(0.712)


def test_the_destinations_grip_is_judged_at_its_own_height_and_its_frequency_at_the_origins() -> (
    None
):
    lift = {
        "origin": {"horizontal": 10, "vertical": 29},
        "destination": {"horizontal": 10, "vertical": 40},
        "coupling": "fair",
        "frequency": 13,
    }
    origin, destination = limits(task(**lift))
    assert (origin["coupling"], destination["coupling"]) == (0.95, 1)
    assert origin["frequency"] == destination["frequency"] == 0
