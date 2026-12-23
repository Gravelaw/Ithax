"""A run's cancel token (``ithax.runs.cancel``) and why it exists (#298): no
multiprocessing semaphore of a run is left to the cycle collector, which on Python 3.12 can
finalize it inside the resource tracker and raise ``ReentrantCallError``."""

import gc
import threading
from multiprocessing.synchronize import SemLock
from pathlib import Path

import pytest
from dummy_adapters import DummyAdapter
from test_local_target import coffee_shop, file_bytes, target

from ithax.runs.cancel import RunCancel


def test_the_flag_and_the_workers_event_follow_set() -> None:
    cancel = RunCancel()
    assert not cancel.is_set()
    with cancel.for_worker() as shared:
        assert not shared.is_set()
        cancel.set()
        assert shared.is_set() and cancel.is_set()
    with cancel.for_worker() as later:  # a worker started after the cancel starts stopped
        assert later.is_set()


def test_a_set_from_another_thread_reaches_the_running_workers_event() -> None:
    cancel = RunCancel()
    with cancel.for_worker() as shared:
        thread = threading.Thread(target=cancel.set)
        thread.start()
        thread.join(timeout=10)
        assert shared.wait(timeout=10)


def test_after_the_block_set_touches_no_event() -> None:
    cancel = RunCancel()
    with cancel.for_worker() as shared:
        pass
    cancel.set()
    assert cancel.is_set() and not shared.is_set()


@pytest.mark.parametrize("cancelled", [True, False])
def test_a_run_in_a_reference_cycle_leaves_no_semaphore_to_the_collector(
    tmp_path: Path, cancelled: bool
) -> None:
    """A test, or a hook, that stores ``run.cancel`` on the run's adapter makes a cycle;
    the run's worker event is gone by the time the run ends, whether it was cancelled
    before its worker started or ran one to the end, so the cycle holds none."""
    adapter = DummyAdapter()
    hooks = {"on_state": lambda run, state: state == "running" and run.cancel()}
    run = target(tmp_path, adapter, **(hooks if cancelled else {})).create(
        file_bytes(coffee_shop()), "base"
    )
    adapter.on_translate = run.cancel  # the cycle; the worker's adapter is another object
    assert run.execute() == ("cancelled" if cancelled else "done")
    gc.set_debug(gc.DEBUG_SAVEALL)
    try:
        del run, adapter
        gc.collect()
        left = [item for item in gc.garbage if isinstance(item, SemLock)]
        assert any(type(item).__name__ == "LocalRun" for item in gc.garbage)
    finally:
        gc.set_debug(0)
        gc.garbage.clear()
    assert left == []
