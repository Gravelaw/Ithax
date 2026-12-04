"""Known-answer check for piecewise-constant NSPP: inversion and thinning."""

import bisect
import math
import random
import statistics

# JaamSim manual 3.3.1 example, hours: 0 before 8, 75/h 8-12 (every 0.8 min), 48/h 12-17 (every 1.25 min), 0 after.
BREAKS = [0.0, 8.0, 12.0, 17.0, 24.0]
RATES = [0.0, 75.0, 48.0, 0.0]  # per hour


def cum(t):  # Lambda(t), expected count in [0, t)
    s = 0.0
    for a, b, r in zip(BREAKS, BREAKS[1:], RATES):
        s += r * max(0.0, min(t, b) - a)
    return s


def inv(y):  # Lambda^-1(y) on a piece with positive rate
    s = 0.0
    for a, b, r in zip(BREAKS, BREAKS[1:], RATES):
        if r > 0 and y <= s + r * (b - a):
            return a + (y - s) / r
        s += r * (b - a)
    return math.inf


def inversion(rng):
    out, y, total = [], 0.0, cum(BREAKS[-1])
    while True:
        y += rng.expovariate(1.0)
        if y > total:
            return out
        out.append(inv(y))


def thinning(rng):  # Lewis and Shedler 1979, with lambda* = max rate
    lam, t, out = max(RATES), 0.0, []
    while True:
        t += rng.expovariate(lam)
        if t >= BREAKS[-1]:
            return out
        r = RATES[bisect.bisect_right(BREAKS, t) - 1]
        if rng.random() < r / lam:
            out.append(t)


print(
    "expected count, integral of rate:",
    cum(24.0),
    " in [8,12):",
    cum(12.0) - cum(8.0),
    " in [12,17):",
    cum(17.0) - cum(12.0),
)
for name, f in (("inversion", inversion), ("thinning", thinning)):
    rng = random.Random(20261203)
    days = [f(rng) for _ in range(10000)]
    n = [len(d) for d in days]
    m, sd = statistics.fmean(n), statistics.stdev(n)
    am = statistics.fmean(sum(1 for x in d if x < 12.0) for d in days)
    print(
        f"{name}: 10000 days, mean count {m:.2f} +/- {1.96 * sd / 100:.2f} (95%), variance {sd * sd:.1f}, mean in [8,12) {am:.2f}, any before 8 h: {any(x < 8 for d in days for x in d)}"
    )
