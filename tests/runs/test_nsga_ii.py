"""pymoo's NSGA-II driven by ask and tell (#401; spec 2 "Several objectives: a Pareto
search"; ``docs/decisions/2026-12-05-pymoo-nsga-ii.md``).

``pareto.NsgaII`` proposes points within each variable's bounds, integer variables
rounded, the first point of the first population being the one given; it is told each
point's minimization vector (``None`` when undefined) and constraint margins (feasible at
0 or less), and repeats exactly for a seed.
"""

import math

import pytest

from ithax.runs import pareto


def driver(seed: int = 7, first: list[float] | None = None, constraints: int = 0) -> pareto.NsgaII:
    space = pareto.Space(lows=(1.0, 0.0), highs=(10.0, 1.0), integer=(True, False))
    return pareto.NsgaII(
        space, objectives=2, constraints=constraints, population=6, seed=seed, first=first
    )


def test_the_first_point_is_the_one_given_and_integers_are_rounded_within_bounds() -> None:
    asked = driver(first=[3.0, 0.5]).ask()
    assert len(asked) == 6 and asked[0] == (3.0, 0.5)
    for whole, real in asked:
        assert whole == round(whole) and 1 <= whole <= 10 and 0 <= real <= 1


def test_the_same_seed_repeats_and_another_differs() -> None:
    def generations(seed: int) -> list[list[tuple[float, ...]]]:
        found = driver(seed)
        asked = []
        for _ in range(3):
            batch = found.ask()
            asked.append(batch)
            found.tell([[x, -y] for x, y in batch], [[] for _ in batch])
        return asked

    assert generations(7) == generations(7)
    assert generations(7) != generations(8)


def test_the_front_holds_only_feasible_defined_points() -> None:
    found = driver(constraints=1)
    batch = found.ask()
    points: list[list[float] | None] = [
        [0.0, 0.0],
        [-1.0, -1.0],
        None,
        [math.inf, 0.0],
        [5.0, 5.0],
        [1.0, -2.0],
    ]
    margins = [[0.0], [1.0], [0.0], [0.0], [-1.0], [math.inf]]
    found.tell(points[: len(batch)], margins[: len(batch)])
    assert found.front() == [[0.0, 0.0]]


def test_a_batch_told_with_the_wrong_length_is_refused() -> None:
    found = driver()
    found.ask()
    with pytest.raises(ValueError, match="6 points"):
        found.tell([[0.0, 0.0]], [[]])
