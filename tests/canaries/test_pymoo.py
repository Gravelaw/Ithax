"""The canary for pymoo, pinned at 0.6.2 (#572; ``docs/decisions/2026-12-05-pymoo-dependency.md``).

It calls pymoo alone: NSGA-II with its default operators and a seed, on a published problem
(ZDT1). ``ithax.runs.pareto`` keeps those defaults, so a failure here after an upgrade means
every seeded search for a trade-off has moved, and the spec's defaults need another look.
"""

import pytest

from canaries.fresh import run_fresh


def test_a_seeded_nsga_ii_run_gives_the_same_front() -> None:
    """The front of 12 points over 6 generations with seed 1, as 0.6.2 gave it with numpy's
    generator; the import raises no warning."""
    code = (
        "from pymoo.algorithms.moo.nsga2 import NSGA2; from pymoo.optimize import minimize; "
        "from pymoo.problems import get_problem; "
        "r = minimize(get_problem('zdt1', n_var=4), NSGA2(pop_size=12), ('n_gen', 6), seed=1); "
        "print(*(v for point in sorted(r.F.tolist()) for v in point))"
    )
    done = run_fresh(code)
    assert done.returncode == 0, done.stderr
    front = [float(value) for value in done.stdout.split()]
    assert len(front) == 8
    assert front[:4] == pytest.approx(
        [0.0006887600727235321, 3.27560938209309, 0.0040511560097835075, 1.960471755978774],
        rel=1e-9,
    )
    assert sum(front) == pytest.approx(8.331975644909573, rel=1e-9)
