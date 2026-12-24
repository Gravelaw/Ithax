"""Fault injection for the run worker and the search supervisor (#246; retrospective P12):
a signal sent to the worker from outside (SIGTERM, SIGINT, SIGHUP, SIGKILL, and SIGTERM
twice), a worker killed while it starts, a worker that cannot start, a worker that ignores
SIGTERM, a cancel while the results are written, and an exception while the worker's
processes are cleaned up.

Whatever happens, the run ends in a final state, its folder loads (``read_run_manifest``),
its ``worker.lock`` is gone, so ``recover_interrupted`` finds nothing left running, and no
process the run started is left. The search supervisor runs each candidate in a worker of
its own (``LocalRun._execute_search``), so each fault is also injected into a candidate's
worker. Tests of the same faults that already exist elsewhere are named in the comments.
"""

import json
import multiprocessing.context
import os
import re
import signal
import threading
import time
from collections.abc import Callable, Iterator
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from dummy_adapters import (
    TERM_IGNORED,
    DummyAdapter,
    SearchSlowAdapter,
    SearchTermIgnoringAdapter,
    SlowAdapter,
    TermIgnoringAdapter,
)
from test_local_target import coffee_shop, file_bytes
from test_search import searching

from failing_threads import NO_THREAD, fail_thread_start
from ithax.engines.adapter import EngineAdapter
from ithax.model.issues import Issue
from ithax.runs import groups, targets
from ithax.runs.drive_child import drive_main
from ithax.runs.lock import LOCK_FILE
from ithax.runs.manifest import read_run_manifest
from ithax.runs.run_child import place_results
from ithax.runs.states import FINAL_STATES
from ithax.runs.targets import LocalRun, LocalTarget, recover_interrupted
from processes import process_ended
from signals import default_sighup

#: How long a test waits for a run to reach a point or to end.
WAIT_S = 60.0
#: The log line a worker start writes, with its process id.
STARTED = re.compile(r"worker started, process (\d+)")


@pytest.fixture(autouse=True)
def sighup_by_default() -> Iterator[None]:
    """Processes the test starts end on SIGHUP, even under ``nohup`` (review of PR #335)."""
    with default_sighup():
        yield


def created(
    tmp_path: Path, adapter: EngineAdapter, *, search: bool = False, **options: Any
) -> LocalRun:
    local = LocalTarget(tmp_path / "runs", adapters={adapter.name: adapter}, **options)
    if search:
        document = searching("bowl", value=1, high=2)
        return local.create(json.dumps(document).encode("utf-8"), "base")
    return local.create(file_bytes(coffee_shop()), "base")


def log_text(run: LocalRun) -> str:
    return (run.folder / "log.txt").read_text(encoding="utf-8")


def wait_for(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + WAIT_S
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.02)


def started(run: LocalRun, after: str = "") -> int | None:
    """The process id of the last worker started after the log line ``after``, if any."""
    found = STARTED.findall(log_text(run).partition(after)[2] if after else log_text(run))
    return int(found[-1]) if found else None


def running_worker(run: LocalRun, after: str = "") -> int:
    """Waits until a worker started after ``after`` is working; its process id."""
    wait_for(lambda: started(run, after) is not None and run.manifest["fraction"] > 0)
    pid = started(run, after)
    assert pid is not None
    return pid


def in_thread(run: LocalRun) -> threading.Thread:
    thread = threading.Thread(target=run.execute)
    thread.start()
    return thread


def ended(run: LocalRun, thread: threading.Thread) -> dict[str, Any]:
    """Waits for the run to end and checks it left a folder that loads; its manifest."""
    thread.join(timeout=WAIT_S)
    assert not thread.is_alive()
    return left_loadable(run)


def left_loadable(run: LocalRun) -> dict[str, Any]:
    """The run is final, its folder loads, and nothing it started is still running."""
    manifest = read_run_manifest(run.folder)
    assert manifest is not None
    assert manifest["state"] in FINAL_STATES and manifest["ended"] is not None
    assert not (run.folder / LOCK_FILE).exists()
    assert recover_interrupted(run.folder.parent) == []
    for pid in STARTED.findall(log_text(run)):
        wait_for(partial(process_ended, int(pid)))
    return manifest


def e190(run: LocalRun, manifest: dict[str, Any], details: str) -> None:
    """The run failed with E190, and its log gives ``details``."""
    assert manifest["state"] == "failed"
    assert manifest["error"]["code"] == "E190"
    assert details in log_text(run)


def test_a_run_refused_a_thread_fails_and_one_cancelled_first_does_not(tmp_path: Path) -> None:
    """The run queue's refusal of a run whose thread could not start (#729)."""
    issue = Issue(code="E190", component=None, path="", message="not started", hint="again")
    run, cancelled = (created(tmp_path, DummyAdapter()) for _ in range(2))
    run.refuse(issue, "why")
    manifest = left_loadable(run)
    e190(run, manifest, "why")
    assert manifest["error"] == issue.as_dict()
    assert manifest["started"] is None
    assert run.execute() == "failed"
    cancelled.cancel()
    cancelled.refuse(issue, "why")
    assert left_loadable(cancelled)["state"] == "cancelled"


# --- a signal from outside ----------------------------------------------------------------

STOPPING = [signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGKILL]


def exit_status(number: int) -> str:
    """How the log gives a worker's end by signal ``number``: by the signal, SIGINT too,
    which the worker takes with the system's default action, not as ``KeyboardInterrupt``
    (#459)."""
    return f"the worker ended without reporting, exit status {-number}"


@pytest.mark.parametrize("number", STOPPING, ids=lambda number: signal.Signals(number).name)
def test_a_worker_stopped_by_a_signal_fails_the_run_with_e190(tmp_path: Path, number: int) -> None:
    run = created(tmp_path, SlowAdapter())
    thread = in_thread(run)
    os.kill(running_worker(run), number)
    manifest = ended(run, thread)
    e190(run, manifest, exit_status(number))
    assert "summary.json" not in os.listdir(run.folder)


@pytest.mark.parametrize("number", STOPPING, ids=lambda number: signal.Signals(number).name)
def test_a_signal_while_the_worker_starts_ends_it_by_the_signal(
    tmp_path: Path, number: int
) -> None:
    """#459: a signal that reaches the worker while it is still starting (importing its
    adapter, before ``child_main``) ends it by the signal. A SIGINT used to arrive there as
    ``KeyboardInterrupt``, which ended the worker with status 1, or, where Python swallows
    it (a weakref callback during an import), let the worker go on and fail later with an
    unrelated error."""
    from slow_import_adapter import SlowImportAdapter

    run = created(tmp_path, SlowImportAdapter())
    thread = in_thread(run)
    wait_for(lambda: started(run) is not None)
    pid = started(run)
    assert pid is not None
    os.kill(pid, number)  # within the 1 s import of the adapter's module
    manifest = ended(run, thread)
    e190(run, manifest, exit_status(number))


def test_a_worker_sent_sigterm_twice_fails_the_run_once(tmp_path: Path) -> None:
    run = created(tmp_path, SlowAdapter())
    thread = in_thread(run)
    pid = running_worker(run)
    os.kill(pid, signal.SIGTERM)
    os.kill(pid, signal.SIGTERM)
    manifest = ended(run, thread)
    e190(run, manifest, exit_status(signal.SIGTERM))
    assert log_text(run).count("state failed") == 1


@pytest.mark.parametrize("number", STOPPING, ids=lambda number: signal.Signals(number).name)
def test_a_candidate_stopped_by_a_signal_fails_the_search(tmp_path: Path, number: int) -> None:
    run = created(tmp_path, SearchSlowAdapter(), search=True)
    thread = in_thread(run)
    # Whether the candidate has reached its adapter or is still starting, every signal ends
    # it by the signal: SIGINT is held from its start (#459).
    os.kill(running_worker(run, after="evaluation search-001"), number)
    manifest = ended(run, thread)
    e190(run, manifest, exit_status(number))
    assert not (run.engine_folder / "confirm-000").exists()


def test_sigterm_ignored_by_a_worker_leaves_it_running_until_cancel_kills_it(
    tmp_path: Path,
) -> None:
    # Ignored SIGTERM on cancel, single run: test_local_target.py,
    # test_a_worker_that_ignores_terminate_is_killed.
    run = created(tmp_path, TermIgnoringAdapter(), cancel_grace_s=0.2, kill_grace_s=0.2)
    thread = in_thread(run)
    pid = running_worker(run)
    os.kill(pid, signal.SIGTERM)
    thread.join(timeout=0.5)  # sleep: the worker ignores SIGTERM, so the run goes on
    assert thread.is_alive() and run.state == "running"
    run.cancel()
    manifest = ended(run, thread)
    assert manifest["state"] == "cancelled"
    assert "killed" in log_text(run)


def test_a_candidate_that_ignores_sigterm_is_killed_on_cancel(tmp_path: Path) -> None:
    run = created(
        tmp_path, SearchTermIgnoringAdapter(), search=True, cancel_grace_s=0.2, kill_grace_s=0.2
    )
    thread = in_thread(run)
    wait_for(lambda: (run.engine_folder / "search-001" / TERM_IGNORED).exists())
    run.cancel()
    manifest = ended(run, thread)
    assert manifest["state"] == "cancelled"
    assert "killed" in log_text(run)


# --- starting the worker -------------------------------------------------------------------


def runs_an_adapter(process: Any) -> bool:
    """Whether a process about to start is a worker, not the driver of a search."""
    return process._target is not drive_main


def killed_as_it_starts(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every worker is killed as soon as it has started, before it is adopted."""
    start = multiprocessing.context.SpawnProcess.start

    def start_then_kill(self: multiprocessing.context.SpawnProcess) -> None:
        worker = runs_an_adapter(self)  # asked first: start() drops the target
        start(self)
        if not worker:
            return
        assert self.pid is not None
        os.kill(self.pid, signal.SIGKILL)

    monkeypatch.setattr(multiprocessing.context.SpawnProcess, "start", start_then_kill)


def test_a_worker_killed_as_it_starts_fails_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    killed_as_it_starts(monkeypatch)
    run = created(tmp_path, DummyAdapter())
    e190(run, ended(run, in_thread(run)), exit_status(signal.SIGKILL))


def test_a_candidate_killed_as_it_starts_fails_the_search(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    killed_as_it_starts(monkeypatch)
    run = created(tmp_path, SearchSlowAdapter(), search=True)
    e190(run, ended(run, in_thread(run)), exit_status(signal.SIGKILL))


def test_a_candidate_that_cannot_start_fails_the_search(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # For a single run: test_local_target.py,
    # test_a_worker_that_cannot_start_is_e190_and_the_run_ends.
    start = multiprocessing.context.SpawnProcess.start

    def refuse(self: multiprocessing.context.SpawnProcess) -> None:
        if not runs_an_adapter(self):
            return start(self)
        raise OSError(11, "Resource temporarily unavailable 4242")

    monkeypatch.setattr(multiprocessing.context.SpawnProcess, "start", refuse)
    run = created(tmp_path, SearchSlowAdapter(), search=True)
    e190(run, ended(run, in_thread(run)), "4242")


# --- writing the results and cleaning up ---------------------------------------------------


@pytest.mark.parametrize("search", [False, True], ids=["run", "search"])
def test_a_cancel_while_the_results_are_written_waits_and_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, search: bool
) -> None:
    run = created(tmp_path, DummyAdapter(), search=search)
    write = place_results
    answers: list[bool] = []

    def cancel_while_writing(*arguments: Any) -> None:
        canceller = threading.Thread(target=lambda: answers.append(run.cancel()))
        canceller.start()
        canceller.join(timeout=0.5)  # sleep: the cancel must wait for the write to end
        assert canceller.is_alive()
        write(*arguments)
        monkeypatch.setattr(targets, "place_results", write)
        threads.append(canceller)

    threads: list[threading.Thread] = []
    monkeypatch.setattr(targets, "place_results", cancel_while_writing)
    thread = in_thread(run)
    manifest = ended(run, thread)
    threads[0].join(timeout=WAIT_S)
    assert answers == [False]
    assert manifest["state"] == "done"
    assert (run.folder / "summary.json").exists() and (run.folder / "tables").is_dir()


@pytest.mark.parametrize("search", [False, True], ids=["run", "search"])
def test_an_exception_while_cleaning_up_the_workers_group_fails_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, search: bool
) -> None:
    # The TERM step raising inside end_group: tests/runs/test_groups.py.
    end_group = groups.end_group

    def end_then_raise(*arguments: Any) -> None:
        end_group(*arguments)
        raise RuntimeError("cleanup detail 5150")

    monkeypatch.setattr("ithax.runs.targets.end_group", end_then_raise)
    run = created(tmp_path, DummyAdapter(), search=search)
    e190(run, ended(run, in_thread(run)), "cleanup detail 5150")


@pytest.mark.parametrize("failing", [1, 2])
def test_a_link_whose_thread_cannot_start_ends_the_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failing: int
) -> None:
    """#698: the reader's or the writer's thread of the pipe to a worker just started."""
    run = created(tmp_path, SlowAdapter(), limit_grace_s=0.2)
    picked = fail_thread_start(
        monkeypatch, lambda thread: thread.name == "ithax-child-link", failing
    )
    assert run.execute() == "failed"
    log = (run.folder / "log.txt").read_text(encoding="utf-8")
    assert len(picked) == failing and NO_THREAD in log
    started = STARTED.search(log)
    assert started is not None and process_ended(int(started[1]))
    manifest = read_run_manifest(run.folder)
    assert manifest is not None and manifest["error"]["code"] == "E190"
    assert not (run.folder / LOCK_FILE).exists()
