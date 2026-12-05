"""ZDT1 through the Pareto search's NSGA-II driver (spec 2 "Benchmark definitions"; spec 5
"Benchmark definitions"; #401).

ZDT1 (Zitzler, Deb and Thiele 2000, problem T1): 30 variables in [0, 1],
f1 = x1, g = 1 + 9 (x2 + ... + x30) / 29, f2 = g (1 - sqrt(f1 / g)); its Pareto front is
f2 = 1 - sqrt(f1), f1 in [0, 1]. ``pareto.NsgaII`` runs with population 100 for 20,000
evaluations, the analytic objective in place of a simulation, and the inverted generational
distance (IGD: the mean, over 100 evenly spaced points of the true front, of the distance
to the nearest point found; Coello Coello and Reyes Sierra 2004) must be below 0.01. The
spec 5 trial reached 0.00555 and 0.00564.
"""

import math

import pytest

from benchmarks.test_benchmarks import is_due
from ithax.runs import pareto

MILESTONE = "M20"
EVALUATIONS = 20_000
POPULATION = 100
LIMIT = 0.01


def zdt1(x: tuple[float, ...]) -> list[float]:
    g = 1 + 9 * math.fsum(x[1:]) / (len(x) - 1)
    return [x[0], g * (1 - math.sqrt(x[0] / g))]


def igd(found: list[list[float]], samples: int = 100) -> float:
    reference = [(t / (samples - 1), 1 - math.sqrt(t / (samples - 1))) for t in range(samples)]
    return math.fsum(min(math.dist(r, f) for f in found) for r in reference) / samples


def test_igd_counts_the_distance_to_the_true_front() -> None:
    exact = [[t / 99, 1 - math.sqrt(t / 99)] for t in range(100)]
    assert igd(exact) == 0
    # The ends (0, 1) and (1, 0); one point found at (0, 1): distances 0 and sqrt(2).
    assert igd([[0.0, 1.0]], samples=2) == math.sqrt(2) / 2


@pytest.mark.benchmark
def test_zdt1_igd_is_below_one_hundredth(build_progress: tuple[str, frozenset[str]]) -> None:
    last, active = build_progress
    if not is_due(MILESTONE, last, active):
        pytest.skip(f"ZDT1 is an {MILESTONE} benchmark")
    space = pareto.Space(lows=(0.0,) * 30, highs=(1.0,) * 30, integer=(False,) * 30)
    driver = pareto.NsgaII(space, objectives=2, constraints=0, population=POPULATION, seed=1)
    evaluated = 0
    while evaluated < EVALUATIONS:
        batch = driver.ask()
        driver.tell([zdt1(x) for x in batch], [[] for _ in batch])
        evaluated += len(batch)
    assert evaluated == EVALUATIONS
    assert igd(driver.front()) < LIMIT
