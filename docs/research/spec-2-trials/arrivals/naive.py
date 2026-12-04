"""Naive switching (exponential with the rate at the draw time) against the integral of the rate."""

import bisect
import random
import statistics

BREAKS = [0.0, 8.0, 12.0, 17.0, 24.0]
RATES = [0.5, 75.0, 48.0, 0.5]  # per hour; 0.5/h outside 8-17 h
expected = sum(r * (b - a) for a, b, r in zip(BREAKS, BREAKS[1:], RATES))


def naive(rng):
    t, n = 0.0, 0
    while True:
        t += rng.expovariate(RATES[bisect.bisect_right(BREAKS, t) - 1])
        if t >= 24.0:
            return n
        n += 1


rng = random.Random(20261203)
n = [naive(rng) for _ in range(10000)]
print(
    f"expected {expected}; naive switching mean {statistics.fmean(n):.2f} +/- {1.96 * statistics.stdev(n) / 100:.2f} (95%)"
)
