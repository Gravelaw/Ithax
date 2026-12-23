"""The worker of a plain local run (#565): what it is given, and what its start costs."""

import subprocess
import sys
from multiprocessing.reduction import ForkingPickler
from pathlib import Path

import pytest
from scipy.stats import t

from ithax.model.loading import load_text
from ithax.runs.run_child import HELD_RESULTS, discard_results, place_results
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
