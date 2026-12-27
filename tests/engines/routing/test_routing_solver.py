"""The routing core against every plan there is (``docs/specs/domains/routing.md``; #627).

``cheapest`` tries each way to share a few stops between the vehicles and each order, with the
start of each route chosen for the least cost. It shares no code with the product: it drives a
route from the problem's own numbers."""

import math
from collections.abc import Iterator
from itertools import pairwise, permutations
from random import Random

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ithax.engines.routing import solver
from ithax.engines.routing.plan import PlanBroken, plan_of
from ithax.engines.routing.problem import LARGEST, SMALLEST, Depot, Problem, Stop, Table, Vehicle
from ithax.engines.routing.solver import UNLIMITED, Outcome, _Until, solve, solver_version
from ithax.engines.routing.whole import _since, whole


def drive(problem: Problem, kind: int, order: tuple[int, ...], start: float) -> float | None:
    """What the route costs from ``start``, or ``None`` when it breaks a limit."""
    vehicle, base = problem.vehicles[kind], len(problem.depots)
    names = [depot.id for depot in problem.depots]
    path = [names.index(vehicle.start), *(base + k for k in order), names.index(vehicle.end)]
    legs = list(pairwise(path))
    times = problem.travel(vehicle)
    clock, way = start, sum(problem.ways[a, b] for a, b in legs)
    for (a, b), k in zip(legs, order, strict=False):
        stop = problem.stops[k]
        clock = max(clock + times[a, b], stop.earliest)
        if clock > (math.inf if stop.latest is None else stop.latest) + 1e-9:
            return None
        clock += stop.service
    clock += times[legs[-1]]
    pairs = [
        (sum(problem.stops[k].demand for k in order), vehicle.capacity),
        (way, vehicle.max_distance),
        (clock, vehicle.latest),
        (clock - start, vehicle.max_time),
        (vehicle.earliest, start),
    ]
    if any(limit is not None and value > limit + 1e-9 for value, limit in pairs):
        return None
    return float(
        vehicle.fixed_cost + vehicle.distance_cost * way + vehicle.time_cost * (clock - start)
    )


def route_cost(problem: Problem, kind: int, order: tuple[int, ...]) -> float:
    """The least the route costs. Its time out bends only where a stop is reached as its window
    opens or closes, so those starts are enough."""
    vehicle, base = problem.vehicles[kind], len(problem.depots)
    times, starts, passed = problem.travel(vehicle), [vehicle.earliest], 0.0
    here = [depot.id for depot in problem.depots].index(vehicle.start)
    for k in order:
        stop = problem.stops[k]
        passed += times[here, base + k]
        starts += [end - passed for end in (stop.earliest, stop.latest) if end is not None]
        passed, here = passed + stop.service, base + k
    costs = [drive(problem, kind, order, start) for start in starts]
    return min((cost for cost in costs if cost is not None), default=math.inf)


def shares(count: int, vehicles: int) -> Iterator[tuple[tuple[int, ...], ...]]:
    """Every way to give ``count`` stops to ``vehicles``, in every order."""
    for order in permutations(range(count + vehicles - 1)):
        routes: list[list[int]] = [[]]
        for item in order:
            if item < count:
                routes[-1].append(item)
            else:
                routes.append([])
        yield tuple(map(tuple, routes))


def cheapest(problem: Problem) -> float:
    kinds = [k for k, vehicle in enumerate(problem.vehicles) for _ in range(vehicle.count)]
    known: dict[tuple[int, tuple[int, ...]], float] = {}
    best = math.inf
    for routes in set(shares(len(problem.stops), len(kinds))):
        total = 0.0
        for kind, order in zip(kinds, routes, strict=True):
            if order:
                if (kind, order) not in known:
                    known[kind, order] = route_cost(problem, kind, order)
                total += known[kind, order]
        best = min(best, total)
    return best


def table(rng: Random, size: int) -> Table:
    ways = np.array([[rng.randint(1, 30) for _ in range(size)] for _ in range(size)], np.float64)
    np.fill_diagonal(ways, 0)
    return ways


def random_problem(rng: Random) -> Problem:
    """Four stops, two depots and two kinds of vehicle, some limits tight and some absent."""
    straight = rng.random() < 0.5

    def maybe(value: float, chance: float = 0.5) -> float | None:
        return value if rng.random() < chance else None

    stops = []
    for k in range(4):
        opens = rng.choice([0, 0, rng.randint(1, 60)])
        stops.append(
            Stop(
                f"s{k}",
                demand=rng.randint(0, 9) / 10,
                x=rng.randint(-20, 20),
                y=rng.randint(-20, 20),
                service=rng.choice([0, 5, 2.5]),
                earliest=opens,
                latest=maybe(opens + rng.randint(0, 60)),
            )
        )
    vehicles = tuple(
        Vehicle(
            f"v{k}",
            start=rng.choice("ab"),
            end=rng.choice("ab"),
            count=2 - k,
            capacity=maybe(rng.randint(8, 20) / 10, 0.7),
            earliest=rng.choice([0, 10]),
            latest=maybe(rng.randint(60, 200)),
            max_distance=maybe(rng.randint(40, 120)),
            max_time=maybe(rng.randint(40, 120)),
            fixed_cost=rng.choice([0, 0, 25]),
            distance_cost=rng.choice([1, 2]),
            time_cost=rng.choice([0, 0, 1]),
            speed=rng.choice([0.7, 1, 2]),
        )
        for k in range(2)
    )
    return Problem(
        depots=(Depot("a", -5, 0), Depot("b", 5, 5)),
        stops=tuple(stops),
        vehicles=vehicles,
        distances=None if straight else table(rng, 6),
        times=None if straight else table(rng, 6),
    )


@pytest.mark.parametrize("number", range(60))
def test_the_plan_is_the_cheapest_there_is(number: int) -> None:
    problem = random_problem(Random(number))
    best = cheapest(problem)
    outcome = solve(problem, seed=number, patience=1_500)
    if best == math.inf:
        assert outcome.plan is None
    else:
        assert outcome.plan is not None
        # Prices are searched to a thousandth of the largest.
        assert best - 1e-6 <= outcome.plan.cost <= best * 1.002


def test_the_random_problems_have_both_answers() -> None:
    answers = [cheapest(random_problem(Random(number))) == math.inf for number in range(60)]
    assert 5 <= sum(answers) <= 40


def small(**vehicle: float) -> Problem:
    """A square of three stops round a depot, 1 km a side."""
    return Problem(
        depots=(Depot("depot"),),
        stops=(Stop("a", 2, 0, 1000), Stop("b", 3, 1000, 1000), Stop("c", 4, 1000, 0)),
        vehicles=(Vehicle("van", "depot", "depot", count=3, **vehicle),),
    )


def test_one_round_when_nothing_limits_it() -> None:
    outcome = solve(small(), patience=200)
    assert outcome.plan is not None
    assert outcome.plan.distance == outcome.plan.cost == 4000
    (route,) = outcome.plan.routes
    assert {visit.stop for visit in route.visits} == {"a", "b", "c"} and route.load == 9
    assert outcome.stopped == "patience" and outcome.steps >= 200


def test_two_rounds_when_the_load_needs_them() -> None:
    outcome = solve(small(capacity=5), patience=200)
    assert outcome.plan is not None
    assert sorted(route.load for route in outcome.plan.routes) == [4, 5]
    assert outcome.plan.distance == pytest.approx(2000 + 2000 + math.sqrt(2) * 1000)


@pytest.mark.parametrize("size", [1e-6, 1, 1e6])
def test_the_plan_does_not_depend_on_the_size_of_the_units(size: float) -> None:
    rng = Random(5)
    places = [(rng.random(), rng.random(), rng.random()) for _ in range(30)]
    costs = []
    for scale in (1.0, size):
        problem = Problem(
            depots=(Depot("depot"),),
            stops=tuple(
                Stop(f"s{k}", z * scale, x * scale, y * scale) for k, (x, y, z) in enumerate(places)
            ),
            vehicles=(Vehicle("van", "depot", "depot", count=9, capacity=2.5 * scale),),
        )
        outcome = solve(problem, patience=1_500)
        assert outcome.plan is not None
        costs.append(outcome.plan.cost / scale)
    assert costs[1] == pytest.approx(costs[0], rel=0.02)


def test_an_appointment_between_two_units_is_kept() -> None:
    """A window of one moment, with travel times that are not whole numbers of anything."""
    stops = (
        Stop(
            "a", x=1234.5, y=77.7, service=300, earliest=28_800.123456789, latest=28_800.123456789
        ),
        Stop("b", x=-999.9, y=1e5, service=300, earliest=0, latest=43_200),
    )
    van = Vehicle("van", "depot", "depot", latest=86_400, speed=13.9)
    outcome = solve(Problem((Depot("depot"),), stops, (van,)), patience=200)
    assert outcome.plan is not None
    first = next(v for v in outcome.plan.routes[0].visits if v.stop == "a")
    assert first.starts == pytest.approx(28_800.123456789, rel=1e-9)


def test_a_limit_met_exactly_is_kept() -> None:
    """Ten loads of 0.1 fill a vehicle of 1, and a round of 2,000 m passes a limit of 2,000."""
    stops = tuple(Stop(f"s{k}", 0.1, 100 * k, 0) for k in range(1, 11))
    van = Vehicle("van", "depot", "depot", capacity=1, max_distance=2000)
    outcome = solve(Problem((Depot("depot"),), stops, (van,)), patience=300)
    assert outcome.plan is not None and outcome.plan.distance == 2000


@pytest.mark.parametrize(("count", "fixed"), [(300, 500), (500, 150)])
def test_a_large_fleet_with_a_cost_for_each_van_has_a_plan(count: int, fixed: float) -> None:
    """Far from the depot, an overloaded van saves a long way and a van (review of #627)."""
    rng = Random(1)
    stops = tuple(
        Stop(f"s{k}", 1, 50_000 + rng.uniform(-3000, 3000), rng.uniform(-3000, 3000))
        for k in range(count)
    )
    van = Vehicle(
        "van", "depot", "depot", count=count, capacity=10, fixed_cost=fixed, distance_cost=0.0005
    )
    outcome = solve(Problem((Depot("depot"),), stops, (van,)), patience=300)
    assert outcome.plan is not None
    assert len(outcome.plan.routes) <= count / 10 * 1.1


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_prices_of_very_different_units_are_kept(seed: int) -> None:
    """Times in whole minutes beside straight lines: a unit of time is a thousand of distance."""
    rng = Random(seed)
    stops = tuple(
        Stop(f"s{k}", x=rng.uniform(0, 2e4), y=rng.uniform(0, 2e4), service=300, latest=28_800)
        for k in range(4)
    )
    places = Problem((Depot("depot"),), stops, (Vehicle("any", "depot", "depot", speed=1),)).ways
    times = np.ceil(places / 10 / 60) * 60
    kinds = (
        Vehicle("van", "depot", "depot", latest=28_800, distance_cost=0.0008, time_cost=0.005),
        Vehicle("bike", "depot", "depot", latest=28_800, distance_cost=0.0001, time_cost=0.00501),
    )
    problem = Problem((Depot("depot"),), stops, kinds, places, times)
    outcome = solve(problem, patience=1_500)
    assert outcome.plan is not None
    assert outcome.plan.cost == pytest.approx(cheapest(problem), rel=1e-6)


def windowed(kinds: tuple[Vehicle, ...]) -> Problem:
    """A hundred stops with windows of two hours in a square of 50 km."""
    rng = Random(0)
    stops = []
    for k in range(100):
        opens = rng.randrange(0, 21_600, 60)
        x, y = rng.uniform(0, 5e4), rng.uniform(0, 5e4)
        stops.append(Stop(f"s{k}", rng.randint(1, 10), x, y, 300, opens, opens + 7200))
    return Problem((Depot("depot", 25_000, 25_000),), tuple(stops), kinds)


def test_a_dear_spare_vehicle_does_not_make_the_plan_dearer() -> None:
    """Its price once left the others too few steps to tell them apart (review of #627)."""

    def kind(name: str, distance_cost: float, fixed_cost: float = 0) -> Vehicle:
        return Vehicle(
            name,
            "depot",
            "depot",
            count=30,
            capacity=100,
            latest=36_000,
            fixed_cost=fixed_cost,
            distance_cost=distance_cost,
            time_cost=0.005,
            speed=15,
        )

    kinds = (kind("dear", 0.0005), kind("cheap", 0.00042))
    spare = kind("spare", 0.0005, 10_000)
    without = solve(windowed(kinds), patience=1_500).plan
    beside = solve(windowed((*kinds, spare)), patience=1_500).plan
    assert without is not None and beside is not None
    assert beside.cost <= without.cost * 1.03
    assert {route.vehicle for route in beside.routes} == {"cheap"}


@pytest.mark.parametrize(
    ("earliest", "latest", "leg"), [(1080, 1461.6, 381.6), (3600, 4802.4, 1202.4)]
)
def test_a_leg_that_fills_the_whole_shift_is_driven(
    earliest: float, latest: float, leg: float
) -> None:
    ways = np.array([[0, 9, leg], [9, 0, 9], [leg, 0, 0]])
    van = Vehicle("van", "a", "b", earliest=earliest, latest=latest)
    problem = Problem((Depot("a"), Depot("b")), (Stop("s"),), (van,), ways, ways)
    assert solve(problem, patience=200).plan is not None


def jobs(day: int, fixed: float, distance_cost: float) -> Problem:
    """30 jobs of 4 h, minutes apart, and 40 vans on an 8 h shift: a van each is always a plan."""
    rng = Random(0)
    times = np.array([[60.0 * rng.randint(1, 3) * (i != j) for j in range(31)] for i in range(31)])
    opens = 86_400.0 * day + 28_800
    van = Vehicle(
        "van",
        "d",
        "d",
        count=40,
        earliest=opens,
        latest=opens + 28_800,
        fixed_cost=fixed,
        distance_cost=distance_cost,
    )
    stops = tuple(Stop(f"s{k}", service=14_400) for k in range(30))
    return Problem((Depot("d"),), stops, (van,), distances=times * 10, times=times)


@pytest.mark.parametrize("prices", [(150, 0.0005), (1000 / 7, 1 / 3000)])
@pytest.mark.parametrize("day", [0, 9])
def test_two_jobs_that_just_miss_one_shift_get_a_van_each(
    day: int, prices: tuple[float, float]
) -> None:
    plan = solve(jobs(day, *prices), patience=1000).plan
    assert plan is not None and len(plan.routes) == 30


def nearly_two_in_a_shift() -> Problem:
    """Two jobs of 14,395 s and three legs of 5 s pass the shift by 5 s: too little to count at
    first, so only the search with firm limits finds a plan."""
    times = 5.0 * (1 - np.eye(31))
    van = Vehicle("van", "d", "d", count=40, latest=28_800, fixed_cost=150, distance_cost=0.0005)
    stops = tuple(Stop(f"s{k}", service=14_395) for k in range(30))
    return Problem((Depot("d"),), stops, (van,), distances=times * 10, times=times)


def test_a_plan_is_found_when_a_van_costs_far_more_than_a_moment_late() -> None:
    problem = nearly_two_in_a_shift()
    assert not whole(problem).firm and whole(problem, firm=True).firm
    outcome = solve(problem, patience=500)
    assert outcome.plan is not None and len(outcome.plan.routes) == 30
    assert outcome.steps > 500 and outcome.stopped == "patience"


def test_a_search_with_no_plan_yet_leaves_half_the_time_to_the_next() -> None:
    until = _Until(patience=10**9, time_limit=0.0, cancelled=lambda: False)
    assert until._half == until._ends
    until = _Until(patience=10**9, time_limit=1000.0, cancelled=lambda: False)
    assert until._ends - until._half == pytest.approx(500)
    until._half = 0.0
    until.start(last=False)
    assert until(float(UNLIMITED)) and until.reason == "time_limit"
    until.start(last=False)
    assert not until(5.0)
    until.start(last=True)
    assert not until(float(UNLIMITED))


def test_a_first_search_that_the_clock_ended_is_not_forgotten(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The second search ends by patience, but how it went hangs on the clock too."""
    begin = _Until.start

    def start(until: _Until, *, last: bool) -> None:
        begin(until, last=last)
        until._half = 0.0

    monkeypatch.setattr(_Until, "start", start)
    outcome = solve(nearly_two_in_a_shift(), patience=300)
    assert outcome.stopped == "time_limit" and outcome.plan is not None


def test_with_a_plan_the_searches_that_follow_may_use_all_the_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Half of it is kept only for a search that has yet to find one."""
    begin, waits = _Until.start, list[bool]()

    def start(until: _Until, *, last: bool) -> None:
        waits.append(not last)
        begin(until, last=last)

    monkeypatch.setattr(_Until, "start", start)
    # Few stops can always be counted finely enough, so this counts 30 as few.
    monkeypatch.setattr(solver, "FEW", 30)
    monkeypatch.setattr(solver, "AGAIN", 2)
    assert solve(nearly_two_in_a_shift(), patience=300).plan is not None
    # The rule begins one of its own; the first search finds none, and all after it may run on.
    assert waits == [False, True, False, False, False]


@pytest.mark.parametrize("day", [0, 5, 59])
def test_a_shift_that_starts_on_a_tenth_of_an_hour_can_be_filled(day: int) -> None:
    """8.2 h is 29519.999999999996 s, whose noise weighs more once the clock starts there."""
    for tenths in range(1, 160):
        opens = day * 86_400 + tenths / 10 * 3600
        van = Vehicle("van", "d", "d", earliest=opens, latest=opens + 28_800)
        stops = tuple(Stop(f"s{k}", service=8800) for k in range(3))
        ways = 600.0 * (1 - np.eye(4))
        problem = Problem((Depot("d"),), stops, (van,), distances=ways, times=ways)
        assert whole(problem).clock == 200
    assert solve(problem, patience=20).plan is not None


def test_a_van_with_no_shift_leaves_in_time_for_the_first_appointment() -> None:
    """The leg is rounded up and the appointment down, so it needs more than the leg before it."""
    ways = 3600.0 * (1 - np.eye(3))
    stops = (
        Stop("a", earliest=36_000, latest=36_000),
        Stop("b", earliest=39_600, latest=50_000, service=1000 / 3),
    )
    vans = (Vehicle("van", "d", "d", count=2),)
    problem = Problem((Depot("d"),), stops, vans, distances=ways, times=ways)
    assert solve(problem, patience=200).plan is not None


@pytest.mark.parametrize(
    "other",
    [
        {"earliest": 60 * 86_400.0},
        {"earliest": 0.0, "latest": 28_800.0},
        {"earliest": 30 * 86_400.0, "max_time": 1e9},
        {"earliest": 30 * 86_400.0, "latest": 1e10},
    ],
)
@pytest.mark.parametrize("leg", [181.0, 601.0, 3600.0])
def test_a_van_with_no_shift_is_in_time_whatever_the_others_shifts(
    other: dict[str, float], leg: float
) -> None:
    ways, day = leg * (1 - np.eye(3)), 30 * 86_400.0
    stops = tuple(
        Stop(f"s{k}", earliest=day + 3600 * k, latest=day + 3600 * k, service=1000 / 3)
        for k in (10, 11)
    )
    vans = (Vehicle("free", "d", "d", count=2), Vehicle("other", "d", "d", **other))  # type: ignore[arg-type]
    problem = Problem((Depot("d"),), stops, vans, distances=ways, times=ways)
    assert solve(problem, patience=200).plan is not None


@pytest.mark.parametrize("day", [0.0, 30 * 86_400.0, 20_813 * 86_400.0])
@pytest.mark.parametrize("limits", [{"max_time": 3e6}, {"max_time": 1e9}, {"latest": 1e10}])
def test_a_large_number_for_no_limit_does_not_coarsen_the_clock(
    limits: dict[str, float], day: float
) -> None:
    """Also with a date in seconds since 1970, which is larger than most of them."""
    stops = tuple(
        Stop(f"s{k}", earliest=day + 1000 * k, latest=day + 1000 * k, service=100 / 3)
        for k in range(1, 9)
    )
    van = Vehicle("van", "d", "d", **limits)  # type: ignore[arg-type]
    ways = 601.0 * (1 - np.eye(9))
    problem = Problem((Depot("d"),), stops, (van,), distances=ways, times=ways)
    assert whole(problem).clock < 1
    assert solve(problem, patience=200).plan is not None


@pytest.mark.parametrize("day", [0.0, 30 * 86_400.0, 20_813 * 86_400.0])
@pytest.mark.parametrize("limits", [{}, {"max_time": 36_000.0}, {"latest": 64_800.0}])
def test_a_stop_that_is_always_open_does_not_count_the_clock_from_1970(
    limits: dict[str, float], day: float
) -> None:
    rng = Random(0)
    stops = [Stop("free", 1, 5000, 5000, 300)]
    for k in range(19):
        opens = day + 28_800 + 900 * rng.randrange(28)
        x, y = rng.uniform(0, 2e4), rng.uniform(0, 2e4)
        stops.append(Stop(f"s{k}", 1, x, y, 300, opens, opens + 3600))
    van = Vehicle(
        "van",
        "d",
        "d",
        count=20,
        capacity=10,
        latest=day + limits["latest"] if "latest" in limits else None,
        max_time=limits.get("max_time"),
        fixed_cost=150,
        distance_cost=0.001,
        speed=15,
    )
    problem = Problem((Depot("d", 1e4, 1e4),), tuple(stops), (van,))
    assert whole(problem).clock < 10
    plan = solve(problem, patience=300).plan
    assert plan is not None and len(plan.routes) == 2


@pytest.mark.parametrize(("free", "max_time"), [(1, None), (250, 36_000.0)])
def test_many_stops_and_a_full_date_do_not_coarsen_the_clock(
    free: int, max_time: float | None
) -> None:
    rng, day = Random(0), 20_813 * 86_400.0
    stops = []
    for k in range(500):
        opens = 0.0 if k < free else day + 28_800 + 900 * rng.randrange(28)
        closes = None if k < free else opens + 3600
        x, y = rng.uniform(0, 2e4), rng.uniform(0, 2e4)
        stops.append(Stop(f"s{k}", 1, x, y, 300, opens, closes))
    van = Vehicle("van", "d", "d", count=50, max_time=max_time, speed=15)
    assert whole(Problem((Depot("d", 1e4, 1e4),), tuple(stops), (van,))).clock < 10


def test_a_third_of_a_second_stays_one_when_the_clock_starts_later() -> None:
    assert _since(100 + 1 / 3, 100) == pytest.approx(1 / 3, abs=1e-12)
    assert _since(8.2 * 3600, 29_460) == 60


def test_a_shift_too_short_to_count_from_its_start_stays_as_given() -> None:
    van = Vehicle("van", "d", "d", earliest=1e6, latest=1e6 + 1e-7)
    problem = Problem((Depot("d"),), (Stop("a", 1),), (van,), times=np.zeros((2, 2)))
    assert whole(problem).begins == 0


def test_the_latest_start_there_is_can_be_the_first_moment() -> None:
    """The noise of 1e12 is a whole second."""
    van = Vehicle("van", "d", "d", earliest=LARGEST)
    problem = Problem((Depot("d"),), (Stop("a", 1, x=5),), (van,))
    plan = solve(problem, patience=20).plan
    assert plan is not None and plan.routes[0].leaves >= LARGEST


def test_a_load_alone_needs_no_second_search() -> None:
    assert whole(small(capacity=1)).firm


def test_a_large_load_beside_a_shift_needs_no_second_search() -> None:
    """A load of many units is counted by the unit, which makes the limits firm already."""
    stops = tuple(Stop(f"s{k}", 6001 + k, x=1000 / 3 * k, service=60) for k in range(3))
    van = Vehicle("van", "d", "d", count=2, capacity=10_001, latest=28_800, speed=7)
    problem = Problem((Depot("d"),), stops, (van,))
    once, again = whole(problem), whole(problem, firm=True)
    assert once.firm and (once.penalty, once.vehicles) == (again.penalty, again.vehicles)


@pytest.mark.parametrize("earliest", [0.0, 28_800.0])
def test_the_plan_does_not_depend_on_the_day(earliest: float) -> None:
    """The same windows on day 0 and on day 27, with vans that may leave from any time or from
    the start of the shift."""
    costs = []
    for day in (0, 27 * 86_400):
        rng = Random(0)
        stops = []
        for k in range(20):
            opens = day + 28_800 + rng.randrange(0, 21_600, 900)
            x, y = rng.uniform(0, 2e4), rng.uniform(0, 2e4)
            stops.append(Stop(f"s{k}", 1, x, y, 300, float(opens), opens + 3600.0))
        van = Vehicle(
            "van",
            "d",
            "d",
            count=20,
            earliest=earliest and day + earliest,
            latest=day + 57_600.0,
            fixed_cost=150,
            distance_cost=0.0005,
            time_cost=0.005,
            speed=10,
        )
        problem = Problem((Depot("d", 1e4, 1e4),), tuple(stops), (van,))
        assert whole(problem).clock < 4
        plan = solve(problem, patience=500).plan
        assert plan is not None
        costs.append(plan.cost)
    assert costs[1] == pytest.approx(costs[0], rel=1e-9)


def test_the_cheaper_of_two_very_dear_vehicles_is_used() -> None:
    kinds = (
        Vehicle("dear", "depot", "depot", fixed_cost=1e9),
        Vehicle("cheap", "depot", "depot", fixed_cost=1e8, distance_cost=1.1),
    )
    outcome = solve(Problem((Depot("depot"),), (Stop("a", x=7.77, y=33.3),), kinds), patience=300)
    assert outcome.plan is not None and outcome.plan.routes[0].vehicle == "cheap"


def test_a_limit_far_below_the_longest_leg_is_kept() -> None:
    ways = np.array([[0, 1.00000005, 1e6], [1.00000005, 0, 1e6], [1e6, 1e6, 0]])
    kinds = (
        Vehicle("short", "depot", "depot", max_distance=2, distance_cost=0.1),
        Vehicle("long", "depot", "depot"),
    )
    outcome = solve(Problem((Depot("depot"),), (Stop("a"), Stop("b")), kinds, ways), patience=300)
    assert outcome.plan is not None
    assert [route.vehicle for route in outcome.plan.routes] == ["long"]


def test_a_vehicle_with_too_short_a_shift_leaves_its_stops_to_another() -> None:
    stops = (Stop("a", latest=1000000.2123457), Stop("b", x=1000, service=5))
    kinds = (
        Vehicle("v", "d", "d", earliest=1000000.6123457, latest=1000000.8, speed=1),
        Vehicle("w", "e", "e", speed=1, latest=1000500),
    )
    outcome = solve(Problem((Depot("d"), Depot("e", x=1000)), stops, kinds), patience=300)
    assert outcome.plan is not None
    assert [route.vehicle for route in outcome.plan.routes] == ["w"]


def test_no_vehicle_with_a_shift_to_plan_with_is_no_plan() -> None:
    stop = Stop("a", earliest=9e5 + 1 / 3)
    van = Vehicle(
        "van", "depot", "depot", earliest=5e5 + 0.1234567, latest=5e5 + 0.2234567, speed=1
    )
    assert solve(Problem((Depot("depot"),), (stop,), (van,))) == Outcome(None, "patience", 0)


def test_no_plan_when_a_stop_is_too_heavy() -> None:
    outcome = solve(small(capacity=3), patience=3_000)
    assert outcome.plan is None and outcome.stopped == "patience"


def test_the_same_seed_gives_the_same_plan() -> None:
    problem = small(capacity=5)
    assert solve(problem, seed=7, patience=300) == solve(problem, seed=7, patience=300)


def test_a_search_ends_when_it_is_cancelled_or_out_of_time() -> None:
    asked: list[bool] = []

    def cancelled() -> bool:
        asked.append(True)
        return len(asked) > 5

    outcome = solve(small(), cancelled=cancelled)
    assert outcome.stopped == "cancelled" and outcome.steps == 4
    assert solve(small(), cancelled=lambda: True) == Outcome(None, "cancelled", 0)
    assert solve(small(), time_limit=0).stopped == "time_limit"


def test_the_version_is_the_installed_one() -> None:
    assert solver_version().startswith("0.14.")


ONCE = [(0, 0.0, [0, 1, 2])]


@pytest.mark.parametrize(
    ("limits", "routes", "says"),
    [
        ({}, [(0, 0.0, [0, 1])], "left out"),
        ({}, [(0, 0.0, [0, 1]), (0, 0.0, [1, 2])], "left out or visited twice"),
        ({"capacity": 8}, ONCE, "the load of van is 9"),
        ({"max_distance": 3999}, ONCE, "the distance of van is 4000"),
        ({"max_time": 3999, "speed": 1}, ONCE, "the time of van is 4000"),
        ({"latest": 3999, "speed": 1}, ONCE, "the return of van is 4000"),
        ({"earliest": 10}, ONCE, "the shift of van is 10"),
    ],
)
def test_a_plan_that_breaks_a_limit_is_refused(
    limits: dict[str, float], routes: list[tuple[int, float, list[int]]], says: str
) -> None:
    with pytest.raises(PlanBroken, match=says):
        plan_of(small(**limits), routes)


def test_a_plan_with_too_many_vehicles_or_a_late_start_is_refused() -> None:
    with pytest.raises(PlanBroken, match="4 vehicles of van"):
        plan_of(small(), [(0, 0.0, [0]), (0, 0.0, [1]), (0, 0.0, [2]), (0, 0.0, [])])
    late = Problem(
        (Depot("depot"),),
        (Stop("a", x=100, latest=99),),
        (Vehicle("van", "depot", "depot", speed=1),),
    )
    with pytest.raises(PlanBroken, match="the start at a is 100"):
        plan_of(late, [(0, 0.0, [0])])


SIZES = st.one_of(st.just(0.0), st.floats(SMALLEST, LARGEST), st.sampled_from([0.1, 1.0, 60.0]))
LIMITS = st.none() | SIZES


@st.composite
def problems(draw: st.DrawFn) -> Problem:
    """Any problem that ``Problem`` takes: each number of any size it allows."""
    stops = []
    for k in range(draw(st.integers(1, 4))):
        opens = draw(SIZES)
        width = draw(LIMITS)
        stops.append(
            Stop(
                f"s{k}",
                demand=draw(SIZES),
                x=draw(SIZES),
                y=draw(SIZES),
                service=draw(SIZES),
                earliest=opens,
                latest=None if width is None else min(opens + width, LARGEST),
            )
        )
    kinds = []
    for k in range(draw(st.integers(1, 2))):
        opens = draw(SIZES)
        closes = draw(st.none() | st.floats(SMALLEST, LARGEST))
        kinds.append(
            Vehicle(
                f"v{k}",
                "depot",
                "depot",
                count=draw(st.integers(1, 3)),
                capacity=draw(LIMITS),
                earliest=opens,
                latest=closes if closes is None or closes > opens else None,
                max_distance=draw(LIMITS),
                max_time=draw(LIMITS),
                fixed_cost=draw(SIZES),
                distance_cost=draw(st.floats(SMALLEST, LARGEST)),
                time_cost=draw(SIZES),
                speed=draw(st.floats(SMALLEST, LARGEST)),
            )
        )
    return Problem((Depot("depot"),), tuple(stops), tuple(kinds))


@settings(deadline=None)
@given(problem=problems())
def test_a_plan_never_breaks_a_limit_whatever_the_sizes(problem: Problem) -> None:
    """``solve`` drives each route again and raises ``PlanBroken`` when a limit is broken."""
    outcome = solve(problem, patience=40)
    if outcome.plan is not None:
        assert math.isfinite(outcome.plan.cost)
