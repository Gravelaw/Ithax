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


def test_the_first_population_draws_every_integer_of_a_small_range() -> None:
    """Without a first point too (review of PR #405)."""
    space = pareto.Space(lows=(0.0,), highs=(2.0,), integer=(True,))
    asked = pareto.NsgaII(space, objectives=2, constraints=0, population=30, seed=3).ask()
    assert {point[0] for point in asked} == {0.0, 1.0, 2.0}


def test_no_new_point_is_an_empty_ask_and_nothing_to_tell() -> None:
    """pymoo returns no population once duplicate elimination leaves none (review of PR
    #405): the ask is empty, and telling it nothing is refused."""
    space = pareto.Space(lows=(1.5,), highs=(1.5,), integer=(False,))
    found = pareto.NsgaII(space, objectives=2, constraints=0, population=2, seed=1, first=[1.5])
    assert found.ask() == [(1.5,)]
    found.tell([[0.0, 0.0]], [[]])
    assert found.ask() == []
    with pytest.raises(ValueError, match="0 points"):
        found.tell([[0.0, 0.0]], [[]])


def test_a_satisfied_margin_that_overflowed_keeps_its_point_feasible() -> None:
    """Review of PR #405: -inf is satisfied and +inf broken, as the search judges them; a
    mean that is not finite is still a defined point, ranked as it is."""
    found = driver(constraints=1)
    batch = found.ask()
    points: list[list[float] | None] = [[0.0, 0.0]] * len(batch)
    points[1] = [math.inf, -math.inf]
    margins = [[math.inf]] * len(batch)
    margins[0] = [-math.inf]
    margins[1] = [-1.0]
    found.tell(points, margins)
    assert sorted(found.front()) == [[0.0, 0.0], [math.inf, -math.inf]]


def test_a_value_beyond_1e300_keeps_its_place_in_the_order() -> None:
    """Review of PR #405: [1e301, 0] and [2e301, 0] were both told as [1e300, 0]."""
    found = driver()
    batch = found.ask()
    points: list[list[float] | None] = [[1e301, 0.0], [2e301, 0.0]]
    points += [[3e301, 0.0]] * (len(batch) - 2)
    found.tell(points, [[] for _ in batch])
    assert found.front() == [[1e301, 0.0]]


def test_every_integer_appears_in_the_first_population_when_the_range_fits() -> None:
    """Review of PR #405 (tills 1 to 2 tried only 1): the integers are dealt in a shuffled
    cycle, the baseline first, so a range of at most ``population`` values is covered whole."""
    for seed in range(20):
        for high in (1.0, 2.0, 3.0):
            space = pareto.Space(lows=(0.0, 1.5), highs=(high, 1.5), integer=(True, False))
            found = pareto.NsgaII(
                space, objectives=2, constraints=0, population=4, seed=seed, first=[0.0, 1.5]
            )
            asked = found.ask()
            assert asked[0] == (0.0, 1.5)
            assert {point[0] for point in asked} == {float(k) for k in range(int(high) + 1)}
