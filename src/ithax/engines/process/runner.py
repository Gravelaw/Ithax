"""Every scenario and replication of a run, in this process or in worker processes (spec 1
"Division of labour").

``run_all`` runs each (scenario, replication) pair once, the replications numbered by
their streams from the experiment's ``first_replication`` (0, or ``search.replications``
for a search's confirmation; #79). With ``workers``
1 it runs them one after another in this process; otherwise in the processes it is given
(``ithax.engines.pool``). Each pair
depends only on the engine input and its own streams, and is given to ``keep`` as it
finishes (``ithax.engines.process.writer`` writes it).

``cancel`` is checked between batches of events, in this process or by each worker, which is
told to stop. A cancelled run returns ``False``.

Progress is reported as 0 when the first pair starts, once a worker is ready for it (spec 1
"Engine contract"; #739), then after each pair, with the fraction done and a message naming
the pair just finished: "Scenario 1 of 2, replication 12 of 30".
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager
from functools import lru_cache
from pathlib import Path
from typing import Any

from ithax.engines.adapter import CancelToken, FinishedReplication, Progress
from ithax.engines.pool import Cancelled, ReplicationWorkers, Task
from ithax.engines.process.replication import Outcome, run_replication
from ithax.engines.process.translate import read_input

__all__ = ["Workers", "run_all", "run_task"]

#: The processes for a run of so many pairs.
Workers = Callable[[int], AbstractContextManager[ReplicationWorkers]]


@lru_cache(maxsize=1)
def _input(workdir: Path) -> dict[str, Any]:
    """In a worker process: the engine input, read once for all its pairs. A folder's input does
    not change while a process lives: a search has a folder for each setting."""
    return read_input(workdir)


def run_task(workdir: Path, task: Task, cancelled: Cancelled) -> Outcome | None:
    """Runs one pair in a worker process."""
    return run_replication(_input(workdir), *task, cancelled)


def _message(scenario: int, finished: int, scenarios: int, replications: int) -> str:
    """Progress counts the scenario's finished replications from 1, whatever their stream
    numbers and the order workers finish them in (#79, #421)."""
    return (
        f"Scenario {scenario + 1:,} of {scenarios:,}, replication {finished:,} of {replications:,}"
    )


def run_all(
    workdir: Path,
    engine_input: Mapping[str, Any],
    keep: Callable[[Task, Outcome], None],
    on_progress: Callable[[Progress], None],
    cancel: CancelToken,
    workers: int,
    pool: Workers,
) -> bool:
    """Gives ``keep`` the outcome of every pair as it finishes; ``False`` when ``cancel`` was
    set before the last."""
    if workers < 1:
        raise ValueError(f"workers {workers!r} is below 1")
    scenarios = len(engine_input["scenarios"])
    replications = int(engine_input["experiment"]["replications"])
    # Replications are numbered by their streams, from first_replication (#79).
    first = int(engine_input["experiment"]["first_replication"])
    numbers = range(first, first + replications)
    tasks = [(scenario, rep) for scenario in range(scenarios) for rep in numbers]
    finished = [0] * scenarios

    def record(task: Task, outcome: Outcome) -> None:
        keep(task, outcome)
        finished[task[0]] += 1
        fraction = sum(finished) / len(tasks)
        message = _message(task[0], finished[task[0]], scenarios, replications)
        scenario = engine_input["scenarios"][task[0]]["id"]
        on_progress(Progress(fraction, message, FinishedReplication(scenario, outcome.rows)))

    def begin() -> None:
        on_progress(Progress(0.0, _message(0, 0, scenarios, replications)))

    if cancel.is_set():  # no worker is started for a run cancelled already
        return False
    if workers == 1:
        begin()
        for task in tasks:
            outcome = run_replication(engine_input, *task, cancel.is_set)
            if outcome is None or cancel.is_set():
                return False
            record(task, outcome)
        return True

    with pool(len(tasks)) as processes:
        return processes.run(run_task, workdir, tasks, begin, record, cancel)
