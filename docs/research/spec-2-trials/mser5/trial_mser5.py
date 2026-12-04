"""M3-2 trial (#120): the warm-up check (W210, paired halves) against MSER-5 on the templates.

Run from the repository root, in the project's environment:
    .venv/bin/python docs/research/spec-2-trials/mser5/trial_mser5.py > \
        docs/research/spec-2-trials/mser5/output.txt

For each template whose experiment is a plain simulation (no search), the experiment runs as
the template sets it (seed, replications, length, warm-up) through the experiment manager.
Its ``timeseries`` table then goes to two rules:

- the warm-up check as built (``ithax.runs.warmup.warmup_check``): did the mean move between
  the halves of the observed period, by a paired 99% t interval and more than 5% of the mean;
- MSER-5 (White 1997; White, Cobb and Spratt 2000; Franklin and White 2008): the series from
  time 0, averaged over the replications, cut into batch means of 5 samples b_1..b_m; the
  truncation d* in 0..floor(m/2) minimises sum_{i>d} (b_i - mean_d)^2 / (m - d)^2. The
  truncation time is the time of the first sample kept. d* = floor(m/2) means MSER-5 found the
  series too short.

MSER-5 "agrees" with the configured warm-up when its truncation time is at or before it.

Each template runs twice: with its warm-up, and with the warm-up set to 0 s, where the
start-up bias of an empty system is in the observed period. A rule that is useful flags
the second and not the first.
"""

from __future__ import annotations

import copy
import math
import os
import statistics
import tempfile
from collections import defaultdict
from pathlib import Path

import pyarrow.parquet as pq

from ithax.engines.registry import select_adapter
from ithax.model.loading import load_document
from ithax.runs.manager import run_experiment
from ithax.runs.warmup import warmup_check
from ithax.templates import load_package, package_folders

ROOT = Path(__file__).resolve().parents[4]
BENCHMARKS = frozenset(p.parent.name for p in (ROOT / "benchmarks").glob("*/model.json"))
BATCH = 5


def mser5(series: list[float]) -> tuple[int, int]:
    """(d*, m): the MSER-5 truncation in batches and the number of batches."""
    m = len(series) // BATCH
    batches = [statistics.fmean(series[i * BATCH : (i + 1) * BATCH]) for i in range(m)]
    best, best_d = math.inf, 0
    for d in range(m // 2 + 1):
        kept = batches[d:]
        mean = statistics.fmean(kept)
        value = sum((b - mean) ** 2 for b in kept) / len(kept) ** 2
        if value < best:
            best, best_d = value, d
    return best_d, m


def averaged(path: Path) -> dict[tuple[str, str], tuple[list[float], list[float]]]:
    """(scenario, metric) -> (times, the value averaged over replications at each time)."""
    table = pq.read_table(path)
    cols = [
        table.column(c).to_pylist()
        for c in ("scenario", "replication", "metric", "time_s", "value")
    ]
    values: dict[tuple[str, str], dict[float, list[float]]] = defaultdict(lambda: defaultdict(list))
    for scenario, _rep, metric, time, value in zip(*cols, strict=True):
        values[(scenario, metric)][time].append(value)
    return {
        key: (sorted(by_time), [statistics.fmean(by_time[t]) for t in sorted(by_time)])
        for key, by_time in values.items()
    }


def trial(folder: Path, *, no_warmup: bool) -> None:
    result = load_package(folder, benchmark_cases=BENCHMARKS)
    package = result.package
    if package is None:
        return
    document = copy.deepcopy(dict(package.model))
    if no_warmup:
        for entry in document.get("experiments", []):
            entry["warmup"] = "0 s"
    model = load_document(document).model
    if model is None or model.domain != "process":
        return
    experiment = next(e for e in model.experiments if e.id == package.experiment)
    if experiment.search is not None:
        print(f"{folder.name}: skipped, its experiment is a search")
        return
    adapter = select_adapter(model.domain, model.run.engine).adapter
    assert adapter is not None
    warmup = experiment.warmup.magnitude
    with tempfile.TemporaryDirectory() as tmp:
        outcome = run_experiment(
            adapter, model, experiment.id, Path(tmp), workers=min(4, os.cpu_count() or 1)
        )
        assert outcome.state == "done", outcome.state
        path = Path(tmp) / "output" / "timeseries.parquet"
        drifts = warmup_check(pq.read_table(path), warmup, [s.id for s in experiment.scenarios])
        series = averaged(path)
    print(
        f"{folder.name}{' (warm-up set to 0)' if no_warmup else ''}: warm-up {warmup:g} s of {experiment.length.magnitude:g} s, "
        f"{experiment.replications} replications"
    )
    flagged = {(d.scenario, d.metric): d for d in drifts}
    for (scenario, metric), (times, values) in sorted(series.items()):
        d, m = mser5(values)
        cut = times[d * BATCH] if d * BATCH < len(times) else math.inf
        drift = flagged.get((scenario, metric))
        verdict = "not checked" if drift is None else ("W210" if drift.changed else "ok")
        note = "too short" if d == m // 2 else ("agrees" if cut <= warmup else "LATER")
        change = "" if drift is None or drift.percent is None else f" ({drift.percent}% change)"
        print(
            f"  {scenario} {metric}: check {verdict}{change}; MSER-5 d*={d}/{m} batches, "
            f"cut at {cut:g} s, {note}"
        )


def main() -> None:
    for no_warmup in (False, True):
        for folder in package_folders(ROOT / "templates"):
            trial(folder, no_warmup=no_warmup)


if __name__ == "__main__":
    main()
