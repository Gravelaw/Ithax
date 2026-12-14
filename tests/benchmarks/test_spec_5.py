"""Spec 5's benchmarks of the stepped domains (spec 5 "Benchmarks"; #440).

Each case is ``benchmarks/spec_5/<case>/``: ``model.json`` and ``expected.json``, a list of
``{metric, value, method, tolerance, source, milestone}``. They sit a level below the
process harness's cases (``tests/benchmarks/test_benchmarks.py``), whose rules and
settings are spec 2's. A case runs through the experiment manager with the adapter for its
domain; each metric is its mean across replications (one replication for a deterministic
domain), judged by spec 5's pass rule for the case:

- ``absolute``: |estimate - known| <= ``tolerance``;
- ``relative``: |estimate - known| <= ``tolerance`` * |known|.
"""

import json
import math
from pathlib import Path
from typing import Any

import pytest

from benchmarks.test_benchmarks import is_due
from ithax.engines.registry import select_adapter
from ithax.model.loading import load_document
from ithax.runs.manager import run_experiment

ROOT = Path(__file__).resolve().parents[2]
SPEC_5 = ROOT / "benchmarks" / "spec_5"
CASES = sorted(path.parent.name for path in SPEC_5.glob("*/model.json"))
ROW_KEYS = {"metric", "value", "method", "tolerance", "source", "milestone"}


def passes(method: str, estimate: float, known: float, tolerance: float) -> bool:
    deviation = abs(estimate - known)
    if method == "absolute":
        return deviation <= tolerance
    if method == "relative":
        return deviation <= tolerance * abs(known)
    raise ValueError(f"unknown pass rule {method!r}")


def read_case(case: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    folder = SPEC_5 / case
    document = json.loads((folder / "model.json").read_text("utf-8"))
    rows: list[dict[str, Any]] = json.loads((folder / "expected.json").read_text("utf-8"))
    return document, rows


def test_every_case_states_its_rule_and_source() -> None:
    assert CASES == ["predator_prey", "sir_system_dynamics"]
    for case in CASES:
        _, rows = read_case(case)
        for row in rows:
            assert set(row) == ROW_KEYS, (case, row)
            assert row["method"] in ("absolute", "relative")
            assert row["tolerance"] > 0 and row["source"]


def test_the_pass_rules() -> None:
    assert passes("absolute", 797.371, 797.1541, 0.5)
    assert not passes("absolute", 797.7, 797.1541, 0.5)
    assert passes("relative", -0.010444461, -0.01044744, 1e-3)
    assert not passes("relative", -0.0104, -0.01044744, 1e-3)
    with pytest.raises(ValueError, match="unknown"):
        passes("three_se", 1.0, 1.0, 1.0)


@pytest.mark.benchmark
@pytest.mark.parametrize("case", CASES)
def test_spec_5_benchmark(
    case: str, tmp_path: Path, build_progress: tuple[str, frozenset[str]]
) -> None:
    document, rows = read_case(case)
    milestone = max((row["milestone"] for row in rows), key=lambda name: int(name[1:]))
    last_closed, active = build_progress
    if not is_due(milestone, last_closed, active):
        pytest.skip(f"{case} is a {milestone} case; {last_closed} is the last closed")
    result = load_document(document)
    assert result.model is not None and not result.errors, [i.as_dict() for i in result.issues]
    adapter = select_adapter(result.model.domain, result.model.run.engine).adapter
    assert adapter is not None
    outcome = run_experiment(adapter, result.model, "base", tmp_path)
    assert outcome.state == "done" and outcome.summary is not None
    metrics = outcome.summary["scenarios"]["default"]["metrics"]
    failed = []
    for row in rows:
        estimate = metrics[row["metric"]]["mean"]
        if not (
            isinstance(estimate, float)
            and math.isfinite(estimate)
            and passes(row["method"], estimate, row["value"], row["tolerance"])
        ):
            rule = f"{row['method']} {row['tolerance']}"
            failed.append(f"{row['metric']}: {estimate!r} against {row['value']!r} ({rule})")
    assert not failed, "\n".join(failed)
