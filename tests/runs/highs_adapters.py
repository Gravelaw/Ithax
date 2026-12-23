"""A test adapter built on the HiGHS engine, importable by a spawned worker as
``dummy_adapters`` is, and apart from it so that only its own test imports the solver."""

from collections.abc import Callable
from pathlib import Path

from ithax.engines.adapter import CancelToken, Progress
from ithax.engines.optimize.adapter import HighsAdapter
from ithax.engines.optimize.solver import solve
from ithax.engines.optimize.translate import read_input


class IterationLimitedAdapter(HighsAdapter):
    """The HiGHS adapter with a simplex iteration limit of 0 and presolve off, so that
    HiGHS really ends with ``iterationLimit`` in the worker (AKS-108)."""

    def run(
        self,
        workdir: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> None:
        solve(read_input(workdir), options={"simplex_iteration_limit": 0, "presolve": "off"})
