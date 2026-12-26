"""``SteppedAdapter``: what every stepped engine shares (#605), with an engine of a few lines."""

import json
import threading
from collections.abc import Callable, Mapping
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from ithax.engines.adapter import CancelToken, Capabilities, EngineAdapter, Progress
from ithax.engines.agent.adapter import MesaAdapter
from ithax.engines.stepped import Recorder, Series
from ithax.engines.stepped_adapter import INPUT_FILE, Simulated, SteppedAdapter, as_float
from ithax.engines.system_dynamics.adapter import PysdAdapter
from ithax.engines.system_dynamics.step_check import as_record
from ithax.model.catalogue import SYSTEM_DYNAMICS_TYPES
from ithax.model.loading import load_document
from ithax.model.model import Experiment, Model

ROOT = Path(__file__).resolve().parents[2]
SIR = json.loads(
    (ROOT / "benchmarks" / "spec_5" / "sir_system_dynamics" / "model.json").read_text("utf-8")
)


class Counting(SteppedAdapter):
    """Counts its steps, from what ``input.json`` alone tells it."""

    name = "counting"
    version = "1.0"

    def capabilities(self) -> Capabilities:
        return Capabilities(
            ("system_dynamics",), SYSTEM_DYNAMICS_TYPES, (), (), "MIT", "in-process"
        )

    def prepare(
        self, model: Model, experiment: Experiment, unit: str, workdir: Path
    ) -> dict[str, Any]:
        (workdir / "own.txt").write_text(f"{experiment.id} in {unit}", encoding="utf-8")
        return {"from": 10}

    def simulate(
        self,
        workdir: Path,
        engine_input: Mapping[str, Any],
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> Simulated | None:
        if cancel.is_set():
            return None
        recorder = Recorder(1, Fraction(*engine_input["step_s"]), engine_input["steps_per_record"])
        steps = np.arange(engine_input["steps"] + 1, dtype=float) + engine_input["from"]
        recorder.add(steps.reshape(-1, 1))
        on_progress(Progress(1.0, "done"))
        series = Series(
            "default",
            0,
            "count.value",
            "1",
            recorder.times_s(),
            recorder.curve(0),
            recorder.statistics(0),
        )
        return Simulated([series], as_record(0, [], None, None), {"default": {"count": 2.5}})


def model() -> Model:
    document = json.loads(json.dumps(SIR))
    document["experiments"][0].update(
        {"length": "4 d", "time_step": "0.5 d", "record_interval": "1 d"}
    )
    result = load_document(document)
    assert result.model is not None, result.issues
    return result.model


def run(adapter: SteppedAdapter, workdir: Path, *, cancelled: bool = False) -> None:
    cancel = threading.Event()
    if cancelled:
        cancel.set()
    adapter.run(workdir, lambda _: None, cancel, 1)


def test_an_engine_gives_three_methods_and_is_an_engine_adapter() -> None:
    assert SteppedAdapter.__abstractmethods__ == {"capabilities", "prepare", "simulate"}
    assert isinstance(Counting(), EngineAdapter)
    for adapter in (MesaAdapter, PysdAdapter):
        assert issubclass(adapter, SteppedAdapter)
        for shared in ("translate", "run", "collect"):
            assert getattr(adapter, shared) is getattr(SteppedAdapter, shared)


def test_translate_writes_the_grid_and_the_engines_own_keys(tmp_path: Path) -> None:
    Counting().translate(model(), "base", tmp_path / "work")
    assert json.loads((tmp_path / "work" / INPUT_FILE).read_text("utf-8")) == {
        "experiment": 0,
        "steps": 8,
        "steps_per_record": 2,
        "step_s": [43200, 1],
        "step_exact": [1, 2],
        "unit": "d",
        "method": "step 1/2 d",
        "judged": "step 1/2 d",
        "from": 10,
    }
    assert (tmp_path / "work" / "own.txt").read_text("utf-8") == "base in d"


def test_collect_reads_what_run_wrote(tmp_path: Path) -> None:
    adapter = Counting()
    adapter.translate(model(), "base", tmp_path)
    run(adapter, tmp_path)
    results = adapter.collect(tmp_path)
    curve = results.tables["timeseries"].to_pylist()
    assert [row["value"] for row in curve] == [10.0, 12.0, 14.0, 16.0, 18.0]
    assert [row["time_s"] for row in curve] == [86400.0 * day for day in range(5)]
    found = {row["metric"]: row["value"] for row in results.tables["replications"].to_pylist()}
    assert found["count.value.final"] == 18.0
    assert (results.method, results.warnings) == ("step 1/2 d", [])
    assert results.below_zero == {"default": {"count": 2.5}}


def test_a_cancelled_run_leaves_no_results_of_an_earlier_one(tmp_path: Path) -> None:
    adapter = Counting()
    adapter.translate(model(), "base", tmp_path)
    run(adapter, tmp_path)
    run(adapter, tmp_path, cancelled=True)
    assert [path for path in (tmp_path / "output").iterdir()] == []
    with pytest.raises(FileNotFoundError):
        adapter.collect(tmp_path)


def test_a_number_no_float_holds_is_an_error_of_the_program() -> None:
    assert as_float(Fraction(1, 4)) == 0.25
    with pytest.raises(ValueError, match="beyond the largest float"):
        as_float(10**400)
