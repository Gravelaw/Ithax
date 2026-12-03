"""Checks for the D1 ranking-and-selection note (docs/research/spec-2-ranking-and-selection.md)."""

import math

import numpy as np
from scipy import integrate, optimize, stats


def rinott_pcs(h: float, k: int, n0: int) -> float:
    nu = n0 - 1
    f = stats.chi2(nu).pdf

    def inner(y: float) -> float:
        def g(x):
            return stats.norm.cdf(h / math.sqrt(nu * (1 / x + 1 / y))) * f(x)

        return integrate.quad(g, 0, np.inf, limit=200)[0]

    def outer(y):
        return inner(y) ** (k - 1) * f(y)

    return integrate.quad(outer, 0, np.inf, limit=200)[0]


def rinott_h(k: int, n0: int, pstar: float) -> float:
    return optimize.brentq(lambda h: rinott_pcs(h, k, n0) - pstar, 0.5, 10, xtol=1e-6)


def bechhofer_h(k: int, pstar: float) -> float:
    def pcs(h):
        return integrate.quad(
            lambda v: stats.norm.cdf(math.sqrt(2) * h - v) ** (k - 1) * stats.norm.pdf(v),
            -np.inf,
            np.inf,
        )[0]

    return optimize.brentq(lambda h: pcs(h) - pstar, 0.0, 10, xtol=1e-8)


print("Rinott h(k=4, n0=20, P*=0.90) =", round(rinott_h(4, 20, 0.90), 4), "(published 2.720)")
print(
    "Rinott h(k=10, n0=20, P*=0.95) =",
    round(rinott_h(10, 20, 0.95), 4),
    "(no published value read)",
)
h = 2.720
s = [29157.3, 24289.9, 25319.5, 20810.8]
print(
    "Rinott airline N_i =",
    [max(20, math.ceil((h * si / 3000) ** 2)) for si in s],
    "(published 699 485 527 356)",
)
for d, p, pub in [(0.2, 0.99, 361), (0.6, 0.95, 24)]:
    hb = bechhofer_h(4, p)
    print(
        f"Bechhofer k=4 P*={p} delta/sigma={d}: h={hb:.4f} n={math.ceil(2 * (hb / d) ** 2)} (published {pub})"
    )
k, n0, a = 5, 10, 0.05
eta = 0.5 * ((2 * a / (k - 1)) ** (-2 / (n0 - 1)) - 1)
print(f"KN k=5 n0=10 1-alpha=0.95: eta={eta:.4f} h^2={2 * eta * (n0 - 1):.4f}")


def toa(c: list[float], total: int) -> tuple[list[int], float]:
    """Greedy on a separable concave log P{CS}; exact for this objective."""
    n = [0] * len(c)

    def val(i, m):
        return math.log(stats.norm.cdf(c[i] * math.sqrt(m))) if m > 0 else math.log(0.5)

    for _ in range(total):
        gains = [val(i, n[i] + 1) - val(i, n[i]) for i in range(len(c))]
        n[int(np.argmax(gains))] += 1
    return n, math.exp(sum(val(i, n[i]) for i in range(len(c))))


n, p = toa([0.4 / 1.5, 0.4 / 3.0], 100)
print("OCBA paper exp. 1 TOA:", n, f"P(CS)={p:.4f}", "(published N2=38 N3=62, 81.1%)")
n, p = toa([1 / 9, 2 / 9, 3 / 9, 4 / 9], 600)
print("OCBA paper exp. 2 TOA:", n, f"P(CS)={p:.4f}", "(published 348 134 72 46, 97.2%)")
w = np.array([1 / 1, 1 / 4, 1 / 9, 1 / 16])
print("OCBA rule (2) exp. 2 with true means/variances, N1=0:", np.round(600 * w / w.sum(), 1))
