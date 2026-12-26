"""Every scenario and replication, in this process or in worker processes (spec 1
"Division of labour" and "Engine adapter interface"; AKS-98).

Results do not depend on ``workers``; ``cancel`` stops a long run quickly, also while
workers run; progress reports a fraction and "Scenario 1 of 2, replication 12 of 30", counting the
scenario's finished replications (#421).
"""

import copy
import gc
import multiprocessing
import re
import threading
import time
import weakref
from concurrent.futures import Future
from concurrent.futures.process import (
    _ExecutorManagerThread as _ManagerThread,
)
from multiprocessing.synchronize import Event as ProcessEvent
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import ModelMaker, line, outcomes, written

from failing_threads import NO_THREAD, fail_thread_start
from ithax.engines.adapter import Progress, RunIssue
from ithax.engines.process import runner
from ithax.engines.process.replication import Outcome, Task
from ithax.engines.process.runner import (
    init_worker,
    run_all,
    run_task,
)
from ithax.engines.process.translate import read_input, write_input
from ithax.engines.process.writer import REPLICATIONS_SCHEMA

MESSAGE = re.compile(r"Scenario (\d+) of (\d+), replication (\d+) of (\d+)")


def two_scenarios(make_model: ModelMaker, workdir: Path, length: str = "2 h") -> dict[str, Any]:
    components, connections = line(
        {"dist": "exponential", "mean": "2 min"},
        {"dist": "exponential", "mean": "1.5 min"},
        capacity={"$param": "tills"},
    )
    model = make_model(
        components,
        connections,
        length=length,
        warmup="10 min",
        replications=3,
        seed=2024,
        parameters={"tills": {"value": 1, "type": "integer"}},
        scenarios=[{"id": "one", "set": {}}, {"id": "two", "set": {"tills": 2}}],
    )
    write_input(model, "e", workdir)
    return read_input(workdir)


def test_results_do_not_depend_on_workers(make_model: ModelMaker, tmp_path: Path) -> None:
    engine = two_scenarios(make_model, tmp_path)
    serial = outcomes(tmp_path, engine, lambda progress: None, threading.Event(), 1)
    parallel = outcomes(tmp_path, engine, lambda progress: None, threading.Event(), 2)
    assert serial is not None and parallel is not None
    assert serial == parallel
    assert sorted(serial) == [(s, r) for s in range(2) for r in range(3)]
    one, two = written(tmp_path / "1", engine, serial), written(tmp_path / "2", engine, parallel)
    for name in one:
        assert one[name].equals(two[name])


@pytest.mark.parametrize("workers", [1, 2])
def test_progress_counts_each_finished_replication(
    make_model: ModelMaker, tmp_path: Path, workers: int
) -> None:
    engine = two_scenarios(make_model, tmp_path, length="30 min")
    reports: list[Progress] = []
    assert outcomes(tmp_path, engine, reports.append, threading.Event(), workers) is not None
    # 0 as the first replication starts (spec 1 "Engine contract"; #739).
    assert [report.fraction for report in reports] == [n / 6 for n in range(7)]
    assert reports.pop(0).message == "Scenario 1 of 2, replication 0 of 3"
    finished = set()
    for report in reports:
        match = MESSAGE.fullmatch(report.message)
        assert match is not None, report.message
        scenario, scenarios, replication, replications = map(int, match.groups())
        assert (scenarios, replications) == (2, 3)
        finished.add((scenario, replication))
    assert finished == {(s, r) for s in (1, 2) for r in (1, 2, 3)}
    if workers == 1:
        assert reports[0].message == "Scenario 1 of 2, replication 1 of 3"
        assert reports[-1].message == "Scenario 2 of 2, replication 3 of 3"


def test_progress_counts_replications_finished_out_of_order(
    make_model: ModelMaker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#421: workers finish pairs out of order, so the last report of a scenario named the
    last pair to finish ("replication 98 of 100" at Done); it counts the finished ones."""
    engine = two_scenarios(make_model, tmp_path, length="30 min")
    outcome = outcomes(tmp_path, engine, lambda progress: None, threading.Event(), 1)
    assert outcome is not None

    def backwards(
        workdir: Path, tasks: Any, begin: Any, record: Any, cancel: Any, workers: int
    ) -> bool:
        for task in reversed(tasks):
            record(task, outcome[task])
        return True

    monkeypatch.setattr(runner, "_run_in_workers", backwards)
    reports: list[Progress] = []
    assert outcomes(tmp_path, engine, reports.append, threading.Event(), 2) is not None
    assert [report.message for report in reports] == [
        "Scenario 2 of 2, replication 1 of 3",
        "Scenario 2 of 2, replication 2 of 3",
        "Scenario 2 of 2, replication 3 of 3",
        "Scenario 1 of 2, replication 1 of 3",
        "Scenario 1 of 2, replication 2 of 3",
        "Scenario 1 of 2, replication 3 of 3",
    ]


@pytest.mark.parametrize("workers", [1, 2])
def test_a_recorded_outcome_is_let_go_of(
    make_model: ModelMaker, tmp_path: Path, workers: int
) -> None:
    """Review of PR #1016: the samples of a long run stayed in memory after they were written."""
    engine = two_scenarios(make_model, tmp_path, length="30 min")
    engine["experiment"]["replications"] = 10
    given: list[weakref.ref[Any]] = []
    alive: list[int] = []

    def keep(task: Task, outcome: Outcome) -> None:
        given.append(weakref.ref(outcome.series))
        alive.append(sum(series() is not None for series in given))

    run_all(tmp_path, engine, keep, lambda progress: None, threading.Event(), workers)
    assert len(alive) == 20 and max(alive) <= 2  # this one, and the one recorded before it


@pytest.mark.parametrize("workers", [1, 2])
def test_a_cancel_set_before_the_run_runs_nothing(
    make_model: ModelMaker, tmp_path: Path, workers: int
) -> None:
    engine = two_scenarios(make_model, tmp_path)
    cancel = threading.Event()
    cancel.set()
    reports: list[Progress] = []
    assert outcomes(tmp_path, engine, reports.append, cancel, workers) is None
    assert reports == []


def test_a_pool_whose_thread_cannot_start_leaves_no_process(
    make_model: ModelMaker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#698: the pool starts a process, then the thread that would end it. That process waited
    for work without end, and the run's worker for it, up to the run's time limit."""
    engine = two_scenarios(make_model, tmp_path)
    picked = fail_thread_start(monkeypatch, lambda thread: isinstance(thread, _ManagerThread))
    with pytest.raises(RuntimeError, match=NO_THREAD):
        outcomes(tmp_path, engine, lambda progress: None, threading.Event(), 2)
    assert len(picked) == 1
    assert multiprocessing.active_children() == []


def test_cancel_stops_a_long_run_quickly(make_model: ModelMaker, tmp_path: Path) -> None:
    """Two scenarios of three replications of 10,000 h would take minutes; in this process
    the run stops within a second of the cancel. The token is this process's own: the SimPy
    graphs are cycles that hold it, and would leave a semaphore to the collector (#860)."""
    engine = two_scenarios(make_model, tmp_path, length="10000 h")
    cancel = threading.Event()
    after = 0.3
    timer = threading.Timer(after, cancel.set)
    started = time.monotonic()
    timer.start()
    try:
        assert outcomes(tmp_path, engine, lambda progress: None, cancel, 1) is None
    finally:
        timer.cancel()
    assert time.monotonic() - started < after + 1.0


def test_cancel_stops_running_workers_within_a_second(
    make_model: ModelMaker, tmp_path: Path
) -> None:
    """Workers that run replications stop within a second of the cancel (#173). A spawned
    worker imports the engine first, which under load takes more than a second (checks
    (3.13), run 43612701781: 2.77 s), and the pool waits for it before it can see the
    stop; so the cancel is set only once every worker has started and the "long" pairs
    run. The pairs are queued "long", "long", "quick", "quick" (two replications each, the
    least allowed, E170) for three workers, and a worker takes a pair only after its
    start-up, in queue order: when a "quick" pair reports, the worker that ran it had
    started, and both "long" pairs, taken before it, run in the two other workers, which had
    started too (review of PR #174). "quick" has one arrival, so it ends at once; "long"
    would take minutes."""
    components, connections = line(
        {"dist": "exponential", "mean": "2 min"}, {"dist": "exponential", "mean": "1.5 min"}
    )
    components[0]["params"]["max_items"] = {"$param": "items"}
    model = make_model(
        components,
        connections,
        length="10000 h",
        warmup="10 min",
        replications=2,
        seed=2024,
        parameters={"items": {"value": 1_000_000_000, "type": "integer", "min": 1}},
        scenarios=[{"id": "long", "set": {}}, {"id": "quick", "set": {"items": 1}}],
    )
    write_input(model, "e", tmp_path)
    engine = read_input(tmp_path)
    cancel = multiprocessing.Event()
    cancelled: list[float] = []

    def on_progress(progress: Progress) -> None:
        if progress.fraction == 0:  # the first replication starts: none has ended
            return
        messages.append(progress.message)
        if not cancelled:
            cancelled.append(time.monotonic())
            cancel.set()

    messages: list[str] = []
    assert outcomes(tmp_path, engine, on_progress, cancel, 3) is None
    # Only "quick" pairs finished: the cancel came while both "long" pairs ran.
    assert messages and all(message.startswith("Scenario 2 of 2,") for message in messages)
    assert time.monotonic() - cancelled[0] < 1.0


def test_a_run_issue_in_one_worker_stops_the_others_quickly(
    make_model: ModelMaker, tmp_path: Path
) -> None:
    """Review of PR #160 (#74): scenario "loop" circles one item through a server of 0 s
    service and stops with E196 after about a second; scenario "long", at 1 s of service
    for 10,000 h, would take minutes. Three workers take the pairs in order: both "long"
    pairs and the first "loop" pair. The E196 reaches the caller in seconds, well inside 30: the two
    other workers are told to stop and the last pair, not started, is cancelled."""
    service = {"dist": "constant", "value": {"$param": "pause"}}
    till = {"id": "till", "type": "server", "params": {"capacity": 1, "service": service}}
    arrivals = {
        "id": "arrivals",
        "type": "source",
        "params": {"interarrival": {"dist": "constant", "value": "60 s"}, "max_items": 1},
    }
    model = make_model(
        [arrivals, till],
        [("arrivals.out", "till.in"), ("till.out", "till.in")],
        length="10000 h",
        replications=2,
        parameters={"pause": {"value": "1 s", "type": "quantity"}},
        scenarios=[{"id": "long", "set": {}}, {"id": "loop", "set": {"pause": "0 s"}}],
    )
    write_input(model, "e", tmp_path)
    started = time.monotonic()
    with pytest.raises(RunIssue) as raised:
        outcomes(tmp_path, read_input(tmp_path), lambda progress: None, threading.Event(), 3)
    assert raised.value.issue.code == "E196"
    assert "scenario 'loop'" in raised.value.issue.message
    assert time.monotonic() - started < 30.0


@pytest.mark.parametrize("workers", [1, 2])
def test_replications_are_numbered_from_the_first_replication(
    make_model: ModelMaker, tmp_path: Path, workers: int
) -> None:
    """#79: an experiment whose ``first_replication`` is 2 runs the streams of replications
    2 to 4, so each outcome is a plain run's for that number, and the table carries the
    numbers; progress still counts the run's own replications from 1."""
    engine = two_scenarios(make_model, tmp_path, length="30 min")
    plain = outcomes(tmp_path, engine, lambda progress: None, threading.Event(), 1)
    assert plain is not None
    shifted_input = copy.deepcopy(engine)
    shifted_input["experiment"]["first_replication"] = 2
    shifted_input["experiment"]["replications"] = 1
    reports: list[Progress] = []
    shifted = outcomes(tmp_path, shifted_input, reports.append, threading.Event(), workers)
    assert shifted is not None
    assert sorted(shifted) == [(0, 2), (1, 2)]
    assert all(shifted[task] == plain[task] for task in shifted)
    tables = written(tmp_path / "output", shifted_input, shifted)
    for name in tables:
        assert tables[name].num_rows > 0
        assert set(tables[name]["replication"].to_pylist()) == {2}
    assert sorted(report.message for report in reports) == [
        "Scenario 1 of 2, replication 0 of 1",
        "Scenario 1 of 2, replication 1 of 1",
        "Scenario 2 of 2, replication 1 of 1",
    ]


class NeverReady:
    """A pool's ``ready`` event whose workers never start."""

    def wait(self, timeout: float) -> bool:
        return False


def test_the_wait_for_a_first_worker_ends_with_the_pool_or_a_cancel() -> None:
    broken: Future[Any] = Future()
    broken.set_exception(RuntimeError("no worker could start"))
    cancelled, ready = threading.Event(), cast(ProcessEvent, NeverReady())
    assert runner._first_ready(ready, {broken}, cancelled) is False
    cancelled.set()
    assert runner._first_ready(ready, {Future()}, cancelled) is False


def test_workers_below_one_are_refused(make_model: ModelMaker, tmp_path: Path) -> None:
    engine = two_scenarios(make_model, tmp_path)
    with pytest.raises(ValueError, match="workers 0"):
        outcomes(tmp_path, engine, lambda progress: None, threading.Event(), 0)


def test_a_worker_reads_the_input_once_and_runs_pairs(
    make_model: ModelMaker, tmp_path: Path
) -> None:
    """The functions a worker process runs, called here so that they are measured."""
    engine = two_scenarios(make_model, tmp_path, length="30 min")
    context = multiprocessing.get_context("spawn")
    stop, ready = context.Event(), context.Event()
    init_worker(str(tmp_path), stop, ready)
    try:
        assert ready.is_set()
        serial = outcomes(tmp_path, engine, lambda progress: None, threading.Event(), 1)
        assert serial is not None
        assert run_task(1, 2) == serial[(1, 2)]
        stop.set()
        assert run_task(0, 0) is None
    finally:
        # This process is not a worker: it lets go of both events, and collects the
        # SimPy graphs that still hold one here, rather than leave it to a later
        # collection, which on Python 3.12 can run inside the multiprocessing resource
        # tracker and raise ReentrantCallError (#298).
        runner._worker_input.clear()
        runner._worker_stop.clear()
        del stop, ready
        gc.collect()


def test_the_table_has_the_spec_columns_in_scenario_and_replication_order(
    make_model: ModelMaker, tmp_path: Path
) -> None:
    engine = two_scenarios(make_model, tmp_path, length="30 min")
    done = outcomes(tmp_path, engine, lambda progress: None, threading.Event(), 1)
    assert done is not None
    shuffled = dict(reversed(list(done.items())))
    table = written(tmp_path / "output", engine, shuffled)["replications"]
    assert table.schema == REPLICATIONS_SCHEMA
    assert table.schema.names == ["scenario", "replication", "metric", "value", "unit"]
    assert table.num_rows == 6 * 13
    keys = list(zip(table["scenario"].to_pylist(), table["replication"].to_pylist(), strict=True))
    assert keys == sorted(keys, key=lambda key: (["one", "two"].index(key[0]), key[1]))
    assert keys[0] == ("one", 0) and keys[-1] == ("two", 2)
    names = sorted(item.name for item in (tmp_path / "output").iterdir())
    assert names == ["replications.parquet", "timeseries.parquet"]
