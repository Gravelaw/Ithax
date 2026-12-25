"""Spec 5's benchmarks of the stepped domains (spec 5 "Benchmarks"; #440).

Each case is ``benchmarks/spec_5/<case>/``: ``model.json`` and ``expected.json``, a list of
``{metric, value, method, tolerance, source, milestone}``. They sit a level below the
process harness's cases (``tests/benchmarks/test_benchmarks.py``), whose rules and
settings are spec 2's. A case runs through the experiment manager with the adapter for its
domain; each metric is its mean across replications (one replication for a deterministic
domain), judged by spec 5's pass rule for the case:

- ``absolute``: |estimate - known| <= ``tolerance``;
- ``relative``: |estimate - known| <= ``tolerance`` * |known|;
- ``three_se``: |estimate - known| <= ``tolerance`` standard errors of the mean across
  replications (spec 2's rule; the agent cases, #441).

A case with many replications is run as ``PARTS`` experiments of consecutive replications,
each in a process of its own (#574): a replication's streams depend on its number alone, so
the pooled table is the one run's (``test_the_parts_of_a_case_are_the_whole_run``).
"""

import json
import math
import statistics
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from itertools import pairwise
from multiprocessing import get_context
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
#: The processes a case with at least this many replications is split over.
PARTS = 4
ROW_KEYS = {"metric", "value", "method", "tolerance", "source", "milestone"}


def passes(
    method: str, estimate: float, known: float, tolerance: float, standard_error: float = 0.0
) -> bool:
    deviation = abs(estimate - known)
    if method == "absolute":
        return deviation <= tolerance
    if method == "relative":
        return deviation <= tolerance * abs(known)
    if method == "three_se":
        return deviation <= tolerance * standard_error
    raise ValueError(f"unknown pass rule {method!r}")


def read_case(case: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    folder = SPEC_5 / case
    document = json.loads((folder / "model.json").read_text("utf-8"))
    rows: list[dict[str, Any]] = json.loads((folder / "expected.json").read_text("utf-8"))
    return document, rows


def test_every_case_states_its_rule_and_source() -> None:
    assert CASES == [
        "emptying_stock",
        "oscillator",
        "predator_prey",
        "sir_agents",
        "sir_agents_fast",
        "sir_system_dynamics",
    ]
    for case in CASES:
        _, rows = read_case(case)
        for row in rows:
            assert set(row) == ROW_KEYS, (case, row)
            assert row["method"] in ("absolute", "relative", "three_se")
            assert row["tolerance"] > 0 and row["source"]


def test_the_pass_rules() -> None:
    assert passes("absolute", 797.371, 797.1541, 0.5)
    assert not passes("absolute", 797.7, 797.1541, 0.5)
    assert passes("relative", -0.010444461, -0.01044744, 1e-3)
    assert not passes("relative", -0.0104, -0.01044744, 1e-3)
    assert passes("three_se", 199.0, 199.796032, 3, 0.3)
    assert not passes("three_se", 198.0, 199.796032, 3, 0.3)
    with pytest.raises(ValueError, match="unknown"):
        passes("sig_figs_4", 1.0, 1.0, 1.0)


def check_means(metrics: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    """The summary has every metric of the ``replications`` rows, no other, and their means."""
    values: dict[str, list[float]] = {}
    for row in rows:
        values.setdefault(row["metric"], []).append(row["value"])
    assert values and set(metrics) == set(values)
    for metric, each in values.items():
        assert metrics[metric]["mean"] == pytest.approx(statistics.fmean(each), rel=1e-12), metric


def test_a_summary_without_a_metric_of_the_table_fails() -> None:
    """P2-2 of the review of PR #669: a metric the summary left out was not noticed."""
    rows = [{"metric": name, "value": value} for name in ("a", "b") for value in (1.0, 3.0)]
    check_means({"a": {"mean": 2.0}, "b": {"mean": 2.0}}, rows)
    for wrong in ({}, {"a": {"mean": 2.0}}, {"a": {"mean": 2.0}, "b": {"mean": 2.1}}):
        with pytest.raises(AssertionError):
            check_means(wrong, rows)


def run_part(
    document: dict[str, Any], first: int | None, count: int | None, folder: Path
) -> list[dict[str, Any]]:
    """Run ``base``, all of it or ``count`` replications from number ``first``, and return
    its ``replications`` rows, once its summary's means are found to be theirs."""
    result = load_document(document)
    assert result.model is not None and not result.errors, [i.as_dict() for i in result.issues]
    model = result.model
    if first is not None and count is not None:
        [base] = model.experiments
        part = replace(base, first_replication=first, replications=count)
        model = replace(model, experiments=(part,))
    adapter = select_adapter(model.domain, model.run.engine).adapter
    assert adapter is not None
    outcome = run_experiment(adapter, model, "base", folder)
    assert outcome.state == "done" and outcome.summary is not None
    assert outcome.results is not None
    rows: list[dict[str, Any]] = outcome.results.tables["replications"].to_pylist()
    check_means(outcome.summary["scenarios"]["default"]["metrics"], rows)
    return rows


def run_case(document: dict[str, Any], folder: Path) -> list[dict[str, Any]]:
    """The case's ``replications`` rows, run in ``PARTS`` processes when it has enough."""
    [base] = document["experiments"]
    count = base.get("replications", 1)
    if count < PARTS:
        return run_part(document, None, None, folder)
    bounds = [count * part // PARTS for part in range(PARTS + 1)]
    with ProcessPoolExecutor(PARTS, mp_context=get_context("spawn")) as pool:
        parts = [
            pool.submit(run_part, document, first, end - first, folder / str(first))
            for first, end in pairwise(bounds)
        ]
        return [row for part in parts for row in part.result()]


@pytest.mark.benchmark
def test_the_parts_of_a_case_are_the_whole_run(tmp_path: Path) -> None:
    document, _ = read_case("sir_agents")
    document["experiments"][0].update(length="5 d", replications=5)
    whole = run_part(document, None, None, tmp_path / "whole")
    assert {row["replication"] for row in whole} == set(range(5))
    assert run_case(document, tmp_path / "parts") == whole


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
    table = run_case(document, tmp_path)
    failed = []
    for row in rows:
        each = [item["value"] for item in table if item["metric"] == row["metric"]]
        assert each, row["metric"]
        estimate = statistics.fmean(each)
        error = statistics.stdev(each) / math.sqrt(len(each)) if len(each) > 1 else 0.0
        if not (
            isinstance(estimate, float)
            and math.isfinite(estimate)
            and passes(row["method"], estimate, row["value"], row["tolerance"], error)
        ):
            rule = f"{row['method']} {row['tolerance']}"
            failed.append(f"{row['metric']}: {estimate!r} against {row['value']!r} ({rule})")
    assert not failed, "\n".join(failed)


@pytest.mark.benchmark
@pytest.mark.parametrize(
    ("case", "length", "metric", "wrong"),
    [("oscillator", "100 d", "x.value.max", 114.3), ("emptying_stock", "10 d", "level", 1.1e9)],
)
def test_a_wrong_answer_at_a_new_project_s_step_is_flagged(
    case: str, length: str, metric: str, wrong: float, tmp_path: Path
) -> None:
    """#805: these two gave these answers at 0.25 d, with no warning of any kind."""
    document, _ = read_case(case)
    document["experiments"][0].update(length=length, time_step="0.25 d", record_interval="1 d")
    model = load_document(document).model
    assert model is not None
    adapter = select_adapter(model.domain, model.run.engine).adapter
    assert adapter is not None
    outcome = run_experiment(adapter, model, "base", tmp_path)
    assert outcome.summary is not None
    metrics = outcome.summary["scenarios"]["default"]["metrics"]
    found = metrics[metric if "." in metric else f"{metric}.value.max"]["mean"]
    assert found == pytest.approx(wrong, rel=0.05)
    [warning] = outcome.summary["warnings"]
    assert warning["code"] == "W212" and warning["path"] == "/experiments/0/time_step"
    assert metric in warning["message"] and f"{found:.4g}" in warning["message"]


@pytest.mark.benchmark
def test_an_agent_answer_at_a_step_of_a_day_is_flagged_and_the_hint_mends_it(
    tmp_path: Path,
) -> None:
    """#806: at 1 d the peak was 1,911 against 1,519, with a likely range of 30 around it."""
    document, [row] = read_case("sir_agents_fast")
    short = document["experiments"][0]["time_step"]
    document["experiments"][0]["time_step"] = "1 d"
    result = load_document(document)
    [warning] = result.issues
    assert (warning.code, warning.path) == ("W207", "/experiments/0/time_step")
    assert f"a 'time_step' of {short} or shorter" in warning.hint
    peaks = [
        found["value"] for found in run_case(document, tmp_path) if found["metric"] == row["metric"]
    ]
    assert statistics.fmean(peaks) == pytest.approx(1_911, rel=0.02)
