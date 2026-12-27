"""The ``local`` run target (spec 1 "Run targets" and "Run folder and results"; AKS-103):
the run folder, the manifest, job states, cancel, E172, E190, E191 and E192.

Each test that executes a run starts one spawned worker process (about a second), so the
models are small.
"""

import json
import multiprocessing.context
import os
import socket
import threading
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
import pytest
import simpy
from dummy_adapters import (
    GO_ON,
    GRANDCHILD_RECORD,
    RUN_RECORD,
    STEP_RECORD,
    AtMostTwoAdapter,
    BadTablesAdapter,
    CollectAbortingAdapter,
    CollectFailingAdapter,
    CollectWaitingAdapter,
    CrashingAdapter,
    DummyAdapter,
    FailingAdapter,
    LingeringAdapter,
    OneLookAdapter,
    PidAdapter,
    SerialAdapter,
    SlowAdapter,
    SpawningStubbornAdapter,
    StubbornAdapter,
    TermIgnoringAdapter,
    TimedAdapter,
    TranslateFailingAdapter,
    TranslateWaitingAdapter,
)

import ithax
from deep_folders import DEEP, deep_folder
from ithax.engines.adapter import EngineAdapter
from ithax.files import open_read
from ithax.model.issues import Issue
from ithax.model.streams import generator_info
from ithax.runs import targets
from ithax.runs.channel import ChildLink
from ithax.runs.ids import RUN_ID_PATTERN
from ithax.runs.limits import Limits
from ithax.runs.lock import LOCK_FILE, take_lock
from ithax.runs.manifest import MANIFEST_KEYS, new_manifest, read_manifest, write_manifest
from ithax.runs.reports import UnreadableReport
from ithax.runs.run_child import HELD_RESULTS, RECEIVED_ARCHIVE, RECEIVED_FOLDER
from ithax.runs.run_log import RunLog
from ithax.runs.states import StateError
from ithax.runs.targets import LocalRun, LocalTarget, RunRefused, recover_interrupted
from platforms import posix_only
from processes import ABORTED, process_ended, unreadable_processes

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"

#: The run folder's files once a run is done (spec 1 "Run folder and results").
DONE_FILES = ["engine", "log.txt", "manifest.json", "model.json", "summary.json", "tables"]


def coffee_shop(**changes: Any) -> dict[str, Any]:
    """The coffee shop, shortened to 5 h with 30 min of warm-up and 2 replications."""
    document: dict[str, Any] = json.loads(
        (EXAMPLES / "coffee_shop.json").read_text(encoding="utf-8")
    )
    document["experiments"][0].update({"length": "5 h", "warmup": "30 min", "replications": 2})
    document["experiments"][0].update(changes)
    return document


def file_bytes(document: Mapping[str, Any]) -> bytes:
    # Indented, with a trailing space and no final newline: model.json must keep the
    # file's bytes as they are.
    return (json.dumps(document, indent=3) + " ").encode("utf-8")


def target(tmp_path: Path, adapter: EngineAdapter | None = None, **options: Any) -> LocalTarget:
    adapters = None if adapter is None else {adapter.name: adapter}
    return LocalTarget(tmp_path / "runs", adapters=adapters, **options)


def tree(folder: Path) -> list[str]:
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*"))


def log_text(run: LocalRun) -> str:
    return (run.folder / "log.txt").read_text(encoding="utf-8")


def error_of(run: LocalRun) -> dict[str, Any]:
    error = read_manifest(run.folder)["error"]
    assert isinstance(error, dict)
    return error


# --- a full run ----------------------------------------------------------------------------


@pytest.mark.measures_children
def test_a_run_writes_the_full_run_folder(tmp_path: Path) -> None:
    document = coffee_shop()
    # A normal service time with mean below 2 sd: W202 when the file loads.
    document["components"][1]["params"]["service"] = {
        "dist": "normal",
        "mean": "1.5 min",
        "sd": "1 min",
    }
    model_file = file_bytes(document)
    adapter = DummyAdapter()
    run = target(tmp_path, adapter, client="mcp", project_id="p-1").create(model_file, "base")
    assert RUN_ID_PATTERN.fullmatch(run.run_id)
    assert run.folder == tmp_path / "runs" / run.run_id
    assert run.engine_folder == run.folder / "engine"
    assert str(run.state) == "queued"  # str(): mypy would keep the narrowed state
    assert tree(run.folder) == ["engine", "log.txt", "manifest.json", "model.json", LOCK_FILE]
    queued = read_manifest(run.folder)
    assert queued["state"] == "queued" and queued["started"] is None

    assert run.execute() == "done"
    assert run.state == "done"
    assert sorted(path.name for path in run.folder.iterdir()) == DONE_FILES
    assert (run.folder / "model.json").read_bytes() == model_file
    assert tree(run.folder / "tables") == ["replications.parquet"]

    manifest = read_manifest(run.folder)
    assert manifest == run.manifest
    # No error key on a done run.
    assert list(manifest) == [*MANIFEST_KEYS, "fidelity", "replications"]
    assert (manifest["fidelity"], manifest["replications"]) == ("standard", 2)
    info = generator_info()
    assert manifest["run_id"] == run.run_id
    assert manifest["project_id"] == "p-1"
    assert manifest["experiment_id"] == "base"
    assert manifest["scenario_ids"] == ["default"]
    assert manifest["state"] == "done"
    assert manifest["target"] == "local"
    assert manifest["host"] == socket.gethostname()
    assert manifest["client"] == "mcp"
    assert manifest["engine"] == {"name": "dummy", "version": "9.9.9"}
    assert manifest["generator"] == {"name": info.name, "numpy_version": info.numpy_version}
    assert manifest["product_version"] == ithax.__version__
    assert manifest["format_version"] == "0.1"
    assert manifest["seed"] == 12345
    assert manifest["fraction"] == 1.0
    assert manifest["data_files"] == []
    created, started, ended = manifest["created"], manifest["started"], manifest["ended"]
    assert isinstance(created, str) and isinstance(started, str) and isinstance(ended, str)
    assert created <= started <= ended and ended.endswith("Z")
    assert manifest["run_id"].startswith(created[:4] + created[5:7] + created[8:10] + "T")

    summary = json.loads((run.folder / "summary.json").read_text(encoding="utf-8"))
    assert summary["scenarios"]["default"]["metrics"]["till.utilization"]["mean"] == 0.6
    # The load-time warning comes first (AKS-103, owner to confirm).
    assert [warning["code"] for warning in summary["warnings"]] == ["W202"]

    log = log_text(run)
    for line in ("queued", "running", "done"):
        assert f"state {line}" in log
    assert run.execute() == "done"  # a finished run is not run again


@pytest.mark.parametrize(
    ("adapter", "workers", "at_once"),
    [
        (TimedAdapter(), 1, 1),
        (TimedAdapter(), 4, 4),
        (AtMostTwoAdapter(), 4, 2),
        (SerialAdapter(), 4, None),
    ],
    ids=["one worker", "more workers than runs", "fewer than the workers", "a serial engine"],
)
def test_the_manifest_says_when_the_replications_ran_and_how_many_at_once(
    tmp_path: Path, adapter: DummyAdapter, workers: int, at_once: int | None
) -> None:
    """#739: from the engine's report of 0 to its report of 1."""
    run = target(tmp_path, adapter, workers=workers).create(file_bytes(coffee_shop()), "base")
    assert "replicating" not in read_manifest(run.folder)
    assert run.execute() == "done"
    manifest = read_manifest(run.folder)
    times = manifest["replicating"]
    assert times["at_once"] == at_once
    assert times.get("at_most") == (2 if isinstance(adapter, AtMostTwoAdapter) else None)
    assert manifest["started"] <= times["started"] <= times["ended"] <= manifest["ended"]


def test_only_the_first_report_of_each_end_is_kept(tmp_path: Path) -> None:
    run = target(tmp_path, DummyAdapter()).create(file_bytes(coffee_shop()), "base")
    run._record_progress(1.0, "an engine that reports no start")
    assert "replicating" not in run.manifest
    run._record_progress(0.0, "")
    began = run.manifest["replicating"]
    assert began["ended"] is None
    run._record_progress(0.0, "")
    assert run.manifest["replicating"] == began
    run._record_progress(1.0, "")
    ended = run.manifest["replicating"]
    assert ended == {**began, "ended": ended["ended"]} and ended["ended"] is not None
    run._record_progress(1.0, "")
    assert run.manifest["replicating"] == ended
    run.cancel()


def test_a_run_id_already_used_is_drawn_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    taken = "20261106T000000-AAAAAA"
    (tmp_path / "runs" / taken).mkdir(parents=True)
    ids = iter([taken, taken, "20261106T000000-BBBBBB"])
    monkeypatch.setattr(targets, "new_run_id", lambda moment: next(ids))
    run = target(tmp_path, DummyAdapter()).create(file_bytes(coffee_shop()), "base")
    assert run.run_id == "20261106T000000-BBBBBB"
    assert list((tmp_path / "runs" / taken).iterdir()) == []
    run.cancel()


def test_a_seed_chosen_at_load_is_recorded_in_the_manifest(tmp_path: Path) -> None:
    document = coffee_shop()
    del document["experiments"][0]["seed"]
    model_file = file_bytes(document)
    run = target(tmp_path, DummyAdapter()).create(model_file, "base", seed_source=lambda: 77)
    assert read_manifest(run.folder)["seed"] == 77
    assert (run.folder / "model.json").read_bytes() == model_file  # the file, unchanged
    run.cancel()


def test_a_real_run_with_two_workers_writes_only_inside_engine(tmp_path: Path) -> None:
    model_file = file_bytes(coffee_shop())
    before = tree(tmp_path)
    run = target(tmp_path, workers=2).create(model_file, "base")
    assert run.execute() == "done", log_text(run)
    after = tree(tmp_path)
    prefix = f"runs/{run.run_id}/"
    new = [path for path in after if path not in before]
    outside_engine = [path for path in new if not path.startswith(prefix + "engine/")]
    assert outside_engine == [
        "runs",
        f"runs/{run.run_id}",
        prefix + "engine",
        prefix + "log.txt",
        prefix + "manifest.json",
        prefix + "model.json",
        prefix + "summary.json",
        prefix + "tables",
        prefix + "tables/replications.parquet",
        prefix + "tables/timeseries.parquet",
    ]
    assert tree(run.engine_folder) == [
        "input.json",
        "output",
        "output/replications.parquet",
        "output/timeseries.parquet",
    ]
    manifest = read_manifest(run.folder)
    assert manifest["engine"] == {"name": "simpy", "version": simpy.__version__}
    replications = pq.read_table(run.folder / "tables" / "replications.parquet")
    assert set(replications.column("replication").to_pylist()) == {0, 1}
    summary = json.loads((run.folder / "summary.json").read_text(encoding="utf-8"))
    assert summary["fidelity_label"] == "Standard: 2 replications of 5 h, 95% confidence"


def test_run_runs_in_the_worker_process_and_receives_workers(tmp_path: Path) -> None:
    run = target(tmp_path, DummyAdapter(), workers=3).create(file_bytes(coffee_shop()), "base")
    assert run.execute() == "done"
    record = json.loads((run.engine_folder / RUN_RECORD).read_text(encoding="utf-8"))
    assert record["pid"] != os.getpid()
    assert record["workers"] == 3


def test_translate_run_and_collect_share_one_worker_and_none_runs_here(tmp_path: Path) -> None:
    """#565: an engine's parser and what an engine wrote are never read in the service's
    process, and a plain run starts no process more than before."""
    run = target(tmp_path, PidAdapter()).create(file_bytes(coffee_shop()), "base")
    assert run.execute() == "done"
    ran = json.loads((run.engine_folder / RUN_RECORD).read_text(encoding="utf-8"))["pid"]
    for step in ("translate", "collect"):
        record = run.engine_folder / STEP_RECORD.format(step)
        assert json.loads(record.read_text(encoding="utf-8")) == ran != os.getpid()
    assert log_text(run).count("worker started") == 1


def test_a_collect_that_aborts_fails_only_its_run(tmp_path: Path) -> None:
    """Spec 1's M23h row: a decoder that ends its process in ``collect``."""
    run = target(tmp_path, CollectAbortingAdapter()).create(file_bytes(coffee_shop()), "base")
    assert run.execute() == "failed"
    assert_e190(run, f"the worker ended without reporting, exit status {ABORTED}")
    assert not (run.folder / "summary.json").exists() and not (run.folder / "tables").exists()


@pytest.mark.parametrize("adapter", [TranslateWaitingAdapter, CollectWaitingAdapter])
def test_translate_and_collect_are_under_the_run_s_time_limit(
    tmp_path: Path, adapter: type[DummyAdapter]
) -> None:
    local = target(tmp_path, adapter(), limits=Limits(time_s=4), limit_grace_s=0.2)
    run = local.create(file_bytes(coffee_shop()), "base")
    assert run.execute() == "failed"
    assert error_of(run)["code"] == "E192"
    assert not (run.folder / "summary.json").exists() and not (run.folder / "tables").exists()


@posix_only("Windows keeps the lock file while this process, which stands for the ended one, runs")
@pytest.mark.parametrize("stopped_after", ["tables", "summary.json"])
def test_a_service_that_ends_between_placing_the_results_leaves_no_finished_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stopped_after: str
) -> None:
    """Spec 1 "Finishing order": tables, then ``summary.json``, then the final manifest. A
    service that ends after either rename leaves a run E191 marks as failed."""

    class Ended(BaseException):
        """The process ends here: nothing after it runs."""

    replace = os.replace
    placed: list[str] = []

    def ends_after(source: Any, place: Any) -> None:
        replace(source, place)
        if Path(place).parent == run.folder and Path(place).name in ("tables", "summary.json"):
            placed.append(Path(place).name)
            if placed[-1] == stopped_after:
                raise Ended

    run = target(tmp_path, DummyAdapter()).create(file_bytes(coffee_shop()), "base")
    monkeypatch.setattr(os, "replace", ends_after)
    with pytest.raises(Ended):
        run.execute()
    monkeypatch.undo()
    assert placed == ["tables", "summary.json"][: len(placed)]
    assert read_manifest(run.folder)["state"] == "running"
    (run.folder / LOCK_FILE).unlink()  # the system releases an ended process's lock
    (run.folder / HELD_RESULTS).mkdir()  # what a process that ends cannot tidy
    assert recover_interrupted(tmp_path / "runs") == [run.run_id]
    assert error_of(run)["code"] == "E191"
    assert not (run.folder / HELD_RESULTS).exists()


# --- refused before a run exists ---------------------------------------------------------


def refused(tmp_path: Path, document: Any, adapter: EngineAdapter | None = None) -> RunRefused:
    with pytest.raises(RunRefused) as caught:
        target(tmp_path, adapter or DummyAdapter()).create(file_bytes(document), "base")
    assert not (tmp_path / "runs").exists() or list((tmp_path / "runs").iterdir()) == []
    return caught.value


@pytest.mark.parametrize("where", ["remote", "cluster"])
def test_remote_and_cluster_are_refused_with_e172_and_no_folder(tmp_path: Path, where: str) -> None:
    document = coffee_shop()
    document["run"]["target"] = where
    refusal = refused(tmp_path, document)
    [issue] = refusal.issues
    assert issue.code == "E172" and issue.severity == "error"
    assert issue.path == "/run/target" and issue.component is None
    assert f"'{where}'" in issue.message
    # M22 (#434): 'remote' runs once a remote host is configured; 'cluster' not yet.
    if where == "remote":
        assert "not configured" in issue.message and "restart" in issue.hint
    else:
        assert "not available on this build" in issue.message
    assert "E172" in str(refusal)


def test_a_target_that_is_not_text_is_refused_with_e172(tmp_path: Path) -> None:
    document = coffee_shop()
    document["run"]["target"] = 3
    [issue] = refused(tmp_path, document).issues
    assert issue.code == "E172" and "3" in issue.message


def test_a_file_with_errors_is_refused_with_its_issues(tmp_path: Path) -> None:
    document = coffee_shop()
    document["components"][1]["type"] = "nonsense"
    refusal = refused(tmp_path, document)
    assert "E120" in [issue.code for issue in refusal.issues]


def test_validate_errors_and_e173_are_refused(tmp_path: Path) -> None:
    adapter = DummyAdapter()
    adapter.issues = [Issue("E300", None, "", "The engine refuses this.", "Change it.")]
    assert [issue.code for issue in refused(tmp_path, coffee_shop(), adapter).issues] == ["E300"]
    document = coffee_shop()
    document["run"]["fidelity"] = "high"
    assert [issue.code for issue in refused(tmp_path, document).issues] == ["E173"]


def test_no_single_engine_is_refused_with_e102(tmp_path: Path) -> None:
    document = coffee_shop()
    document["run"]["engine"] = "missing"
    assert "E102" in [issue.code for issue in refused(tmp_path, document).issues]


def test_what_cannot_run_raises(tmp_path: Path) -> None:
    local = target(tmp_path, DummyAdapter())
    with pytest.raises(ValueError, match="no experiment 'other'"):
        local.create(file_bytes(coffee_shop()), "other")
    # A process model is run for one of its experiments (AKS-108).
    with pytest.raises(ValueError, match="none was given"):
        local.create(file_bytes(coffee_shop()))
    assert not (tmp_path / "runs").exists() or list((tmp_path / "runs").iterdir()) == []


# --- cancel --------------------------------------------------------------------------------


def test_cancelling_a_queued_run_never_starts_it(tmp_path: Path) -> None:
    adapter = DummyAdapter()
    run = target(tmp_path, adapter).create(file_bytes(coffee_shop()), "base")
    run.cancel()
    assert run.state == "cancelled"
    manifest = read_manifest(run.folder)
    assert manifest["state"] == "cancelled" and manifest["started"] is None
    assert isinstance(manifest["ended"], str)
    assert run.execute() == "cancelled"
    assert [name for name, _ in adapter.calls if name in ("translate", "collect")] == []
    assert list(run.engine_folder.iterdir()) == []
    assert not (run.folder / LOCK_FILE).exists()
    run.cancel()  # cancelling a finished run does nothing
    assert run.state == "cancelled"


@pytest.mark.measures_children
def test_cancel_during_translate_never_calls_run(tmp_path: Path) -> None:
    run = target(tmp_path, TranslateWaitingAdapter()).create(file_bytes(coffee_shop()), "base")
    cancel_in_step(run, "", "translate")
    assert run.state == "cancelled"
    assert not (run.engine_folder / RUN_RECORD).exists()
    assert not (run.engine_folder / STEP_RECORD.format("collect")).exists()


def execute_in_thread(run: LocalRun) -> threading.Thread:
    thread = threading.Thread(target=run.execute)
    thread.start()
    return thread


def wait_for(condition: Any, timeout: float = 60.0) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.02)


def cancel_at(monkeypatch: pytest.MonkeyPatch, run: LocalRun, line: str) -> None:
    """Cancels ``run`` just after it logs a line that starts with ``line``."""
    original = run.log

    def log(text: str) -> None:
        original(text)
        if text.startswith(line):
            assert run.cancel()

    monkeypatch.setattr(run, "log", log)


def cancel_in_step(run: LocalRun, workdir: str, step: str) -> None:
    """Executes ``run`` and cancels it while its worker waits in ``step`` in the ``workdir``
    of ``engine/``, then lets the step go on; returns once the run has ended."""
    thread = execute_in_thread(run)
    folder = run.engine_folder / workdir
    wait_for(lambda: (folder / STEP_RECORD.format(step)).exists())
    assert run.cancel()
    (folder / GO_ON).touch()
    thread.join(timeout=30)
    assert not thread.is_alive()


def test_cancel_has_reached_a_running_adapter_when_it_returns(tmp_path: Path) -> None:
    """The adapter looks at the token once, after ``cancel`` has returned, and must find it
    set; it then ends by itself, not by the stop after the grace. A time limit on the cancel
    measured the machine's load instead: 0.2 s alone, 2.5 s to 3.3 s with ten busy processes
    on its core (#637)."""
    no_stop = 3600.0  # a grace that does not end within the test
    local = target(tmp_path, OneLookAdapter(), cancel_grace_s=no_stop)
    run = local.create(file_bytes(coffee_shop()), "base")
    thread = execute_in_thread(run)
    wait_for(lambda: (run.engine_folder / RUN_RECORD).exists())  # run() has started
    wait_for(lambda: read_manifest(run.folder)["fraction"] == 0.25)  # progress written
    assert run.cancel()
    (run.engine_folder / GO_ON).touch()
    thread.join(timeout=30)
    assert not thread.is_alive()
    assert run.state == "cancelled", log_text(run)
    assert "worker ended, exit status 0" in log_text(run)
    assert "terminated" not in log_text(run)
    manifest = read_manifest(run.folder)
    assert manifest["state"] == "cancelled" and manifest["fraction"] == 0.25
    assert "error" not in manifest
    assert not (run.folder / "summary.json").exists()
    assert not (run.folder / LOCK_FILE).exists()


def test_a_worker_that_ignores_cancel_is_terminated(tmp_path: Path) -> None:
    local = target(tmp_path, StubbornAdapter(), cancel_grace_s=0.2)
    run = local.create(file_bytes(coffee_shop()), "base")
    thread = execute_in_thread(run)
    wait_for(lambda: (run.engine_folder / RUN_RECORD).exists())
    run.cancel()
    thread.join(timeout=30)
    assert run.state == "cancelled"
    assert "terminated" in log_text(run)


def test_cancelling_again_does_not_postpone_the_forced_stop(tmp_path: Path) -> None:
    # Codex review of PR #24: the grace counts from the first cancel, not the latest.
    local = target(tmp_path, StubbornAdapter(), cancel_grace_s=0.5)
    run = local.create(file_bytes(coffee_shop()), "base")
    thread = execute_in_thread(run)
    wait_for(lambda: (run.engine_folder / RUN_RECORD).exists())
    # The bound is set from the cap, not from the grace: if a repeat postponed the forced
    # stop, cancels 0.1 s apart (closer than the 0.5 s grace) would keep the worker alive
    # until the loop's 30 s cap. A correct stop takes the grace and the stop, about 0.6 s
    # alone and 4.9 s seen on a loaded CI runner (PR 214, run 43772603520), so 10 s leaves
    # that margin twice over and still fails the bug by 20 s.
    first = time.monotonic()
    while thread.is_alive() and time.monotonic() - first < 30:
        run.cancel()
        thread.join(timeout=0.1)
    assert not thread.is_alive()
    assert time.monotonic() - first < 10
    assert run.state == "cancelled"


@posix_only("no process outlives a terminate on Windows")
def test_a_worker_that_ignores_terminate_is_killed(tmp_path: Path) -> None:
    # Codex review of PR #24: terminate() is SIGTERM on POSIX, which a worker may ignore.
    local = target(tmp_path, TermIgnoringAdapter(), cancel_grace_s=0.2, kill_grace_s=0.2)
    run = local.create(file_bytes(coffee_shop()), "base")
    thread = execute_in_thread(run)
    wait_for(lambda: read_manifest(run.folder)["fraction"] == 0.1)  # SIGTERM now ignored
    cancelled_at = time.monotonic()
    run.cancel()
    thread.join(timeout=30)
    assert not thread.is_alive()
    assert time.monotonic() - cancelled_at < 5
    assert run.state == "cancelled"
    assert "killed" in log_text(run)


@pytest.mark.measures_children
def test_cancel_during_collect_ends_cancelled_without_results(tmp_path: Path) -> None:
    # Codex review of PR #24: a cancel accepted while collecting must not end as done.
    run = target(tmp_path, CollectWaitingAdapter()).create(file_bytes(coffee_shop()), "base")
    cancel_in_step(run, "", "collect")
    assert run.state == "cancelled"
    assert read_manifest(run.folder)["state"] == "cancelled"
    assert not (run.folder / "summary.json").exists()
    assert not (run.folder / "tables").exists()


@pytest.mark.parametrize("ending", ["cancelled", "failed"])
def test_no_results_are_held_once_a_run_is_final(tmp_path: Path, ending: str) -> None:
    """Review of #680, P2-2: a service killed just after the run became final left them."""
    held: list[bool] = []

    def note(run: LocalRun, state: str) -> None:
        if state == ending:
            held.append((run.folder / HELD_RESULTS).exists())

    local = target(tmp_path, CollectWaitingAdapter(), on_state=note)
    if ending == "failed":
        local.limits = Limits(time_s=3)
        local.limit_grace_s = 0.2
    run = local.create(file_bytes(coffee_shop()), "base")
    (run.folder / HELD_RESULTS).mkdir()
    if ending == "cancelled":
        cancel_in_step(run, "", "collect")
    else:
        run.execute()
    assert run.state == ending and held == [False]


def test_a_restart_removes_results_left_in_a_final_run(tmp_path: Path) -> None:
    """The same finding: the worker outlived the service and the first restart."""
    run = target(tmp_path, DummyAdapter()).create(file_bytes(coffee_shop()), "base")
    run.cancel()
    (run.folder / HELD_RESULTS).mkdir()
    assert recover_interrupted(tmp_path / "runs") == []
    assert not (run.folder / HELD_RESULTS).exists() and run.state == "cancelled"


def test_terminating_a_worker_also_ends_the_processes_it_started(tmp_path: Path) -> None:
    # Codex review of PR #24: a forced stop must not leave the worker's children running.
    local = target(tmp_path, SpawningStubbornAdapter(), cancel_grace_s=0.2)
    run = local.create(file_bytes(coffee_shop()), "base")
    thread = execute_in_thread(run)
    wait_for(lambda: (run.engine_folder / GRANDCHILD_RECORD).exists())
    # Windows refuses a file for the moment its rename takes; ``open_read`` waits that out.
    with open_read(run.engine_folder / GRANDCHILD_RECORD) as record:
        grandchild = json.load(record)
    assert not process_ended(grandchild)
    run.cancel()
    thread.join(timeout=30)
    assert run.state == "cancelled"
    wait_for(lambda: process_ended(grandchild), timeout=5)


def test_a_worker_that_lingers_after_its_report_is_still_limited(tmp_path: Path) -> None:
    # Codex review of PR #24: the pipe closing does not mean the worker has ended.
    local = target(
        tmp_path,
        LingeringAdapter(),
        # Long enough for the worker to start, translate and report before the limit.
        limits=Limits(time_s=2.0, memory_bytes=None),
        limit_grace_s=0.2,
    )
    run = local.create(file_bytes(coffee_shop()), "base")
    started = time.monotonic()
    assert run.execute() == "failed"
    assert time.monotonic() - started < 10
    assert error_of(run)["code"] == "E192"
    assert "terminated" in log_text(run)


# --- E190 ----------------------------------------------------------------------------------


def assert_e190(run: LocalRun, detail: str) -> None:
    assert run.state == "failed"
    error = error_of(run)
    assert error["code"] == "E190" and error["severity"] == "error"
    assert error["path"] == "" and error["component"] is None
    assert "'dummy'" in error["message"]
    assert detail not in error["message"] and detail not in error["hint"]
    assert "log.txt" in error["hint"]
    assert detail in log_text(run)
    assert not (run.folder / "summary.json").exists()


def test_an_installed_engine_that_does_not_import_fails_its_run_with_e190(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#658: discovery no longer finds it, so the run says so and the service goes on."""
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "simpy.py").write_text("raise ImportError('a broken SimPy')\n", encoding="utf-8")
    monkeypatch.syspath_prepend(broken)  # a spawned worker takes over this path
    run = target(tmp_path).create(file_bytes(coffee_shop()), "base")
    assert run.execute() == "failed"
    error = error_of(run)
    assert error["code"] == "E190" and "'simpy'" in error["message"]
    assert "a broken SimPy" in log_text(run)


@pytest.mark.measures_children
def test_an_adapter_error_in_run_is_e190_with_the_traceback_in_the_log(tmp_path: Path) -> None:
    run = target(tmp_path, FailingAdapter()).create(file_bytes(coffee_shop()), "base")
    assert run.execute() == "failed"
    assert_e190(run, "secret engine detail 4711")
    assert "Traceback" in log_text(run)


@pytest.mark.measures_children
def test_a_zero_time_loop_fails_the_run_with_e196_not_e190(tmp_path: Path) -> None:
    """#74: items circling blocks that take no time stop the run with the engine's own
    issue, E196, carried from the replication's worker as a ``RunIssue``."""
    document = coffee_shop()
    document["parameters"] = {}
    document["components"] = [
        {
            "id": "arrivals",
            "type": "source",
            "params": {
                "interarrival": {"dist": "constant", "value": "1 min"},
                "max_items": 1,
            },
        },
        {
            "id": "loop",
            "type": "branch",
            "params": {
                "routes": ["again", "done"],
                "rule": "probability",
                "weights": {"again": 1, "done": 0},
            },
        },
        {"id": "exit", "type": "sink", "params": {}},
    ]
    document["connections"] = [
        {"from": "arrivals.out", "to": "loop.in"},
        {"from": "loop.again", "to": "loop.in"},
        {"from": "loop.done", "to": "exit.in"},
    ]
    for key in ("objectives", "constraints"):
        document.pop(key, None)
    run = target(tmp_path).create(file_bytes(document), "base")
    assert run.execute() == "failed"
    error = error_of(run)
    assert error["code"] == "E196" and error["severity"] == "error"
    assert "without time passing" in error["message"]
    assert "run stopped with E196" in log_text(run)
    assert not (run.folder / "summary.json").exists()


def test_a_worker_that_ends_without_reporting_is_e190(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(targets, "process_tree_memory", lambda pid: None)
    run = target(tmp_path, CrashingAdapter()).create(file_bytes(coffee_shop()), "base")
    assert run.execute() == "failed"
    assert_e190(run, "exit status 7")
    assert "memory limit is not enforced" in log_text(run)


def test_a_report_that_cannot_be_read_stops_the_worker_and_is_e190(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(link: object, timeout_s: float) -> None:
        raise UnreadableReport("report detail 616")

    monkeypatch.setattr(ChildLink, "take", refuse)
    run = target(tmp_path, SlowAdapter()).create(file_bytes(coffee_shop()), "base")
    assert run.execute() == "failed"
    assert_e190(run, "report detail 616")
    assert not (run.folder / LOCK_FILE).exists()


def test_a_worker_that_cannot_start_is_e190_and_the_run_ends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Codex review of PR #24: a failed process start must not leave the run "running".
    def refuse(self: object) -> None:
        raise OSError(11, "Resource temporarily unavailable 31337")

    monkeypatch.setattr(multiprocessing.context.SpawnProcess, "start", refuse)
    run = target(tmp_path, DummyAdapter()).create(file_bytes(coffee_shop()), "base")
    assert run.execute() == "failed"
    assert_e190(run, "31337")
    assert "could not be started" in log_text(run)
    assert not (run.folder / LOCK_FILE).exists()


def test_translate_and_collect_errors_are_e190(tmp_path: Path) -> None:
    run = target(tmp_path, TranslateFailingAdapter()).create(file_bytes(coffee_shop()), "base")
    assert run.execute() == "failed"
    assert_e190(run, "translate detail 815")
    run = target(tmp_path, CollectFailingAdapter()).create(file_bytes(coffee_shop()), "base")
    assert run.execute() == "failed"
    assert_e190(run, "collect detail 42")
    run = target(tmp_path, BadTablesAdapter()).create(file_bytes(coffee_shop()), "base")
    assert run.execute() == "failed"
    assert_e190(run, "bad_table")
    assert not (run.folder / "tables").exists()


# --- E192 ----------------------------------------------------------------------------------


def test_exceeding_the_time_limit_is_e192(tmp_path: Path) -> None:
    local = target(tmp_path, SlowAdapter(), limits=Limits(time_s=0.3, memory_bytes=None))
    run = local.create(file_bytes(coffee_shop()), "base")
    started = time.monotonic()
    assert run.execute() == "failed"
    assert time.monotonic() - started < 10
    error = error_of(run)
    assert error["code"] == "E192" and "time limit of 0.3 s" in error["message"]
    assert "memory limit is not enforced" in log_text(run)


def test_exceeding_the_memory_limit_is_e192(tmp_path: Path) -> None:
    # One byte: any process exceeds it, so the first reading fires (Linux, with /proc).
    local = target(tmp_path, StubbornAdapter(), limits=Limits(memory_bytes=1), limit_grace_s=0.2)
    run = local.create(file_bytes(coffee_shop()), "base")
    assert run.execute() == "failed"
    error = error_of(run)
    assert error["code"] == "E192" and "memory limit of 1 B" in error["message"]
    assert "terminated" in log_text(run)


def test_limits_are_written_in_plain_units() -> None:
    assert targets.describe_seconds(600.0) == "10 min"
    assert targets.describe_seconds(0.3) == "0.3 s"
    assert targets.describe_bytes(8 * 2**30) == "8 GiB"
    assert targets.describe_bytes(1536 * 2**20) == "1.5 GiB"
    assert targets.describe_bytes(5 * 2**20) == "5 MiB"
    assert targets.describe_bytes(1) == "1 B"


# --- state moves ---------------------------------------------------------------------------


def test_a_run_refuses_moves_outside_the_allowed_ones(tmp_path: Path) -> None:
    run = target(tmp_path, DummyAdapter()).create(file_bytes(coffee_shop()), "base")
    with pytest.raises(StateError):
        run.move("done")
    run.cancel()
    with pytest.raises(StateError):
        run.move("running")
    assert read_manifest(run.folder)["state"] == "cancelled"


# --- E191 ----------------------------------------------------------------------------------


def orphan(runs: Path, run_id: str, state: str, *, locked: bool = False) -> Path:
    """A run folder as a service that stopped would have left it."""
    folder = runs / run_id
    (folder / "engine").mkdir(parents=True)
    manifest = new_manifest(
        run_id=run_id,
        project_id=None,
        experiment_id="base",
        scenario_ids=("default",),
        created=targets.now(),
        host="here",
        client="script",
        engine_name="simpy",
        engine_version="0.0.0",
        format_version="0.1",
        seed=1,
    )
    manifest["state"] = state
    write_manifest(folder, manifest)
    (folder / LOCK_FILE).write_text("12345", encoding="ascii")
    return folder


def test_recovery_fails_runs_whose_process_is_gone_with_e191(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    running = orphan(runs, "20261106T000001-AAAAAA", "running")
    queued = orphan(runs, "20261106T000002-AAAAAA", "queued")
    no_lock = orphan(runs, "20261106T000003-AAAAAA", "running")
    (no_lock / LOCK_FILE).unlink()
    done = orphan(runs, "20261106T000004-AAAAAA", "done")
    live = target(tmp_path, DummyAdapter()).create(file_bytes(coffee_shop()), "base")
    held = orphan(runs, "20261106T000005-AAAAAA", "running")
    lock = take_lock(held / LOCK_FILE, create=False)
    (runs / "notes.txt").write_text("not a run", encoding="utf-8")
    (runs / "20261106T000006-AAAAAA").mkdir()  # no manifest

    marked = recover_interrupted(runs)
    assert marked == [
        "20261106T000001-AAAAAA",
        "20261106T000002-AAAAAA",
        "20261106T000003-AAAAAA",
    ]
    for folder in (running, queued, no_lock):
        manifest = read_manifest(folder)
        assert manifest["state"] == "failed"
        assert isinstance(manifest["ended"], str)
        error = manifest["error"]
        assert isinstance(error, dict) and error["code"] == "E191"
        assert error["path"] == "" and "restart" in error["message"]
        assert not (folder / LOCK_FILE).exists()
        assert "E191" in (folder / "log.txt").read_text(encoding="utf-8")
    assert read_manifest(done)["state"] == "done"
    assert read_manifest(live.folder)["state"] == "queued"
    assert read_manifest(held)["state"] == "running"
    lock.release()
    live.cancel()
    assert recover_interrupted(runs) == ["20261106T000005-AAAAAA"]
    assert recover_interrupted(tmp_path / "nothing") == []


@pytest.mark.parametrize("state", ["running", "cancelled"])
def test_a_start_removes_what_an_ended_service_left_of_a_runs_results(
    tmp_path: Path, state: str
) -> None:
    """Killed while a remote host's results came in, the service leaves up to 4 GiB of them
    (review of #721); at the next start nothing of them stays, whatever the run's state."""
    folder = orphan(tmp_path, "20261106T000001-AAAAAA", state)
    kept = {path.name for path in folder.iterdir()} - {LOCK_FILE}
    for name in (HELD_RESULTS, RECEIVED_FOLDER):
        (folder / name / "engine").mkdir(parents=True)
        (folder / name / "engine" / "part.txt").write_text("part", encoding="utf-8")
    (folder / RECEIVED_ARCHIVE).write_bytes(b"part")
    deep_folder(folder / RECEIVED_FOLDER / "deep", DEEP)  # more than ``rmtree`` takes on 3.12
    recover_interrupted(tmp_path)
    left = {path.name for path in folder.iterdir()} - {LOCK_FILE, "log.txt"}
    assert left == kept - {"log.txt"}


def test_leftovers_that_cannot_be_removed_do_not_stop_a_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #721: the run is failed all the same, and the runs after it are looked at."""

    unlink = os.unlink

    def refused(path: Any, **where: Any) -> None:
        if Path(path).name in (RECEIVED_ARCHIVE, LOCK_FILE, "in", RECEIVED_FOLDER):
            raise PermissionError
        unlink(path, **where)

    names = [f"20261106T00000{n}-AAAAAA" for n in range(2)]
    for name in names:
        folder = orphan(tmp_path, name, "running")
        (folder / RECEIVED_FOLDER / "in").mkdir(parents=True)
        (folder / RECEIVED_ARCHIVE).write_bytes(b"part")
    for call in ("unlink", "rmdir"):
        monkeypatch.setattr(os, call, refused)
    assert recover_interrupted(tmp_path) == names
    assert all((tmp_path / name / RECEIVED_FOLDER).is_dir() for name in names)
    assert all((tmp_path / name / LOCK_FILE).is_file() for name in names)


class _UnkillableWorker:
    """A worker that never ends, as a process in uninterruptible sleep would not; the pid
    is one no process has, so nothing real is signalled."""

    def __init__(self) -> None:
        self.joins: list[float | None] = []
        self.signals: list[str] = []

    def join(self, timeout: float | None = None) -> None:
        self.joins.append(timeout)

    def is_alive(self) -> bool:
        return True

    def terminate(self) -> None:
        self.signals.append("terminate")

    def kill(self) -> None:
        self.signals.append("kill")


def test_stopping_a_worker_that_outlives_sigkill_still_ends_in_time(tmp_path: Path) -> None:
    """Every wait on the worker has a time limit (P22, #247), even after SIGKILL."""
    run = target(tmp_path, DummyAdapter(), kill_grace_s=0.01).create(
        file_bytes(coffee_shop()), "base"
    )
    worker = _UnkillableWorker()
    run._stop(worker, 2**22 + 12345, 0.01)  # type: ignore[arg-type]
    assert worker.signals == ["terminate", "kill"]
    assert worker.joins == [0.01, 0.01, 0.01] and None not in worker.joins
    assert "did not end even when killed" in log_text(run)
    run.cancel()


@posix_only("Windows ends a worker's job, and reads no process")
def test_a_worker_is_stopped_when_what_it_started_cannot_be_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Second review of #686: an error on the way to a kill must not stand in for the kill;
    third: the log says that something may be left."""
    unreadable_processes(monkeypatch)
    run = target(tmp_path, DummyAdapter(), kill_grace_s=0.01).create(
        file_bytes(coffee_shop()), "base"
    )
    worker = _UnkillableWorker()
    run._stop(worker, os.getpid(), 0.01)  # type: ignore[arg-type]
    assert worker.signals == ["terminate", "kill"]
    assert "not every process the worker started could be read" in log_text(run)
    run.cancel()


def test_what_a_worker_started_is_looked_for_again_when_it_cannot_be_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Third review of #686: a process in a session of its own is out of the group's reach, so
    a look that could not read it is not the last."""
    run = target(tmp_path, DummyAdapter(), kill_grace_s=30.0).create(
        file_bytes(coffee_shop()), "base"
    )
    looks = iter([([], False), ([7], False), ([8], True)])
    monkeypatch.setattr(targets, "descendant_ids", lambda pid: next(looks))
    assert run._started_by(_UnkillableWorker(), 1) == {7, 8}  # type: ignore[arg-type]
    assert "could be read" not in log_text(run)
    run.cancel()


def test_a_cancel_after_the_worker_has_ended_does_not_hide_its_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whether the run failed is decided before the log says that the worker ended."""
    run = target(tmp_path, CrashingAdapter()).create(file_bytes(coffee_shop()), "base")
    cancel_at(monkeypatch, run, "worker ended")
    assert run.execute() == "failed"
    assert error_of(run)["code"] == "E190"


def test_a_step_that_raises_as_a_worker_starts_leaves_no_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whatever runs after the worker's start runs under its owner (second review of #686)."""
    run = target(tmp_path, SlowAdapter()).create(file_bytes(coffee_shop()), "base")
    original = run.log
    started: list[int] = []

    def log(text: str) -> None:
        if text.startswith("worker started"):
            started.append(int(text.rsplit(" ", 1)[1]))
            raise RuntimeError("injected")
        original(text)

    monkeypatch.setattr(run, "log", log)
    assert run.execute() == "failed"
    assert process_ended(started[0])


def test_log_lines_that_could_not_be_written_are_counted_in_the_next(tmp_path: Path) -> None:
    run = target(tmp_path, DummyAdapter()).create(file_bytes(coffee_shop()), "base")
    log = run.folder / "log.txt"
    log.rename(run.folder / "kept.txt")
    log.mkdir()  # opening it fails
    run.log("lost")
    run.log("lost too")
    log.rmdir()
    (run.folder / "kept.txt").rename(log)
    run.log("written")
    run.log("and again")
    lines = [line.split(" ", 1)[1] for line in log_text(run).splitlines()]
    assert lines[-3:] == ["2 earlier line(s) could not be written here", "written", "and again"]
    run.cancel()


def test_a_line_lost_while_another_is_written_is_counted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Third review of #686: ``cancel`` logs from another thread than the run's. The main
    thread's write is held until the other's has failed, or cannot start (the log's lock)."""
    log = RunLog(tmp_path)
    failed = threading.Event()
    original = Path.open

    def opened(path: Path, *arguments: Any, **options: Any) -> Any:
        if threading.current_thread() is other:
            raise OSError("no space left")
        other.start()
        failed.wait(0.5)
        return original(path, *arguments, **options)

    def lose() -> None:
        log.write(targets.now(), "lost")
        failed.set()

    other = threading.Thread(target=lose)
    with monkeypatch.context() as patched:
        patched.setattr(Path, "open", opened)
        log.write(targets.now(), "written")
        other.join(10)
    log.write(targets.now(), "after")
    assert "1 earlier line(s)" in (tmp_path / "log.txt").read_text(encoding="utf-8")


@pytest.mark.skipif(not Path("/dev/full").exists(), reason="needs /dev/full")
def test_recovery_goes_on_when_a_run_s_log_cannot_be_written(tmp_path: Path) -> None:
    """Third review of #686: the run's lock goes, and the runs after it are recovered."""
    first = orphan(tmp_path, "20261106T000001-AAAAAA", "running")
    second = orphan(tmp_path, "20261106T000002-AAAAAA", "queued")
    (first / "log.txt").symlink_to("/dev/full")
    assert recover_interrupted(tmp_path) == [first.name, second.name]
    assert not (first / LOCK_FILE).exists()
