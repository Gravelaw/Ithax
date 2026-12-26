"""What a routing problem refuses, and its whole numbers
(``docs/specs/domains/routing.md``; #627)."""

import math
from typing import Any

import numpy as np
import pytest

from ithax.engines.routing.problem import Depot, Problem, Stop, Vehicle
from ithax.engines.routing.whole import DEAREST, MOST_PENALTY, ROUNDED_STEPS, whole

DEPOT = Depot("depot")
VAN = Vehicle("van", "depot", "depot")


def problem(
    stops: tuple[Stop, ...] = (Stop("a", x=3, y=4),),
    vehicles: tuple[Vehicle, ...] = (VAN,),
    **more: Any,
) -> Problem:
    return Problem((DEPOT,), stops, vehicles, **more)


def van(**settings: Any) -> tuple[Vehicle, ...]:
    return (Vehicle("van", "depot", "depot", **settings),)


SQUARE = np.array([[0.0, 1.0], [2.0, 0.0]])


@pytest.mark.parametrize(
    ("make", "says"),
    [
        (lambda: problem(stops=()), "needs a depot, a stop and a vehicle"),
        (lambda: problem(stops=tuple(Stop(f"s{k}") for k in range(1001))), "1001 stops are more"),
        (lambda: problem(stops=(Stop("a"), Stop("a"))), "share an id"),
        (lambda: problem(stops=(Stop("depot"),)), "share an id"),
        (lambda: problem(vehicles=(VAN, VAN)), "share an id"),
        (lambda: problem(vehicles=(Vehicle("van", "depot", "a"),)), "a depot that is not there"),
        (lambda: problem(vehicles=van(count=0)), "count of 1 or more"),
        (lambda: problem(stops=(Stop("a", demand=-1),)), "-1 is not 0 or from"),
        (lambda: problem(stops=(Stop("a", x=math.nan),)), "nan is not 0 or from"),
        (lambda: problem(vehicles=van(capacity=math.inf)), "inf is not 0 or from"),
        (lambda: problem(vehicles=van(speed=0)), "speed is 0"),
        (lambda: problem(vehicles=van(distance_cost=0)), "no vehicle costs anything"),
        (lambda: problem(vehicles=van(latest=9, earliest=9, speed=1)), "ends before it starts"),
        (lambda: problem(stops=(Stop("a", earliest=9, latest=8),)), "window of a ends before"),
        (lambda: problem(vehicles=van(max_time=9)), "needs a table of times or every speed"),
        (lambda: problem(stops=(Stop("a", earliest=9),)), "needs a table of times or every speed"),
        (lambda: problem(distances=np.zeros((3, 3))), "does not fit 2 places"),
        (lambda: problem(distances=-SQUARE), "a table holds a number"),
        (lambda: problem(distances=SQUARE + 1), "from a place to itself"),
        (lambda: problem(times=SQUARE * math.nan), "a table holds a number"),
    ],
)
def test_a_problem_that_cannot_be_meant_is_refused(make: Any, says: str) -> None:
    with pytest.raises(ValueError, match=says):
        make()


def test_distances_are_straight_lines_or_the_table() -> None:
    assert problem().ways.tolist() == [[0, 5], [5, 0]]
    assert problem(distances=SQUARE).ways.tolist() == SQUARE.tolist()
    fast = problem(vehicles=van(speed=2, max_time=60))
    assert fast.travel(fast.vehicles[0]).tolist() == [[0, 2.5], [2.5, 0]]


def test_numbers_with_a_shared_unit_are_kept_exactly() -> None:
    stops = (Stop("a", demand=0.3, x=3000, y=4000, service=300, earliest=3600, latest=4800),)
    numbers = whole(problem(stops, van(capacity=0.2, speed=10, latest=10_000, max_distance=9500)))
    assert numbers.distances.tolist() == [[0, 10], [10, 0]]  # of 500 m
    assert numbers.vehicles[0].max_distance == 19
    assert numbers.demands[0] * 2 == numbers.vehicles[0].capacity * 3  # type: ignore[operator]
    assert numbers.begins == 3060  # a leg of 500 s, and a little more, before the window
    assert numbers.clock == 20 and numbers.windows == ((27, 87, 15),)
    assert numbers.times[0].tolist() == [[0, 25], [25, 0]]


def test_a_time_with_the_floats_noise_is_the_time_meant() -> None:
    hours = 8.2 * 3600
    assert hours != 29520
    stops = (Stop("a", x=3, y=4, service=60, earliest=hours, latest=hours),)
    numbers = whole(problem(stops, van(speed=0.05)))
    # The clock starts at 8:10, more than the leg of 100 s before.
    assert numbers.begins == 29_400
    assert numbers.clock == 20 and numbers.windows == ((6, 6, 3),)


def test_a_limit_that_no_route_comes_to_is_left_out() -> None:
    far = van(capacity=1e12, max_distance=1e12, max_time=1e12, latest=1e12, speed=1)
    numbers = whole(problem((Stop("a", demand=1, x=3, y=4, latest=1e12),), far))
    v = numbers.vehicles[0]
    assert (v.capacity, v.max_distance, v.max_time, v.latest) == (None, None, None, None)
    assert numbers.windows[0][1] is None and numbers.distances.max() == 1


def test_the_prices_share_one_unit_of_money() -> None:
    kinds = (
        Vehicle("a", "depot", "depot", fixed_cost=30, distance_cost=0.5, time_cost=0, speed=1),
        Vehicle("b", "depot", "depot", fixed_cost=0, distance_cost=1.25, time_cost=0.25, speed=1),
    )
    numbers = whole(problem(vehicles=kinds))  # one unit is 5 m, and 5 s
    prices = [(v.fixed_cost, v.distance_cost, v.time_cost) for v in numbers.vehicles]
    assert prices == [(24, 2, 0), (0, 5, 1)]


def test_a_price_is_never_rounded_to_nothing() -> None:
    (v,) = whole(
        problem(vehicles=van(distance_cost=1, time_cost=1e-9, fixed_cost=1e12, speed=1))
    ).vehicles
    assert v.time_cost >= 1 and v.distance_cost > v.time_cost and v.fixed_cost > v.distance_cost


def test_prices_that_share_no_unit_keep_their_proportions() -> None:
    kinds = (
        Vehicle(
            "a", "depot", "depot", fixed_cost=1e9 / 3, distance_cost=0.7, time_cost=0.011, speed=3
        ),
        Vehicle(
            "b", "depot", "depot", fixed_cost=1e8 / 3, distance_cost=0.1, time_cost=0.013, speed=3
        ),
    )
    asked = problem((Stop("a", x=77.7, y=333.3),), kinds)
    a, b = whole(asked).vehicles
    assert a.fixed_cost / b.fixed_cost == pytest.approx(10, rel=1e-6)
    assert a.distance_cost / b.distance_cost == pytest.approx(7, rel=0.01)


def test_a_broken_limit_costs_more_than_it_saves_and_fits_64_bits() -> None:
    """A thousand stops, with every limit and prices that share no unit."""
    stops = tuple(
        Stop(f"s{k}", demand=1 + k / 7, x=k * 7.77, y=k % 13, service=k / 3, latest=1e5 + k / 9)
        for k in range(1000)
    )
    limits = {"capacity": 1e4 / 3, "max_distance": 1e5 / 7, "max_time": 1e5 / 9, "speed": 1.7}
    numbers = whole(problem(stops, van(fixed_cost=150, distance_cost=0.0005, count=99, **limits)))
    (v,) = numbers.vehicles
    leg = v.distance_cost * int(numbers.distances.max())
    part = int(numbers.distances.max()) // 1000  # what counts as past a limit
    assert numbers.penalty * part >= 2 * max(leg, v.fixed_cost)
    for table in (numbers.distances, *numbers.times):
        assert numbers.penalty * 2 * 1000 * int(table.max()) <= MOST_PENALTY
    assert numbers.penalty * sum(numbers.demands) <= MOST_PENALTY


def test_a_leg_past_every_limit_does_not_coarsen_the_unit() -> None:
    ways = np.array([[0, 100, 1e9], [100, 0, 100], [100, 100, 0]])
    stops = (Stop("a"), Stop("b"))
    limited = whole(problem(stops, van(max_distance=600), distances=ways))
    assert limited.distances.tolist() == [[0, 1, 12], [1, 0, 1], [1, 1, 0]]
    assert (
        whole(problem(stops, van(max_distance=0), distances=ways)).distances.min(
            initial=9, where=ways > 0
        )
        > 0
    )
    free = whole(
        problem(stops, (*van(max_distance=600), Vehicle("w", "depot", "depot")), distances=ways)
    )
    assert free.distances[0, 2] == ROUNDED_STEPS


def test_a_shift_with_no_whole_unit_in_it_is_not_used() -> None:
    short = Vehicle(
        "short", "depot", "depot", earliest=5e5 + 0.1234567, latest=5e5 + 0.2234567, speed=1
    )
    free = Vehicle("free", "depot", "depot", speed=1)
    assert [
        v.kind for v in whole(problem((Stop("a", earliest=9e5 + 1 / 3),), (short, free))).vehicles
    ] == [1]


def test_places_that_are_all_one_place() -> None:
    numbers = whole(problem((Stop("a"), Stop("b"))))
    assert numbers.distances.max() == 0 and numbers.penalty >= 1


def test_prices_of_ways_that_are_all_nothing_still_fit() -> None:
    dear = van(fixed_cost=6e-7, distance_cost=2e11, time_cost=3e6, speed=1)
    (v,) = whole(problem((Stop("a"),), dear)).vehicles
    assert v.distance_cost <= DEAREST and v.fixed_cost >= 1


def test_numbers_too_far_apart_for_one_unit_are_rounded() -> None:
    """A third of a second beside the largest number there is."""
    stops = (Stop("a", service=1 / 3, earliest=1e12), Stop("b", latest=0.0))
    numbers = whole(problem(stops, van(speed=1)))
    assert numbers.windows == ((ROUNDED_STEPS, None, 1), (0, 0, 0))
