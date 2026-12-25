"""The published answers of docs/research/m36-statistics.md, worked out from their formulas
without statsmodels. Run with `python docs/research/m36-trials/known_answers.py`."""

import itertools
import math

import scipy.optimize
import scipy.stats


def mean(values: list[float]) -> float:
    return math.fsum(values) / len(values)


def square(values: list[float]) -> float:
    middle = mean(values)
    return math.fsum((value - middle) ** 2 for value in values)


OLD = [32, 37, 35, 28, 41, 44, 35, 31, 34, 38, 42]
NEW = [36, 31, 30, 31, 34, 36, 29, 32, 31]
one, other = (square(group) / (len(group) - 1) / len(group) for group in (OLD, NEW))
freedom = (one + other) ** 2 / (one**2 / (len(OLD) - 1) + other**2 / (len(NEW) - 1))
print("7.3.1 t", (mean(OLD) - mean(NEW)) / math.sqrt(one + other), "degrees", freedom)

LEVELS = [[6.9, 5.4, 5.8, 4.6, 4.0], [8.3, 6.8, 7.8, 9.2, 6.5], [8.0, 10.5, 8.1, 6.9, 9.3]]
within = math.fsum(square(group) for group in LEVELS)
between = square([value for group in LEVELS for value in group]) - within
ratio = (between / 2) / (within / 12)
print("7.4.3.3 F", ratio, "p", scipy.stats.f.sf(ratio, 2, 12))

FLOW = [49.6, 47.6, 49.9, 51.3, 47.8, 51.2, 52.6, 52.4, 53.6, 52.1]
moving = mean([abs(after - before) for before, after in itertools.pairwise(FLOW)])
print("6.3.2.2 limits", *(mean(FLOW) + side * 3 * moving / 1.128 for side in (-1, 1)))

SHARES = [24, 30, 16, 20, 8, 14, 32, 18, 28, 20, 10, 12, 34, 24, 44]
SHARES += [16, 20, 10, 26, 22, 40, 36, 48, 30, 18, 24, 14, 26, 18, 12]
share = mean(SHARES) / 100
reach = 3 * math.sqrt(share * (1 - share) / 50)
print("6.3.3.2 limits", share - reach, share, share + reach)

PROFIT = {"A": (30, -8), "B": (20, 7), "C": (5, 15)}
STRONG, SAID = 0.45, (0.6, 0.3)  # how often a study encourages, in a strong and a weak market


def best(strong: float) -> float:
    return max(strong * good + (1 - strong) * bad for good, bad in PROFIT.values())


encouraged = STRONG * SAID[0] + (1 - STRONG) * SAID[1]
study = encouraged * best(STRONG * SAID[0] / encouraged)
study += (1 - encouraged) * best(STRONG * (1 - SAID[0]) / (1 - encouraged))
print("ABC company: no study", best(STRONG), "study", study - 0.5)

rate = 0.03875 / 12
payment = 162000 * rate / (1 - (1 + rate) ** -360)
left = 162000 * (1 + rate) ** 60 - payment * ((1 + rate) ** 60 - 1) / rate
print("H-24(B) payment", payment, "principal in 5 years", 162000 - left)

COST = [10, 20, 30, 30, 20, 10, 5, 5, 5, 5]
GAIN = [0, 0, 5, 10, 30, 40, 40, 40, 40, 25]
flows = [gain - cost for cost, gain in zip(COST, GAIN, strict=True)]
print("A-94", math.fsum(flow / 1.07**year for year, flow in enumerate(flows, 1)))

BUSINESS = [-70000, 12000, 15000, 18000, 21000, 26000]
for years in (5, 4):
    paid = BUSINESS[: years + 1]
    print(
        "rate of return after",
        years,
        scipy.optimize.brentq(
            lambda rate, paid=paid: math.fsum(
                flow / (1 + rate) ** year for year, flow in enumerate(paid)
            ),
            -0.9,
            10,
        ),
    )

FOUR = [*LEVELS, [5.8, 3.8, 6.1, 5.6, 6.2]]
spread = math.sqrt(math.fsum(square(group) for group in FOUR) / 16 / 5)
reach = float(scipy.stats.studentized_range.ppf(0.95, 4, 16)) * spread
apart = mean(FOUR[1]) - mean(FOUR[0])
print("7.4.7.1 groups 2 and 1", apart - reach, apart + reach)

# Newsom: means 6, 9, 6 and variances 4, 1, 0.5, five in each group.
for (a, b), (c, d) in (((9, 1), (6, 4)), ((6, 0.5), (6, 4)), ((9, 1), (6, 0.5))):
    freedom = (b + d) ** 2 / ((b**2 + d**2) / 4)
    error = math.sqrt((b + d) / 5)
    reach = float(scipy.stats.studentized_range.ppf(0.95, 3, freedom)) * error / math.sqrt(2)
    p = scipy.stats.studentized_range.sf((a - c) / error * math.sqrt(2), 3, freedom)
    print("Games-Howell", a - c - reach, a - c + reach, "p", p)

SAVED = [-27000, 4820, 4760, 4700, 4700, 4700, 4760, 4820, 4820, 4820, 4760]
for yearly in (0, 0.03):
    so_far = list(itertools.accumulate(flow / (1 + yearly) ** at for at, flow in enumerate(SAVED)))
    print("Handbook 135 payback at", yearly, next(at for at, net in enumerate(so_far) if net >= 0))
