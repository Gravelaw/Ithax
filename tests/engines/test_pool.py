"""The processes that run an engine's replications (#821)."""

import gc
import multiprocessing
import os
import threading
from concurrent.futures import Future
from multiprocessing.synchronize import Event as ProcessEvent
from pathlib import Path
from typing import Any, cast

import pytest

from ithax.engines import pool
from ithax.engines.pool import (
    Cancelled,
    KeepsWorkers,
    ReplicationWorkers,
    Task,
    first_ready,
    init_worker,
    keeping_workers,
)

TASKS = [(scenario, replication) for scenario in range(2) for replication in range(3)]


def process_of(workdir: Path, task: Task, cancelled: Cancelled) -> tuple[Task, int]:
    return task, os.getpid()


def failing(workdir: Path, task: Task, cancelled: Cancelled) -> tuple[Task, int]:
    raise ValueError(f"pair {task}")


class Engine(KeepsWorkers):
    """Runs ``TASKS`` in up to two processes."""

    def run(self, call: Any = process_of, cancel: Any = None) -> set[int]:
        """The processes they ran in."""
        found: dict[Task, tuple[Task, int]] = {}
        begun: list[int] = []
        with self.replication_workers(2, len(TASKS), ("json",)) as workers:
            whole = workers.run(
                call,
                Path(),
                TASKS,
                lambda: begun.append(len(found)),
                found.__setitem__,
                cancel or threading.Event(),
            )
        if not whole:
            return set()
        assert begun == [0]  # told once, before the first ends
        assert sorted(found) == TASKS and all(task == ran for task, (ran, _) in found.items())
        return {process for _, process in found.values()}


def test_a_run_ends_its_processes() -> None:
    assert os.getpid() not in Engine().run()
    assert multiprocessing.active_children() == []


def test_runs_share_their_processes_while_they_are_kept() -> None:
    engine = Engine()
    with keeping_workers(engine):
        used = [engine.run() for _ in range(3)]
        assert len(set().union(*used)) <= 2
        assert 1 <= len(multiprocessing.active_children()) <= 2
    assert multiprocessing.active_children() == []
    assert engine.run().isdisjoint(set().union(*used))  # and no longer


def test_a_pair_that_raises_ends_the_processes_and_the_next_run_has_new_ones() -> None:
    engine = Engine()
    with engine.keep_workers():
        before = engine.run()
        with pytest.raises(ValueError, match=r"pair \(\d, \d\)"):
            engine.run(failing)
        assert multiprocessing.active_children() == []
        assert engine.run().isdisjoint(before)


def test_a_cancel_ends_the_processes() -> None:
    engine, cancel = Engine(), threading.Event()
    cancel.set()
    with engine.keep_workers():
        assert engine.run(cancel=cancel) == set()
        assert multiprocessing.active_children() == []


def test_an_engine_that_keeps_no_processes_is_left_alone() -> None:
    with keeping_workers(object()):
        pass


def test_closing_twice_is_once() -> None:
    workers = ReplicationWorkers(1)
    workers.close()
    workers.close(stop=True)
    assert workers.closed


def test_a_process_is_ready_once_it_has_imported_what_it_needs() -> None:
    """What a process does first, done here so that it is measured."""
    context = multiprocessing.get_context("spawn")
    stop, ready = context.Event(), context.Event()
    try:
        with pytest.raises(ModuleNotFoundError):
            init_worker(["ithax.no_such_module"], stop, ready)
        assert not ready.is_set()
        init_worker(["json"], stop, ready)
        assert ready.is_set()
        assert pool.run_task(process_of, Path(), (1, 2)) == ((1, 2), os.getpid())
    finally:
        # This process is not a worker: it lets go of both events here, rather than leave
        # them to a later collection (#298).
        pool._worker_stop.clear()
        del stop, ready
        gc.collect()


class NeverReady:
    """A pool's ``ready`` event whose workers never start."""

    def wait(self, timeout: float) -> bool:
        return False


def test_the_wait_for_a_first_worker_ends_with_the_pool_or_a_cancel() -> None:
    broken: Future[Any] = Future()
    broken.set_exception(RuntimeError("no worker could start"))
    cancelled, ready = threading.Event(), cast(ProcessEvent, NeverReady())
    assert first_ready(ready, {broken}, cancelled) is False
    cancelled.set()
    assert first_ready(ready, {Future()}, cancelled) is False
