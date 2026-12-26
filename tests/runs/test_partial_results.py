"""What a run stopped by a cancel or its time limit keeps: the results of the replications that
had finished (spec 1 "Cancel" and "E192"; #813)."""

import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
import pytest
from dummy_adapters import (
    DummyAdapter,
    KeepingAdapter,
    KeepingFailsAdapter,
    KeepingNothingAdapter,
    LargeKeepingAdapter,
    SlowAdapter,
    SlowKeepingAdapter,
    SlowResultsAdapter,
    SlowToStopAdapter,
)

from ithax.engines.adapter import EngineAdapter
from ithax.engines.process.adapter import ProcessAdapter
from ithax.runs.limits import Limits
from ithax.runs.manifest import read_manifest
from ithax.runs.run_child import HELD_PARTIAL
from ithax.runs.targets import LocalRun, LocalTarget
from ithax.strict_json import encode_json, read_json_object_file

SHOP = Path(__file__).resolve().parents[2] / "examples" / "coffee_shop.json"


def created(
    tmp_path: Path, adapter: EngineAdapter, replications: int = 2, **options: Any
) -> LocalRun:
    document = read_json_object_file(SHOP)
    document["experiments"][0].update(
        {"length": "5 h", "warmup": "30 min", "replications": replications}
    )
    adapters = {adapter.name: adapter}
    local = LocalTarget(tmp_path / "runs", adapters=adapters, **options)
    return local.create(encode_json(document), "base")


def once_past(least: float, do: Callable[[LocalRun], object]) -> Callable[..., None]:
    """A progress hook that calls ``do`` once a run has reported ``least``."""
    done = threading.Event()

    def hook(run: LocalRun, fraction: float, message: str) -> None:
        if fraction >= least and not done.is_set():
            done.set()
            do(run)

    return hook


def held_nothing(run: LocalRun) -> bool:
    return not (run.folder / HELD_PARTIAL).exists()


def without_results(run: LocalRun) -> bool:
    names = {path.name for path in run.folder.iterdir()}
    return "partial" not in read_manifest(run.folder) and not names & {"summary.json", "tables"}


def test_a_cancelled_process_run_keeps_its_finished_replications(tmp_path: Path) -> None:
    run = created(
        tmp_path,
        ProcessAdapter(),
        replications=2000,
        workers=1,
        on_progress=once_past(0.0005, LocalRun.cancel),
    )
    assert run.execute() == "cancelled"
    manifest = read_manifest(run.folder)
    assert "error" not in manifest and held_nothing(run)
    kept = manifest["partial"]["finished"]
    assert 1 <= kept < 2000 and manifest["partial"]["planned"] == 2000
    summary = read_json_object_file(run.folder / "summary.json")
    assert summary["partial"] == {"finished": {"default": kept}}
    assert summary["fidelity_label"].startswith(f"Standard, stopped early: {kept:,} of 2,000 ")
    assert summary["scenarios"]["default"]["metrics"]["till.utilization"]["n"] == kept
    for name in ("replications", "timeseries"):
        table = pq.read_table(run.folder / "tables" / f"{name}.parquet")
        assert set(table.column("replication").to_pylist()) == set(range(kept))


def test_a_run_over_its_time_limit_keeps_them_and_still_fails(tmp_path: Path) -> None:
    run = created(tmp_path, KeepingAdapter(), limits=Limits(time_s=3), limit_grace_s=20)
    assert run.execute() == "failed"
    manifest = read_manifest(run.folder)
    assert manifest["error"]["code"] == "E192"
    assert manifest["partial"] == {"finished": 1, "planned": 2}
    assert (run.folder / "summary.json").is_file() and held_nothing(run)


@pytest.mark.parametrize("saving_grace_s", [30, 0])
def test_a_worker_that_is_keeping_them_is_given_the_time(
    tmp_path: Path, saving_grace_s: float
) -> None:
    run = created(
        tmp_path,
        SlowKeepingAdapter(),
        cancel_grace_s=1,
        saving_grace_s=saving_grace_s,
        on_progress=once_past(0, LocalRun.cancel),
    )
    assert run.execute() == "cancelled"
    assert without_results(run) == (saving_grace_s == 0)
    assert held_nothing(run)


def test_a_run_stopped_while_its_results_are_worked_out_keeps_them_all(tmp_path: Path) -> None:
    """Review of #1036: with every replication finished, the worker was ended after the grace."""
    run = created(
        tmp_path, SlowResultsAdapter(), cancel_grace_s=1, on_progress=once_past(1, LocalRun.cancel)
    )
    assert run.execute() == "cancelled"
    assert read_manifest(run.folder)["partial"] == {"finished": 2, "planned": 2}
    assert held_nothing(run)


def test_a_time_limit_that_passes_while_a_cancelled_run_keeps_them_does_not_fail_it(
    tmp_path: Path,
) -> None:
    run = created(
        tmp_path,
        SlowResultsAdapter(),
        limits=Limits(time_s=4),
        on_progress=once_past(1, LocalRun.cancel),
    )
    assert run.execute() == "cancelled"
    assert "error" not in read_manifest(run.folder)
    assert read_manifest(run.folder)["partial"] == {"finished": 2, "planned": 2}


def test_a_run_that_ends_by_itself_leaves_no_folder_of_kept_results(tmp_path: Path) -> None:
    run = created(tmp_path, SlowResultsAdapter())
    assert run.execute() == "done"
    assert "partial" not in read_manifest(run.folder) and held_nothing(run)


@pytest.mark.skipif(sys.platform == "darwin", reason="memory cannot be read there")
def test_a_run_that_is_keeping_them_is_held_to_its_memory_limit(tmp_path: Path) -> None:
    """Review of #1036: the memory was not read once the time limit had passed."""
    limits = Limits(time_s=3, memory_bytes=290_000_000)
    run = created(tmp_path, LargeKeepingAdapter(), limits=limits, limit_grace_s=1)
    assert run.execute() == "failed"
    assert read_manifest(run.folder)["error"]["code"] == "E192"
    assert without_results(run) and held_nothing(run)
    assert "while keeping the finished" in (run.folder / "log.txt").read_text("utf-8")


@pytest.mark.parametrize("adapter", [SlowAdapter(), KeepingNothingAdapter()])
def test_a_run_with_none_finished_has_no_results(tmp_path: Path, adapter: DummyAdapter) -> None:
    run = created(tmp_path, adapter, on_progress=once_past(0, LocalRun.cancel))
    assert run.execute() == "cancelled"
    assert without_results(run) and held_nothing(run)


def test_a_run_the_service_stops_keeps_nothing(tmp_path: Path) -> None:
    run = created(tmp_path, KeepingAdapter(), on_progress=once_past(0, LocalRun.interrupt))
    assert run.execute() == "failed"
    assert read_manifest(run.folder)["error"]["code"] == "E191"
    assert without_results(run) and held_nothing(run)


@pytest.mark.parametrize(("adapter", "at"), [(SlowResultsAdapter, 1), (SlowToStopAdapter, 0.5)])
def test_a_time_limit_that_passes_while_the_service_stops_a_run_does_not_name_the_limit(
    tmp_path: Path, adapter: type[DummyAdapter], at: float
) -> None:
    """Reviews of #1036 and #1038: it ended E192 where the service had stopped it, while it
    worked out its results or while its engine still ran."""
    run = created(
        tmp_path,
        adapter(),
        limits=Limits(time_s=4),
        cancel_grace_s=5,
        on_progress=once_past(at, LocalRun.interrupt),
    )
    assert run.execute() == "failed"
    assert read_manifest(run.folder)["error"]["code"] == "E191"
    assert without_results(run) and held_nothing(run)


@pytest.mark.parametrize(
    ("options", "state"),
    [
        ({"on_progress": once_past(0, LocalRun.cancel)}, "cancelled"),
        ({"limits": Limits(time_s=3), "limit_grace_s": 20}, "failed"),
    ],
    ids=["cancel", "time"],
)
def test_a_fault_while_they_are_kept_leaves_no_half_results(
    tmp_path: Path, options: dict[str, Any], state: str
) -> None:
    run = created(tmp_path, KeepingFailsAdapter(), **options)
    assert run.execute() == state
    assert without_results(run) and held_nothing(run)
    assert "keeping what had finished raised" in (run.folder / "log.txt").read_text("utf-8")


def test_results_that_cannot_be_put_in_place_change_nothing_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(folder: Path, name: str) -> None:
        (folder / "tables").mkdir()
        raise OSError("disk full")

    monkeypatch.setattr("ithax.runs.targets.place_results", refuse)
    run = created(tmp_path, KeepingAdapter(), on_progress=once_past(0, LocalRun.cancel))
    assert run.execute() == "cancelled"
    assert without_results(run) and held_nothing(run)
