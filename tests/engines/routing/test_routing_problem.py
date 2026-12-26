"""What a routing problem refuses, and its whole numbers
(``docs/specs/domains/routing.md``; #627)."""

import math
from fractions import Fraction
from typing import Any

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from ithax.engines.routing.problem import LARGEST, SMALLEST, Depot, Problem, Stop, Vehicle
from ithax.engines.routing.whole import FIXED_STEPS, PRICE_STEPS, STEPS, whole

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
    assert (numbers.demands, numbers.vehicles[0].capacity) == ((3,), 2)
    assert numbers.clock == 100 and numbers.windows == ((36, 48, 3),)
    assert numbers.times[0].tolist() == [[0, 5], [5, 0]]


def test_a_time_with_the_floats_noise_is_the_time_meant() -> None:
    hours = 8.2 * 3600
    assert hours != 29520
    stops = (Stop("a", x=3, y=4, service=60, earliest=hours, latest=hours),)
    numbers = whole(problem(stops, van(speed=0.05)))
    assert numbers.clock == 20 and numbers.windows == ((1476, 1476, 3),)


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
    v = whole(problem(vehicles=van(distance_cost=1, time_cost=1e-9, fixed_cost=1e12, speed=1)))
    assert v.vehicles[0].distance_cost == PRICE_STEPS and v.vehicles[0].time_cost == 1
    assert v.vehicles[0].fixed_cost == FIXED_STEPS
    alone = whole(problem(vehicles=van(distance_cost=0, fixed_cost=1e12 / 3)))
    assert alone.vehicles[0].distance_cost == 0 and alone.vehicles[0].fixed_cost > 0


def test_a_shift_shorter_than_a_unit_is_one_moment() -> None:
    short = van(earliest=1e6, latest=1e6 + 1.23456789e-3, speed=1)
    v = whole(problem(vehicles=short)).vehicles[0]
    assert v.latest is not None and v.earliest <= v.latest


def test_places_that_are_all_one_place() -> None:
    numbers = whole(problem((Stop("a"), Stop("b"))))
    assert numbers.distances.max() == 0 and numbers.largest == 0 and numbers.dearest >= 1


SIZES = st.one_of(st.just(0.0), st.floats(SMALLEST, LARGEST))


@given(
    way=SIZES,
    clock=st.lists(SIZES, min_size=3, max_size=3),
    limits=st.lists(st.none() | SIZES, min_size=3, max_size=3),
    speed=st.floats(SMALLEST, LARGEST),
)
def test_needs_are_rounded_up_and_limits_down_for_any_sizes(
    way: float, clock: list[float], limits: list[float | None], speed: float
) -> None:
    """Whatever the sizes, a whole number stands for no less than a need and no more than a
    limit, to a billionth of the largest number there."""
    service, earliest, more = clock
    stops = (Stop("a", x=way, service=service, earliest=earliest, latest=earliest + more),)
    if earliest + more > LARGEST or way / speed > LARGEST:
        return
    capacity, max_distance, max_time = limits
    asked = problem(
        stops,
        van(speed=speed, capacity=capacity, max_distance=max_distance, max_time=max_time),
    )
    numbers = whole(asked)
    unit = float(numbers.clock)
    noise = 1e-9 * STEPS * unit
    opens, closes, spent = numbers.windows[0]
    assert float(numbers.times[0][0, 1] * unit) >= way / speed - noise
    assert spent * unit >= service - noise
    if closes is not None:
        assert opens <= closes and closes * unit <= earliest + more + noise
    limit = numbers.vehicles[0].max_time
    assert limit is None or (max_time is not None and limit * unit <= max_time + noise)
    assert numbers.largest <= STEPS + 1
    assert isinstance(numbers.clock, Fraction)
