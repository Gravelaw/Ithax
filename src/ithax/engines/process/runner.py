"""Every scenario and replication of a run, in this process or in worker processes (spec 1
"Division of labour").

``run_all`` runs each (scenario, replication) pair once, the replications numbered by
their streams from the experiment's ``first_replication`` (0, or ``search.replications``
for a search's confirmation; #79). With ``workers``
1 it runs them one after another in this process; otherwise in up to ``workers`` separately started
(``spawn``) processes, through ``concurrent.futures.ProcessPoolExecutor``. Each pair
depends only on the engine input and its own streams, and is given to ``keep`` as it
finishes (``ithax.engines.process.writer`` writes it).

``cancel`` is checked at least every ``POLL_SECONDS``: in this process between batches of
events, and while workers run by the waiting loop, which then sets a stop event the
workers check between batches of events, drops the pairs not started and waits for the
running ones to stop. A cancelled run returns ``False``.

Progress is reported as 0 when the first pair starts, once a worker is ready for it (spec 1
"Engine contract"; #739), then after each pair, with the fraction done and a message naming
the pair just finished: "Scenario 1 of 2, replication 12 of 30".
"""

from __future__ import annotations

import multiprocessing
import traceback
from collections.abc import Callable, Mapping
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from multiprocessing.context import SpawnContext
from multiprocessing.synchronize import Event as ProcessEvent
from pathlib import Path
from typing import Any

from ithax.engines.adapter import CancelToken, Progress
from ithax.engines.process.replication import Outcome, Task, run_replication
from ithax.engines.process.translate import read_input

__all__ = [
    "POLL_SECONDS",
    "init_worker",
    "run_all",
    "run_task",
]

#: The longest wait between two checks of ``cancel`` while workers run.
POLL_SECONDS = 0.1
#: How long a killed worker may take to be reaped.
KILL_WAIT_SECONDS = 5.0

# A worker process's engine input and stop event, set by ``init_worker``.
_worker_input: dict[str, Any] = {}
_worker_stop: list[ProcessEvent] = []


def init_worker(workdir: str, stop: ProcessEvent, ready: ProcessEvent) -> None:
    """Prepares a worker process: reads the engine input once, keeps the stop event and sets
    ``ready``, since its first pair starts next."""
    _worker_input.clear()
    _worker_input.update(read_input(Path(workdir)))
    _worker_stop[:] = [stop]
    ready.set()


def run_task(scenario: int, replication: int) -> Outcome | None:
    """Runs one pair in a worker process that ``init_worker`` prepared."""
    return run_replication(_worker_input, scenario, replication, _worker_stop[0].is_set)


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
        on_progress(Progress(fraction, message))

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

    return _run_in_workers(workdir, tasks, begin, record, cancel, workers)


def _run_in_workers(
    workdir: Path,
    tasks: list[Task],
    begin: Callable[[], None],
    record: Callable[[Task, Outcome], None],
    cancel: CancelToken,
    workers: int,
) -> bool:
    """Every pair in up to ``workers`` spawned processes, ``begin`` called when the
    first starts and each recorded as it finishes; ``False`` when ``cancel`` was set."""
    context = multiprocessing.get_context("spawn")
    stop, ready = context.Event(), context.Event()
    try:
        return _in_pool(context, stop, ready, workdir, tasks, begin, record, cancel, workers)
    except BaseException as error:
        # The traceback keeps each frame it passed with its locals, the pool and ``stop``
        # among them; a caller that keeps the error in a cycle would leave ``stop`` to the
        # cycle collector, which on Python 3.12 can finalize it inside the multiprocessing
        # resource tracker and raise ReentrantCallError (#298). The finished frames are
        # cleared (their lines stay in the traceback) and this frame lets go of both.
        traceback.clear_frames(error.__traceback__)
        del stop, ready
        raise


def _in_pool(
    context: SpawnContext,
    stop: ProcessEvent,
    ready: ProcessEvent,
    workdir: Path,
    tasks: list[Task],
    begin: Callable[[], None],
    record: Callable[[Task, Outcome], None],
    cancel: CancelToken,
    workers: int,
) -> bool:
    """``_run_in_workers`` in a pool of ``context`` processes told to stop by ``stop``, the
    first that is ready setting ``ready``."""
    pool = ProcessPoolExecutor(
        max_workers=min(workers, len(tasks)),
        mp_context=context,
        initializer=init_worker,
        initargs=(str(workdir), stop, ready),
    )
    futures = _submitted(pool, tasks)
    with pool:
        pending = set(futures)
        try:
            if _first_ready(ready, pending, cancel):
                begin()
            while pending:
                if cancel.is_set():
                    _stop_all(stop, pending)
                    return False  # leaving the block waits for the running pairs to stop
                finished, pending = wait(pending, timeout=POLL_SECONDS, return_when=FIRST_COMPLETED)
                _record_ended(finished, futures, record)
        except BaseException:
            # A pair raised (a RunIssue such as E196, or a fault): the other workers stop
            # and the pairs not started are cancelled, so leaving the block does not wait
            # for the rest of the run (review of PR #160).
            _stop_all(stop, pending)
            raise
    return True


def _record_ended(
    ended: set[Future[Outcome | None]],
    futures: dict[Future[Outcome | None], Task],
    record: Callable[[Task, Outcome], None],
) -> None:
    """Records each ended pair, in order, and lets go of its outcome, which its future holds: a
    long run's would otherwise stay in memory after they are written (review of PR #1016)."""
    left = sorted(ended, key=futures.__getitem__, reverse=True)
    ended.clear()
    while left:
        future = left.pop()
        outcome = future.result()  # ends at once: wait() returned it done
        assert outcome is not None  # only a set stop event gives None
        record(futures.pop(future), outcome)


def _first_ready(
    ready: ProcessEvent, pending: set[Future[Outcome | None]], cancel: CancelToken
) -> bool:
    """Waits until a worker is ready; ``False`` when the run is cancelled, or a pair ended,
    first: a pool whose workers cannot start ends every pair with its error."""
    while not ready.wait(POLL_SECONDS):  # bound: a worker is ready, or the pool breaks
        if cancel.is_set() or any(future.done() for future in pending):
            return False
    return True


def _submitted(pool: ProcessPoolExecutor, tasks: list[Task]) -> dict[Future[Outcome | None], Task]:
    """Every pair given to ``pool``. The pool starts a process and then the thread that ends
    it, so when that thread cannot start, or a later process cannot, the processes started are
    ended here: they would wait for work, and this process for them, without end (#698)."""
    others = set(multiprocessing.active_children())
    try:
        return {pool.submit(run_task, *task): task for task in tasks}
    except BaseException:
        for process in set(multiprocessing.active_children()) - others:
            process.kill()
            process.join(KILL_WAIT_SECONDS)
        pool.shutdown(wait=False, cancel_futures=True)
        raise


def _stop_all(stop: ProcessEvent, pending: set[Future[Outcome | None]]) -> None:
    """Tells every worker to stop its pair and cancels the pairs not started."""
    stop.set()
    for future in pending:
        future.cancel()
