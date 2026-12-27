"""The worker of a plain local run (#565): what it is given, and what its start costs."""

import multiprocessing
import subprocess
import sys
from collections.abc import Callable
from dataclasses import replace
from multiprocessing.connection import Connection
from multiprocessing.reduction import ForkingPickler
from pathlib import Path

import pytest
from dummy_adapters import DummyAdapter
from scipy.stats import t

from ithax.engines.adapter import CancelToken, Progress
from ithax.files import atomic_write
from ithax.model.loading import load_text
from ithax.runs.drive_child import _Driver
from ithax.runs.reports import Report, decode
from ithax.runs.run_child import (
    HELD_RESULTS,
    RunTask,
    Steps,
    _run,
    _run_task,
    discard_results,
    place_results,
    run_main,
)
from ithax.runs.statistics import t_quantile

ROOT = Path(__file__).resolve().parents[2]
MODELS = sorted((ROOT / "examples").rglob("*.json")) + sorted(
    (ROOT / "tests" / "compat" / "models").rglob("*.json")
)


def test_every_model_arrives_in_the_worker_as_it_was_sent() -> None:
    """The worker is given the loaded model, whose mappings Python does not pickle itself."""
    compared = 0
    for path in MODELS:
        model = load_text(path.read_bytes(), seed_source=lambda: 7).model
        if model is not None:
            compared += 1
            assert ForkingPickler.loads(ForkingPickler.dumps(model)) == model, path
    assert compared > 50


@pytest.mark.parametrize("confidence", [0.5, 0.8, 0.9, 0.95, 0.975, 0.99, 0.999])
def test_the_t_quantile_is_scipy_stats_value_bit_for_bit(confidence: float) -> None:
    for n in [*range(2, 200), 1_000, 10_000, 1_000_000]:
        expected = float(t.ppf(1 - (1 - confidence) / 2, n - 1))
        assert t_quantile(confidence, n).hex() == expected.hex(), n


def test_the_worker_does_not_import_what_only_the_service_or_a_fit_needs() -> None:
    """Every run pays for its worker's imports: ``scipy.stats`` is 0.4 s of them (#658)."""
    code = (
        "import sys, ithax.runs.run_child\n"
        "print([m for m in ('scipy.stats', 'optuna', 'pymoo', 'fastapi') if m in sys.modules])"
    )
    found = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert found.stdout.strip() == "[]"


def test_a_run_without_tables_places_its_summary_alone(tmp_path: Path) -> None:
    held = tmp_path / HELD_RESULTS
    held.mkdir()
    (held / "summary.json").write_text("{}", encoding="utf-8")
    place_results(tmp_path)
    assert [path.name for path in tmp_path.iterdir()] == ["summary.json"]
    discard_results(tmp_path)  # nothing held: nothing to do


class _Token:
    """Reads as set from the ``n``th look on."""

    def __init__(self, looks: int) -> None:
        self.looks = looks

    def is_set(self) -> bool:
        self.looks -= 1
        return self.looks < 0


def task_in(folder: Path) -> RunTask:
    model = load_text((ROOT / "examples" / "coffee_shop.json").read_bytes()).model
    assert model is not None
    (folder / "engine").mkdir()
    return RunTask(DummyAdapter, model, "base", (), folder, folder / "engine", 1, 600.0)


@pytest.mark.parametrize("looks", [2, 3])
def test_a_worker_whose_run_was_stopped_leaves_no_results(tmp_path: Path, looks: int) -> None:
    """Review of #680, P2-2: a service killed during ``collect`` (the token then reads as
    set), before the results are written and after."""
    ours, theirs = multiprocessing.Pipe()
    _run_task(_run, task_in(tmp_path), _Token(looks), theirs)
    assert ours.poll(5)
    assert not (tmp_path / HELD_RESULTS).exists()


def test_a_worker_that_cannot_report_leaves_no_results(tmp_path: Path) -> None:
    class Quiet(DummyAdapter):
        def work(self, *arguments: object) -> None:
            atomic_write(tmp_path / "engine" / "dummy_output.json", b"[0.5]")

    ours, theirs = multiprocessing.Pipe()
    ours.close()
    with pytest.raises(OSError):
        _run_task(_run, replace(task_in(tmp_path), adapter_class=Quiet), _Token(100), theirs)
    assert not (tmp_path / HELD_RESULTS).exists()


@pytest.mark.measures_children
def test_a_task_that_cannot_be_read_is_reported_and_ends_the_worker() -> None:
    """An engine that does not import raises as the task is read, before any step."""
    context = multiprocessing.get_context("spawn")
    ours, theirs = context.Pipe()
    cancel = context.Event()  # kept until the worker has it: its semaphore goes with it
    worker = context.Process(target=run_main, args=(cancel, theirs))
    worker.start()
    try:
        theirs.close()
        ours.send_bytes(b"cithax.no_such_engine\nAdapter\n.")  # a pickle that names a class
        assert ours.poll(30), "the worker reported nothing"
        report = decode(ours.recv_bytes())
        worker.join(30)
        assert (report.kind, report.step) == ("error", "reading the task")
        assert "ModuleNotFoundError" in report.text and worker.exitcode == 0
    finally:
        worker.kill()
        worker.join(30)
        ours.close()


def _driven(task: RunTask, token: CancelToken, connection: Connection) -> Report:
    """As a remote run's driver does each step, but ``run`` itself."""

    class Driver(_Driver):
        def ask_run(self, folder: str, report: Callable[[Progress], None]) -> None:
            self.adapter.run(task.workdir, report, token, 1)

    return Driver(task, token, connection).whole(False)


@pytest.mark.parametrize("steps", [_run, _driven])
def test_results_too_large_to_open_again_end_the_run_with_e192(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, steps: Steps
) -> None:
    """#1104: the run ended ``done``, and its results did not open."""
    monkeypatch.setattr("ithax.runs.tables.MAX_SUMMARY_BYTES", 100)
    ours, theirs = multiprocessing.Pipe()
    report = steps(task_in(tmp_path), _Token(100), theirs)
    assert report.kind == "issue" and report.issue is not None
    assert report.issue.code == "E192"
    assert "than can be opened again" in report.issue.message
    ours.close()
