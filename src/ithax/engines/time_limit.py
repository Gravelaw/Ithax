"""How much of a run's time an optimization adapter may spend (spec 2 "Mathematical
optimization in the model file", Time; #814).

A solver called through a library cannot be interrupted, so a solve that outlasts the run's
time limit is killed with its worker (E192), and the plans it had found are lost. The run
target therefore writes what is left of the run's limit beside the engine input
(``write_time_limit``), and an adapter ends its solves inside it: a search for a better plan
after ``SHARE`` of it, and everything that follows, such as a solve to check the plan, after
``LAST``. The rest is for writing and reading the results.
"""

from __future__ import annotations

from pathlib import Path

from ithax.engines.adapter import RunIssue
from ithax.files import atomic_write
from ithax.model.issues import Issue
from ithax.strict_json import encode_json, read_json_object_file, real_in

__all__ = [
    "LAST",
    "LIMIT_FILE",
    "SHARE",
    "NoPlanInTime",
    "comes_first",
    "read_time_limit",
    "write_time_limit",
]

#: Where the run's time limit is written, relative to ``workdir``.
LIMIT_FILE = Path("time-limit.json")
#: The part of the run's time limit after which a solver stops looking for a better plan.
SHARE = 0.8
#: The part of it after which no solve goes on.
LAST = 0.9


class NoPlanInTime(RunIssue):
    """The solver reached a time limit before it found a plan: the run fails with E192."""

    def __init__(self, own_limit: bool) -> None:
        self.own_limit = own_limit
        where = "'time_limit' in the model's 'solver' settings" if own_limit else ""
        super().__init__(
            Issue(
                code="E192",
                component=None,
                path="/solver/time_limit" if own_limit else "",
                message="The solver reached its time limit before it found a plan that holds.",
                hint=f"Raise {where or 'the time limit in Settings'}, or make the model smaller.",
            )
        )

    def __reduce__(self) -> tuple[type[NoPlanInTime], tuple[bool]]:
        return NoPlanInTime, (self.own_limit,)


def comes_first(own: float | None, limit_s: float | None, share: float, spent_s: float) -> bool:
    """Whether the model's own time limit ``own`` ended a solve, ``spent_s`` after the first one
    started, and not ``share`` of the run's."""
    return own is not None and (limit_s is None or max(own, spent_s) <= limit_s * share)


def write_time_limit(workdir: Path, seconds: float) -> None:
    """Leaves what is left of the run's time limit, in seconds, for the adapter."""
    atomic_write(workdir / LIMIT_FILE, encode_json({"time_limit_s": seconds}))


def read_time_limit(workdir: Path) -> float | None:
    """What was left of the run's time limit, in seconds; ``None`` when nobody wrote one."""
    if not (workdir / LIMIT_FILE).exists():
        return None
    limit = read_json_object_file(workdir / LIMIT_FILE).get("time_limit_s")
    return real_in(limit, 0.0, float("inf"), above_minimum=True)
