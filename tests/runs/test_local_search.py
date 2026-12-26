"""A search experiment on the ``local`` run target (spec 1 "Division of labour" and "How the
``local`` target runs a run"; spec 2 "Simulation-based optimization"; AKS-109): each
candidate evaluation is translated, run and collected in the search's one worker (#821), in its
own subfolder of ``engine/``, and the run has the states and events of any run.
"""

import json
import multiprocessing
import os
import re
import threading
import time
from collections.abc import Iterator
from multiprocessing.connection import Connection
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
import pytest
from dummy_adapters import (
    GROWN_BYTES,
    PROCESSES,
    SEARCH_INPUT,
    SEARCH_OUTPUT,
    STEP_RECORD,
    TERM_IGNORED,
    CollectFailingAdapter,
    DummyAdapter,
    SearchAdapter,
    SearchBreakingAdapter,
    SearchCollectAbortingAdapter,
    SearchCollectStubbornAdapter,
    SearchCollectWaitingAdapter,
    SearchFailingAdapter,
    SearchGrowingAdapter,
    SearchIssueAdapter,
    SearchKeepingAdapter,
    SearchPidAdapter,
    SearchSlowAdapter,
    SearchTermIgnoringAdapter,
    SearchTranslateWaitingAdapter,
    TranslateFailingAdapter,
)
from test_local_target import cancel_in_step, coffee_shop, target, wait_for
from test_search import searching

from ithax.engines.adapter import EngineAdapter
from ithax.runs import targets
from ithax.runs.channel import ChildLink, receive_task, send
from ithax.runs.drive_child import MAX_UNANSWERED, Relay
from ithax.runs.limits import Limits
from ithax.runs.manifest import MANIFEST_KEYS, read_manifest
from ithax.runs.reports import Report, UnreadableReport
from ithax.runs.run_child import HELD_RESULTS
from ithax.runs.targets import LocalRun, LocalTarget
from ithax.strict_json import read_json_object_file
from processes import ABORTED, KILL, kill_quietly, process_ended


def file_bytes(document: dict[str, Any]) -> bytes:
    return json.dumps(document, indent=2).encode("utf-8")


def created(tmp_path: Path, adapter: EngineAdapter, document: dict[str, Any]) -> LocalRun:
    local = LocalTarget(tmp_path / "runs", adapters={adapter.name: adapter})
    return local.create(file_bytes(document), "base")


def log_text(run: LocalRun) -> str:
    return (run.folder / "log.txt").read_text(encoding="utf-8")


def small(**changes: Any) -> dict[str, Any]:
    """`tills` 1 or 2, the baseline 1: two candidates, both confirmed."""
    return searching("bowl", value=1, high=2, **changes)


def test_a_search_has_no_one_time_for_its_replications(tmp_path: Path) -> None:
    """It starts a run for each candidate (#739)."""
    run = created(tmp_path, SearchAdapter(), small())
    run._record_progress(0.0, "")
    run._record_progress(1.0, "")
    assert "replicating" not in run.manifest
    run.cancel()


@pytest.mark.measures_children
def test_a_search_run_writes_the_full_run_folder(tmp_path: Path) -> None:
    run = created(tmp_path, SearchAdapter(), small())
    assert run.state == "queued"
    assert run.execute() == "done"
    manifest = read_manifest(run.folder)
    assert list(manifest) == [*MANIFEST_KEYS, "fidelity", "replications", "optimizer"]
    assert manifest["optimizer"] == {"name": "exhaustive", "version": None}
    assert manifest["state"] == "done" and manifest["fraction"] == 1.0
    assert manifest["experiment_id"] == "base" and manifest["scenario_ids"] == ["default"]
    assert manifest["seed"] == 12345
    folders = sorted(path.name for path in run.engine_folder.iterdir())
    assert folders == ["confirm-000", "confirm-001", "search-000", "search-001"]
    for folder in folders:
        names = sorted(path.name for path in (run.engine_folder / folder).iterdir())
        assert names == [SEARCH_INPUT, SEARCH_OUTPUT]
    summary = json.loads((run.folder / "summary.json").read_text(encoding="utf-8"))
    assert summary["search"]["best"] == {"set": {"tills": 2}}
    assert summary["scenarios"]["default"]["set"] == {"tills": 2}
    # tables/ holds the best candidate's confirmation: 30 replications of two metrics.
    table = pq.read_table(run.folder / "tables" / "replications.parquet")
    assert table.num_rows == 60
    assert set(table.column("scenario").to_pylist()) == {"default"}
    log = log_text(run)
    for line in ("state queued", "state running", "state done"):
        assert line in log
    assert log.count("worker started") == 1
    assert not (run.folder / "worker.lock").exists()


def test_an_optuna_search_records_the_optuna_version(tmp_path: Path) -> None:
    import optuna

    run = created(tmp_path, SearchAdapter(), small(budget=1))
    assert read_manifest(run.folder)["optimizer"] == {
        "name": "optuna",
        "version": optuna.__version__,
    }
    run.cancel()
    assert run.state == "cancelled"


@pytest.mark.measures_children
def test_a_failing_candidate_fails_the_run_with_e190(tmp_path: Path) -> None:
    run = created(tmp_path, SearchFailingAdapter(), searching("bowl", value=1, high=3))
    assert run.execute() == "failed"
    error = read_manifest(run.folder)["error"]
    assert error["code"] == "E190" and "2024" not in error["message"]
    log = log_text(run)
    assert "candidate detail 2024" in log and "run raised in search-002" in log
    assert not (run.folder / "summary.json").exists()
    assert not (run.engine_folder / "confirm-000").exists()


@pytest.mark.measures_children
def test_a_failing_translate_or_collect_in_a_search_is_e190(tmp_path: Path) -> None:
    run = created(tmp_path / "t", TranslateFailingAdapter(), small())
    assert run.execute() == "failed"
    assert read_manifest(run.folder)["error"]["code"] == "E190"
    assert "translate raised in search-000" in log_text(run)
    run = created(tmp_path / "c", CollectFailingAdapter(), small())
    assert run.execute() == "failed"
    assert read_manifest(run.folder)["error"]["code"] == "E190"
    assert "collect raised in search-000" in log_text(run)


@pytest.mark.measures_children
def test_an_error_in_the_search_itself_is_e190(tmp_path: Path) -> None:
    run = created(tmp_path, SearchBreakingAdapter(), small())
    assert run.execute() == "failed"
    assert read_manifest(run.folder)["error"]["code"] == "E190"
    assert "the search raised" in log_text(run) and "search detail 77" in log_text(run)


def test_a_cancel_while_a_candidate_runs_ends_the_search_cancelled(tmp_path: Path) -> None:
    run = created(tmp_path, SearchSlowAdapter(), small())
    thread = threading.Thread(target=run.execute)
    thread.start()
    deadline = time.monotonic() + 60
    while not (run.engine_folder / "search-001" / SEARCH_INPUT).exists():
        assert time.monotonic() < deadline
        time.sleep(0.05)
    run.cancel()
    thread.join(timeout=30)
    assert not thread.is_alive()
    assert run.state == "cancelled"
    assert not (run.folder / "summary.json").exists()
    assert not (run.engine_folder / "confirm-000").exists()
    assert "error" not in read_manifest(run.folder)


@pytest.mark.measures_children
def test_a_cancel_during_a_candidates_translate_does_not_run_it(
    tmp_path: Path,
) -> None:
    run = created(tmp_path, SearchTranslateWaitingAdapter(), small())
    cancel_in_step(run, "search-000", "translate")
    assert run.state == "cancelled"
    assert not (run.engine_folder / "search-000" / SEARCH_OUTPUT).exists()


@pytest.mark.measures_children
def test_a_cancel_during_a_candidates_collect_runs_no_further_candidate(
    tmp_path: Path,
) -> None:
    run = created(tmp_path, SearchCollectWaitingAdapter(), small())
    cancel_in_step(run, "search-000", "collect")
    assert run.state == "cancelled"
    assert sorted(path.name for path in run.engine_folder.iterdir()) == ["search-000"]
    assert not (run.folder / "summary.json").exists()


def test_a_search_has_one_worker_and_reads_no_candidate_here(tmp_path: Path) -> None:
    """#565, #821: every step of every candidate runs in the search's one worker."""
    run = created(tmp_path, SearchPidAdapter(), small())
    assert run.execute() == "done", log_text(run)
    pids = {
        json.loads(record.read_text(encoding="utf-8"))
        for record in run.engine_folder.glob("*/" + STEP_RECORD.format("*"))
    }
    assert len(pids) == 1 and os.getpid() not in pids
    log = log_text(run)
    assert "driver" not in log and log.count("worker started") == 1
    assert f"worker started, process {pids.pop()}" in log


def test_a_candidate_stopped_by_its_model_is_named_in_the_log(tmp_path: Path) -> None:
    """Review of #1038."""
    run = created(tmp_path, SearchIssueAdapter(), searching("bowl", value=1, high=3))
    assert run.execute() == "failed"
    assert read_manifest(run.folder)["error"]["code"] == "E196"
    assert "run stopped in search-002 with E196" in log_text(run)


def test_a_search_finds_the_same_with_any_number_of_workers(tmp_path: Path) -> None:
    """#821, with the product's own engine and its kept processes."""
    model = Path(__file__).resolve().parents[2] / "benchmarks" / "machine_count" / "model.json"
    document = read_json_object_file(model)
    [experiment] = document["experiments"]
    experiment.update({"length": "10 h", "warmup": "0 s", "replications": 3})
    experiment["search"]["budget"] = 3
    found = []
    for workers in (1, 3):
        run = LocalTarget(tmp_path / str(workers), workers=workers).create(
            file_bytes(document), experiment["id"]
        )
        assert run.execute() == "done", log_text(run)
        summary = read_json_object_file(run.folder / "summary.json")
        tables = {path.name: pq.read_table(path) for path in (run.folder / "tables").iterdir()}
        found.append(({k: v for k, v in summary.items() if k != "run_id"}, tables))
    assert found[0] == found[1]


def test_a_search_starts_its_processes_once_and_ends_them(tmp_path: Path) -> None:
    """#821: four candidate evaluations, two replications each, in the same processes."""
    run = created(tmp_path, SearchKeepingAdapter(), small())
    assert run.execute() == "done", log_text(run)
    records = [
        json.loads(path.read_text("utf-8")) for path in run.engine_folder.glob("*/" + PROCESSES)
    ]
    used = {pid for record in records for pid in record}
    assert len(records) == 4 and 1 <= len(used) <= 2
    assert all(process_ended(pid) for pid in used)


def test_a_candidate_whose_collect_aborts_fails_only_its_search(tmp_path: Path) -> None:
    run = created(tmp_path, SearchCollectAbortingAdapter(), small())
    assert run.execute() == "failed"
    assert read_manifest(run.folder)["error"]["code"] == "E190"
    assert f"the worker ended without reporting, exit status {ABORTED}" in log_text(run)
    assert "; the last evaluation was search-001" in log_text(run)
    assert not (run.folder / "summary.json").exists()


@pytest.fixture
def driver() -> Iterator[tuple[ChildLink, Connection]]:
    """A link to a driver, and the driver's end of it, held here."""
    link = ChildLink(multiprocessing.get_context("spawn"))
    theirs, link.theirs = link.theirs, multiprocessing.Pipe()[0]
    link.started()
    yield link, theirs
    theirs.close()
    link.close(5)


@pytest.mark.parametrize("name", ["..", "", "a/b", "nowhere", "/tmp"])
def test_a_driver_can_only_ask_for_a_run_in_the_runs_own_folders(
    tmp_path: Path, driver: tuple[ChildLink, Connection], name: str
) -> None:
    link, theirs = driver
    run = created(tmp_path, SearchAdapter(), small())
    run._driven = True  # as a remote run
    with pytest.raises(UnreadableReport):
        run._serve(name, link)
    assert not theirs.poll(0.1)
    run.cancel()


def test_a_run_that_has_no_driver_answers_no_request(
    tmp_path: Path, driver: tuple[ChildLink, Connection]
) -> None:
    run = target(tmp_path, DummyAdapter()).create(file_bytes(coffee_shop()), "base")
    with pytest.raises(UnreadableReport):
        run._serve("search-000", driver[0])
    run.cancel()


def test_a_driver_that_falls_behind_is_given_no_more_progress(
    driver: tuple[ChildLink, Connection],
) -> None:
    link, theirs = driver
    relay = Relay(link, lambda fraction, message: None)
    for number in range(MAX_UNANSWERED + 50):
        relay.forward(0.5, str(number))
    given = [receive_task(theirs)[2] for _ in range(MAX_UNANSWERED)]
    assert given[-1] == str(MAX_UNANSWERED - 1) and not theirs.poll(0.1)
    theirs.close()
    wait_for(lambda: raises_unreadable(relay))


def raises_unreadable(relay: Relay) -> bool:
    """Whether ``relay`` has seen that its driver ended."""
    try:
        relay.read()
    except UnreadableReport:
        return True
    return False


def test_a_candidate_s_last_progress_is_recorded_while_it_runs(
    driver: tuple[ChildLink, Connection],
) -> None:
    """A driver's answer is read each time round, not with the candidate's next report."""
    link, theirs = driver
    recorded: list[tuple[float, str]] = []
    relay = Relay(link, lambda *report: recorded.append(report))
    relay.forward(0.5, "Half")
    assert receive_task(theirs) == ("progress", 0.5, "Half") and recorded == []
    send(theirs, Report("progress", 0.1, "Search: Half"))

    def read() -> bool:
        relay.read()
        return bool(recorded)

    wait_for(read)
    assert recorded == [(0.1, "Search: Half")]
    relay.forward(0.6, "More")
    send(theirs, Report("finished"))
    wait_for(lambda: raises_unreadable(relay))


def ended_by(run: LocalRun, how: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ends ``run`` by a cancel, its time limit or the service's stop."""
    if how == "limit":
        monkeypatch.setattr(targets, "limit_exceeded", lambda *_, **__: "time")
    elif how == "cancel":
        assert run.cancel()
    else:
        run.interrupt()


STATES = {"cancel": "cancelled", "limit": "failed", "stop": "failed"}
CODES = {"cancel": None, "limit": "E192", "stop": "E191"}


@pytest.mark.parametrize("how", ["cancel", "limit", "stop"])
@pytest.mark.parametrize("while_in", ["run", "collect"])
def test_every_stop_ends_the_worker_and_nothing_is_written_after(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, how: str, while_in: str
) -> None:
    """A worker that ignores the stop, as a candidate runs or in its ``collect``, is killed
    before it can write into the ended run."""
    running = while_in == "run"
    adapter = SearchTermIgnoringAdapter() if running else SearchCollectStubbornAdapter()
    run = target(tmp_path, adapter, cancel_grace_s=0.3, limit_grace_s=0.3, kill_grace_s=0.3).create(
        file_bytes(small()), "base"
    )
    thread = threading.Thread(target=run.execute)
    thread.start()
    begun = "search-001/" + TERM_IGNORED if running else "search-000/step-collect.json"
    wait_for(lambda: (run.engine_folder / begun).exists())
    ended_by(run, how, monkeypatch)
    thread.join(timeout=30)
    assert not thread.is_alive() and run.state == STATES[how]
    manifest = read_manifest(run.folder)
    assert manifest.get("error", {}).get("code") == CODES[how]
    pids = started_processes(run)
    assert len(pids) == 1
    assert all(process_ended(pid) for pid in pids)
    assert ("killed" if os.name == "posix" else "terminated") in log_text(run)
    names = {path.name for path in run.folder.rglob("*")}
    assert not names & {"late", "summary.json", "tables", HELD_RESULTS, "worker.lock"}


@pytest.mark.parametrize("how", ["grows", "dies"])
def test_a_worker_lost_while_a_silent_candidate_runs_ends_the_run_at_once(
    tmp_path: Path, how: str
) -> None:
    """The worker is watched while the candidate runs, not once it has ended: this candidate
    reports nothing, ignores its stop and would run for 30 s (review of #686)."""
    grows = how == "grows"
    adapter = SearchGrowingAdapter() if grows else SearchTermIgnoringAdapter()
    limits = Limits(memory_bytes=GROWN_BYTES if grows else None)
    run = target(tmp_path, adapter, limits=limits, limit_grace_s=0.3, kill_grace_s=0.3).create(
        file_bytes(small()), "base"
    )
    thread = threading.Thread(target=run.execute)
    thread.start()
    wait_for(lambda: (run.engine_folder / "search-001" / TERM_IGNORED).exists())
    begun = time.monotonic()
    if not grows:
        kill_quietly(started_processes(run)[0], KILL)
    thread.join(timeout=60)
    assert not thread.is_alive() and time.monotonic() - begun < 15, log_text(run)
    assert run.state == "failed"
    assert read_manifest(run.folder)["error"]["code"] == ("E192" if grows else "E190")
    assert "; the last evaluation was search-001" in log_text(run)
    said = "memory limit exceeded; stopping" if grows else "worker ended without reporting"
    assert said in log_text(run)
    if grows:  # an ended driver's memory is not one that cannot be read
        assert "cannot be read" not in log_text(run)
    pids = started_processes(run)
    assert len(pids) == 1 and all(process_ended(pid) for pid in pids)
    names = {path.name for path in run.folder.rglob("*")}
    assert not names & {"summary.json", "tables", HELD_RESULTS, "worker.lock"}


def started_processes(run: LocalRun) -> list[int]:
    """The process ids in the run's log."""
    return [int(pid) for pid in re.findall(r"started, process (\d+)", log_text(run))]
