"""The processes an engine runs its replications in (spec 1 "Division of labour").

``ReplicationWorkers`` holds up to ``count`` separately started (``spawn``) processes, through
``concurrent.futures.ProcessPoolExecutor``, and ``run`` gives them the pairs (scenario,
replication) of one engine input. They stay until ``close``, so that a search, which runs the
same engine for every setting it tries, starts them once (#821): an adapter that is a
``KeepsWorkers`` holds them from one ``run`` to the next inside ``keep_workers``.

``cancel`` is looked at every ``POLL_SECONDS``, and then a stop event is set, which the
processes check as they run, the pairs not started are dropped and the running ones waited for.
A pair that raises stops the others the same way. Either ends the processes: the next ``run``
of a ``KeepsWorkers`` starts new ones.
"""

from __future__ import annotations

import contextlib
import multiprocessing
import traceback
from collections.abc import Callable, Collection, Iterator, Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from importlib import import_module
from multiprocessing.synchronize import Event as ProcessEvent
from pathlib import Path
from typing import Any

from ithax.engines.adapter import CancelToken

__all__ = [
    "POLL_SECONDS",
    "Cancelled",
    "KeepsWorkers",
    "ReplicationWorkers",
    "Task",
    "first_ready",
    "keeping_workers",
]

#: A pair: the scenario's place in the engine input and the replication's number.
Task = tuple[int, int]
#: What a task asks, as often as it can, to know whether to stop.
Cancelled = Callable[[], bool]

#: The longest wait between two checks of ``cancel``.
POLL_SECONDS = 0.1
#: How long a killed process may take to be reaped.
KILL_WAIT_SECONDS = 5.0

# In one of the processes: its stop event, set by ``init_worker``.
_worker_stop: list[ProcessEvent] = []


def init_worker(modules: Sequence[str], stop: ProcessEvent, ready: ProcessEvent) -> None:
    """Prepares a process: imports what its pairs need, keeps the stop event and sets
    ``ready``, since its first pair starts next."""
    for module in modules:
        import_module(module)
    _worker_stop[:] = [stop]
    ready.set()


def run_task[Outcome](
    call: Callable[[Path, Task, Cancelled], Outcome], workdir: Path, task: Task
) -> Outcome:
    """One pair, in a process that ``init_worker`` prepared."""
    return call(workdir, task, _worker_stop[0].is_set)


class ReplicationWorkers:
    """Up to ``count`` processes, started when there is work for them, with ``modules``
    imported. A context manager that closes them."""

    def __init__(self, count: int, modules: Sequence[str] = ()) -> None:
        self.count = count
        context = multiprocessing.get_context("spawn")
        self._stop: ProcessEvent | None = context.Event()
        self._ready: ProcessEvent | None = context.Event()
        self._pool: ProcessPoolExecutor | None = ProcessPoolExecutor(
            max_workers=count,
            mp_context=context,
            initializer=init_worker,
            initargs=(tuple(modules), self._stop, self._ready),
        )

    @property
    def closed(self) -> bool:
        return self._pool is None

    def __enter__(self) -> ReplicationWorkers:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self, stop: bool = False) -> None:
        """Ends the processes, once each has finished its pair, or, with ``stop``, has been told
        to leave it; the pairs not started are then dropped.

        This lets go of the events: whatever keeps an error of ``run`` in a cycle would leave
        them to the cycle collector, which on Python 3.12 can finalize one inside the
        multiprocessing resource tracker and raise ReentrantCallError (#298)."""
        if stop and self._stop is not None:
            self._stop.set()
        pool, self._pool = self._pool, None
        self._stop = self._ready = None
        if pool is not None:
            pool.shutdown(cancel_futures=stop)

    def run[Outcome](
        self,
        call: Callable[[Path, Task, Cancelled], Outcome | None],
        workdir: Path,
        tasks: Sequence[Task],
        begin: Callable[[], None],
        record: Callable[[Task, Outcome], None],
        cancel: CancelToken,
    ) -> bool:
        """``call(workdir, task, cancelled)`` for every task, ``begin`` called once a process is
        ready for the first and ``record`` given each outcome as it comes; ``False`` when
        ``cancel`` was set before the last."""
        try:
            whole = self._run(call, workdir, tasks, begin, record, cancel)
        except BaseException as error:
            # The finished frames are cleared (their lines stay in the traceback): they hold
            # the pool, and with it the events (``close``).
            traceback.clear_frames(error.__traceback__)
            self.close(stop=True)
            raise
        if not whole:
            self.close(stop=True)
        return whole

    def _run[Outcome](
        self,
        call: Callable[[Path, Task, Cancelled], Outcome | None],
        workdir: Path,
        tasks: Sequence[Task],
        begin: Callable[[], None],
        record: Callable[[Task, Outcome], None],
        cancel: CancelToken,
    ) -> bool:
        futures = self._submitted(call, workdir, tasks)
        assert self._ready is not None
        if first_ready(self._ready, futures, cancel):
            begin()
        while futures:  # bound: each pair ends, and a cancel leaves
            if cancel.is_set():
                return False
            finished, _ = wait(futures, timeout=POLL_SECONDS, return_when=FIRST_COMPLETED)
            record_ended(finished, futures, record)
        return True

    def _submitted[Outcome](
        self,
        call: Callable[[Path, Task, Cancelled], Outcome],
        workdir: Path,
        tasks: Sequence[Task],
    ) -> dict[Future[Outcome], Task]:
        """Every pair given to the pool. It starts a process and then the thread that ends it, so
        when that thread cannot start, or a later process cannot, the processes started are ended
        here: they would wait for work, and this process for them, without end (#698)."""
        assert self._pool is not None  # it is not used once closed
        others = set(multiprocessing.active_children())
        try:
            return {self._pool.submit(run_task, call, workdir, task): task for task in tasks}
        except BaseException:
            for process in set(multiprocessing.active_children()) - others:
                process.kill()
                process.join(KILL_WAIT_SECONDS)
            self._pool.shutdown(wait=False, cancel_futures=True)
            self._pool = None
            raise


def record_ended[Outcome](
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


def first_ready(ready: ProcessEvent, pending: Collection[Future[Any]], cancel: CancelToken) -> bool:
    """Waits until a process is ready; ``False`` when the run is cancelled, or a pair ended,
    first: a pool whose processes cannot start ends every pair with its error."""
    while not ready.wait(POLL_SECONDS):  # bound: a process is ready, or the pool breaks
        if cancel.is_set() or any(future.done() for future in pending):
            return False
    return True


class KeepsWorkers:
    """An adapter whose runs share their processes inside ``keep_workers`` (#821)."""

    _keeping = False
    _kept: ReplicationWorkers | None = None

    @contextlib.contextmanager
    def keep_workers(self) -> Iterator[None]:
        """Until it ends, ``run`` leaves its processes to the next one."""
        self._keeping = True
        try:
            yield
        finally:
            self._keeping = False
            kept, self._kept = self._kept, None
            if kept is not None:
                kept.close()

    @contextlib.contextmanager
    def replication_workers(
        self, workers: int, tasks: int, modules: Sequence[str]
    ) -> Iterator[ReplicationWorkers]:
        """The processes for one ``run`` of ``tasks`` pairs in up to ``workers``."""
        if not self._keeping:
            with ReplicationWorkers(min(workers, tasks), modules) as own:
                yield own
            return
        if self._kept is None or self._kept.closed:
            self._kept = ReplicationWorkers(workers, modules)
        yield self._kept


def keeping_workers(adapter: object) -> contextlib.AbstractContextManager[None]:
    """``adapter.keep_workers()``, when it is a ``KeepsWorkers``."""
    if isinstance(adapter, KeepsWorkers):
        return adapter.keep_workers()
    return contextlib.nullcontext()
