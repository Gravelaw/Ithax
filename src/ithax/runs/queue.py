"""The run queue (spec 3 "Run queue"; AKS-112).

At most ``max_concurrent`` runs execute at once; the others wait in ``queued`` and start in
the order they were submitted. Each run executes in a thread of its own (the run target then
starts the run's worker process). A job that is no longer ``queued`` when its turn comes
(cancelled or interrupted while waiting) is skipped. ``close`` starts nothing more, and
``join`` waits for the runs executing. ``on_finished`` is told of each job the queue
executed once it has returned and its place is free, so an observer that learns of the end
then finds the queue as it will be (CI on PR #36).

A job whose thread cannot start, on a machine with no thread left, never takes a place: it is
refused with E190 (``Job.refuse``) and reported as a job that ended, and the queue goes on to
the next one (#729).

The threads are daemon threads: a run's worker stops by itself when the service process
ends (spec 1 "Where the methods run"), and the service stops its runs before it exits.
"""

from __future__ import annotations

import collections
import logging
import threading
import time
import traceback
from collections.abc import Callable
from typing import Protocol

from ithax.model.issues import Issue
from ithax.runs.states import JobState

__all__ = ["Job", "RunQueue"]

_log = logging.getLogger(__name__)


class Job(Protocol):
    """A run the queue can execute (``ithax.runs.targets.LocalRun``)."""

    @property
    def run_id(self) -> str: ...

    @property
    def state(self) -> JobState: ...

    def execute(self) -> JobState: ...

    def refuse(self, issue: Issue, details: str) -> None:
        """Ends the job ``failed`` with ``issue`` if it is still ``queued``."""


def _no_thread() -> Issue:
    """E190: the service had no thread for the run."""
    return Issue(
        code="E190",
        component=None,
        path="",
        message="The run could not start: the engine service could not start a thread for it.",
        hint="Wait for other runs to end or close other programs, then run again; the details "
        "are in log.txt in the run folder.",
    )


class RunQueue:
    """Runs jobs in arrival order, at most ``max_concurrent`` at once."""

    def __init__(
        self, max_concurrent: int, on_finished: Callable[[Job], None] | None = None
    ) -> None:
        if max_concurrent < 1:
            raise ValueError(f"max_concurrent {max_concurrent!r} is below 1")
        self.max_concurrent = max_concurrent
        self.on_finished = on_finished
        self._lock = threading.Lock()
        self._waiting: collections.deque[Job] = collections.deque()
        self._threads: list[threading.Thread] = []
        self._closed = False

    @property
    def running(self) -> int:
        """How many jobs are executing."""
        with self._lock:
            return len(self._threads)

    @property
    def waiting(self) -> list[str]:
        """The run ids of the jobs waiting, in arrival order."""
        with self._lock:
            return [job.run_id for job in self._waiting]

    def submit(self, job: Job) -> None:
        """Adds ``job`` after every job waiting; ``RuntimeError`` once closed. A job whose
        turn has come and whose thread cannot start has been refused on return."""
        with self._lock:
            if self._closed:
                raise RuntimeError("the run queue is closed")
            self._waiting.append(job)
            refused = self._pump()
        self._refuse(refused)

    def close(self) -> None:
        """Starts no more jobs."""
        with self._lock:
            self._closed = True
            self._waiting.clear()

    def join(self, timeout_s: float) -> bool:
        """Waits up to ``timeout_s`` for the executing jobs to end; ``True`` when none is
        left."""
        deadline = time.monotonic() + timeout_s
        while True:  # bound: deadline, timeout_s
            with self._lock:
                threads = list(self._threads)
            if not threads:
                return True
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            threads[0].join(remaining)

    def _pump(self) -> list[tuple[Job, str]]:
        """Starts waiting jobs while there is room; called with the lock held. Returns the
        jobs whose thread could not start, each with the traceback, for ``_refuse``."""
        refused: list[tuple[Job, str]] = []
        while not self._closed and self._waiting and len(self._threads) < self.max_concurrent:
            job = self._waiting.popleft()
            if job.state != "queued":
                continue
            thread = threading.Thread(
                target=self._execute, args=(job,), name=f"ithax-run-{job.run_id}", daemon=True
            )
            try:
                thread.start()
            except Exception:
                refused.append((job, traceback.format_exc()))
            else:  # before the thread can look for itself, which needs the lock
                self._threads.append(thread)
        return refused

    def _refuse(self, refused: list[tuple[Job, str]]) -> None:
        """Ends the jobs ``_pump`` could not start; called without the lock, since a run's
        end reaches the service."""
        for job, details in refused:
            try:
                job.refuse(_no_thread(), "the run's thread could not start:\n" + details)
            except Exception:
                _log.exception("The run %s stopped with an error in the service.", job.run_id)
            self._report(job)

    def _execute(self, job: Job) -> None:
        try:
            job.execute()
        except Exception:
            _log.exception("The run %s stopped with an error in the service.", job.run_id)
        finally:
            with self._lock:
                self._threads.remove(threading.current_thread())
                refused = self._pump()
            self._report(job)
            self._refuse(refused)

    def _report(self, job: Job) -> None:
        if self.on_finished is not None:
            try:
                self.on_finished(job)
            except Exception:
                _log.exception("Reporting the end of the run %s failed.", job.run_id)
