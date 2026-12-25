"""M24 research trial (#778): the inventory calculators' worked examples, from the published
formulas alone, without stockpyl, beside what stockpyl 1.0.2 returns.

Install and run (stockpyl without the documentation and plotting packages it declares):

    uv pip install --no-deps stockpyl==1.0.2 && uv pip install numpy scipy networkx jsonpickle
    python -I inventory_formulas.py > output-inventory_formulas.txt

The formulas and the examples' inputs are those of Snyder and Shen, "Fundamentals of Supply
Chain Theory", 2nd edition (2019), as stockpyl's documentation cites them, and of the MIT
lecture named in the note for the service level.
"""

import itertools
import math
import warnings

from scipy.optimize import brentq
from scipy.stats import norm

warnings.simplefilter("ignore", SyntaxWarning)

from stockpyl.eoq import economic_order_quantity  # noqa: E402
from stockpyl.gsm_tree import optimize_committed_service_times, preprocess_tree  # noqa: E402
from stockpyl.instances import load_instance  # noqa: E402
from stockpyl.newsvendor import newsvendor_normal  # noqa: E402
from stockpyl.rq import r_q_eil_approximation  # noqa: E402
from stockpyl.wagner_whitin import wagner_whitin  # noqa: E402


def order_quantity() -> None:
    k, h, rate = 8, 0.225, 1300
    print("EOQ, example 3.1:", math.sqrt(2 * k * rate / h), math.sqrt(2 * k * rate * h))
    print("  stockpyl:", *economic_order_quantity(k, h, rate))


def newsvendor() -> None:
    h, p, mean, sd = 0.18, 0.70, 50, 8
    z = norm.ppf(p / (p + h))
    print("newsvendor, example 4.3:", mean + z * sd, (h + p) * norm.pdf(z) * sd)
    print("  stockpyl:", *map(float, newsvendor_normal(h, p, mean, sd)))


def reorder_point() -> None:
    """The two equations of the expected-inventory-level approximation solved as one in Q."""
    h, p, k, rate, tau, lead = 0.225, 7.5, 8, 1300, 150, 1 / 12
    mean, sd = rate * lead, tau * math.sqrt(lead)

    def short(r: float) -> float:
        z = (r - mean) / sd
        return float(sd * (norm.pdf(z) - z * norm.sf(z)))

    def r_of(q: float) -> float:
        return float(norm.ppf(1 - q * h / (p * rate), mean, sd))

    q = brentq(lambda q: math.sqrt(2 * rate * (k + p * short(r_of(q))) / h) - q, 300, 400)
    r = r_of(q)
    cost = h * (r - mean + q / 2) + k * rate / q + p * rate * short(r) / q
    print("(r, Q), example 5.2:", r, q, cost)
    print("  stockpyl:", *map(float, r_q_eil_approximation(h, p, k, rate, tau, lead)))


def lot_sizing() -> None:
    """Every choice of order periods, enumerated."""
    demand, fixed, holding = [90, 120, 80, 70], 500, 2
    plans = []
    for later in itertools.product([False, True], repeat=len(demand) - 1):
        starts = [0, *(i + 1 for i, order in enumerate(later) if order)]
        held = sum((t - max(s for s in starts if s <= t)) * d for t, d in enumerate(demand))
        plans.append((fixed * len(starts) + holding * held, starts))
    print("lot sizing, example 3.9:", *min(plans))
    print("  stockpyl:", [float(q) for q in wagner_whitin(4, holding, fixed, demand)[0]])


def service_level() -> None:
    z, sd = norm.ppf(0.95), 80 * math.sqrt(2)
    print("safety stock, MIT 15.760B (N(400, 80), 2 weeks, 95%):", z * sd, 800 + z * sd)


def guaranteed_service() -> None:
    """Every whole committed service time of stages 1 -> 3 -> {2, 4}, enumerated."""
    time = {1: 2, 3: 1, 2: 1, 4: 1}
    holding = {1: 1, 3: 2, 2: 3, 4: 3}
    spread = {1: math.sqrt(2), 3: math.sqrt(2), 2: 1.0, 4: 1.0}
    plans = []
    for s1, s3, s4 in itertools.product(range(4), range(5), range(2)):
        covered = {1: 1 + time[1] - s1, 3: s1 + time[3] - s3, 2: s3 + time[2], 4: s3 + time[4] - s4}
        if min(covered.values()) >= 0:
            cost = sum(holding[i] * spread[i] * math.sqrt(n) for i, n in covered.items())
            plans.append((cost, {1: s1, 3: s3, 2: 0, 4: s4}))
    print("guaranteed service, example 6.5:", *min(plans, key=lambda plan: plan[0]))
    tree = preprocess_tree(load_instance("example_6_5"))
    print("  stockpyl:", optimize_committed_service_times(tree))


if __name__ == "__main__":
    order_quantity()
    newsvendor()
    reorder_point()
    lot_sizing()
    service_level()
    guaranteed_service()
